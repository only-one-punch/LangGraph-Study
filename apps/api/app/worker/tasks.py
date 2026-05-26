"""
Celery 任务定义。

定义 run_agent_task 异步任务，在 Worker 中加载 Run
并根据是否配置了 OpenAI API key 决定使用真实 LangGraph 图
还是回退到 mock agent 执行。支持 SUPERVISOR_MODE 环境变量
切换为多 Agent 编排模式。使用 lazy import 避免循环依赖。
"""

import logging
import os
import uuid

from sqlalchemy.orm import Session

from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="run_eval_suite_task")
def run_eval_suite_task(
    self,
    case_ids: list[str] | None = None,
    run_all: bool = False,
) -> dict:
    """
    异步执行评估套件的 Celery 任务。

    创建 EvalRunner 实例并执行评估套件，收集多维度指标。
    使用 SessionLocal() 手动管理 DB session 生命周期。
    单个 case 失败不会阻断整个套件执行。

    参数：
        self: Celery 任务实例（bind=True）。
        case_ids: 要执行的评估用例 UUID 字符串列表，为 None 时执行全部活跃用例。
        run_all: 是否执行全部活跃用例。

    返回：
        dict: 包含 total（总数）和 completed（完成数）的执行摘要。
    """
    import uuid as _uuid

    from app.db.session import SessionLocal
    from app.evals.runner import EvalRunner

    session = SessionLocal()

    try:
        # 将字符串 ID 转换为 UUID
        parsed_ids = None
        if case_ids and not run_all:
            parsed_ids = [_uuid.UUID(cid) for cid in case_ids]

        runner = EvalRunner(session)
        results = runner.run_suite(case_ids=parsed_ids)

        # 统计执行结果
        completed = sum(1 for r in results if r.error_details is None)
        failed = sum(1 for r in results if r.error_details is not None)

        logger.info(
            "评估套件执行完成: task_id=%s, total=%d, completed=%d, failed=%d",
            self.request.id,
            len(results),
            completed,
            failed,
        )

        return {
            "total": len(results),
            "completed": completed,
            "failed": failed,
        }

    except Exception as e:
        logger.exception("评估套件执行异常: %s", e)
        return {"total": 0, "completed": 0, "failed": 0, "error": str(e)}

    finally:
        session.close()


@celery_app.task(bind=True, name="run_agent_task")
def run_agent_task(self, run_id: str) -> None:
    """
    异步执行 Agent Run 的 Celery 任务。

    在 Worker 进程中加载 Run 记录，根据是否配置了 openai_api_key
    决定执行路径：有 key 时使用真实 LangGraph ReAct 图，无 key 时
    回退到 mock agent 保持 P2 Demo 可用。SUPERVISOR_MODE=enabled 时
    使用多 Agent 编排图。异常时更新状态为 failed。

    参数：
        self: Celery 任务实例（bind=True）。
        run_id: 要执行的 Run 的 UUID 字符串。
    """
    # lazy import 避免循环依赖
    from app.core.config import settings
    from app.db.session import SessionLocal
    from app.models.agent_run import AgentRun, RunStatus

    run_uuid = uuid.UUID(run_id)
    session = SessionLocal()

    try:
        run = session.query(AgentRun).filter(AgentRun.id == run_uuid).first()
        if run is None:
            logger.error("Run %s 不存在", run_id)
            return

        # 防止重复执行
        if run.status not in (RunStatus.created, RunStatus.planning):
            logger.warning("Run %s 状态为 %s，跳过执行", run_id, run.status.value)
            return

        # 检测执行模式
        supervisor_mode = os.environ.get("SUPERVISOR_MODE", "").lower() == "enabled"

        if not settings.openai_api_key:
            logger.info("未配置 API key，回退到 mock agent 执行 Run %s", run_id)
            from app.agents.mock_agent import run_mock_agent
            run_mock_agent(run_uuid, session)
        elif supervisor_mode:
            logger.info("使用 Supervisor 多 Agent 模式执行 Run %s", run_id)
            _run_with_supervisor(run_uuid, session)
        else:
            logger.info("使用 LangGraph ReAct 图执行 Run %s", run_id)
            _run_with_graph(run_uuid, session)

        logger.info("Run %s 执行完成", run_id)

    except Exception as e:
        logger.exception("Run %s 执行异常: %s", run_id, e)
        # 确保异常时状态更新为 failed
        try:
            run = session.query(AgentRun).filter(AgentRun.id == run_uuid).first()
            if run and run.status not in (
                RunStatus.completed,
                RunStatus.failed,
                RunStatus.cancelled,
            ):
                run.status = RunStatus.failed
                run.error_message = str(e)
                session.commit()
        except Exception:
            logger.exception("更新 Run %s 状态为 failed 时也失败了", run_id)

    finally:
        session.close()


def _run_with_graph(run_uuid: uuid.UUID, session: Session) -> None:
    """
    使用真实 LangGraph ReAct 图执行 Agent Run。

    创建 ChatOpenAI 实例，构建初始状态和运行配置，
    调用 react_graph.invoke() 执行完整的 ReAct 工具调用循环。
    执行完成后更新 Run 状态为 completed。

    参数：
        run_uuid: 要执行的 Run 的 UUID。
        session: SQLAlchemy 数据库会话，传递给图节点用于持久化。

    异常：
        图执行过程中的异常向上传播，由调用方统一处理状态更新。
    """
    import datetime

    from langchain_core.messages import HumanMessage
    from langchain_openai import ChatOpenAI

    from app.core.config import settings
    from app.graph import react_graph
    from app.models.agent_run import AgentRun, RunStatus

    from app.core.event_bus import event_bus as _event_bus
    from app.models.agent_event import AgentEvent

    run = session.query(AgentRun).filter(AgentRun.id == run_uuid).first()

    # 全局递增 sequence 计数器，确保所有事件序列号唯一
    # 图外事件（run.started / run.completed）和图内事件（agent.step / tool.call / tool.result）
    # 共享此计数器，避免前端按 sequence 去重时误删事件
    seq = [0]

    # 更新状态为 running 并记录开始时间
    run.status = RunStatus.running
    run.started_at = datetime.datetime.now(datetime.timezone.utc)
    session.commit()

    # 发布 run.started 事件，通知前端 Worker 已启动
    seq[0] += 1
    _publish_event(session, run_uuid, "run.started", "react_agent", {"status": "running"}, _event_bus, seq[0])

    # 创建 LLM 实例，通过 config 注入图中便于测试时替换
    # 支持 DashScope 等 OpenAI 兼容接口，通过 openai_base_url 切换
    llm_kwargs: dict = {
        "model": settings.openai_model,
        "api_key": settings.openai_api_key,
    }
    if settings.openai_base_url:
        llm_kwargs["base_url"] = settings.openai_base_url
    llm = ChatOpenAI(**llm_kwargs)

    # 构建初始状态：用户的 goal 作为第一条 HumanMessage
    initial_state = {
        "messages": [HumanMessage(content=run.goal)],
        "run_id": str(run_uuid),
        "iteration_count": 0,
        "sequence_counter": seq[0],  # 从图外已使用的序列号继续
    }

    # 构建 config：将运行时依赖通过 configurable 传递给图节点
    config = {
        "configurable": {
            "llm": llm,
            "session": session,
            "run_id": str(run_uuid),
            "caller": "react_agent",
            "event_bus": _event_bus,
        }
    }

    # 执行 ReAct 图，工具调用过程中 tool node 自动写入
    # tool_calls 表、agent_events 表并通过 event_bus 发布
    final_state = react_graph.invoke(initial_state, config)

    # 提取 LLM 最终回复作为 state_summary
    final_message = final_state["messages"][-1] if final_state.get("messages") else None
    summary = {"phase": "completed"}
    if hasattr(final_message, "content") and final_message.content:
        summary["final_answer"] = final_message.content

    # 图执行成功，更新状态为 completed
    run.status = RunStatus.completed
    run.completed_at = datetime.datetime.now(datetime.timezone.utc)
    run.state_summary = summary
    session.commit()

    # 发布 run.completed 事件，使用图内最终 sequence + 1
    final_seq = final_state.get("sequence_counter", seq[0]) + 1
    _publish_event(session, run_uuid, "run.completed", "react_agent", summary, _event_bus, final_seq)


def _run_with_supervisor(run_uuid: uuid.UUID, session: Session) -> None:
    """
    使用 Supervisor 多 Agent 编排图执行 Agent Run。

    与 _run_with_graph 类似，但使用 supervisor_graph 替代 react_graph。
    Supervisor 会拆解任务并调度多个子 Agent 顺序执行。

    参数：
        run_uuid: 要执行的 Run 的 UUID。
        session: SQLAlchemy 数据库会话。

    异常：
        图执行过程中的异常向上传播，由调用方统一处理状态更新。
    """
    import datetime

    from langchain_core.messages import HumanMessage
    from langchain_openai import ChatOpenAI

    from app.core.config import settings
    from app.graph.supervisor_graph import supervisor_graph
    from app.models.agent_run import AgentRun, RunStatus

    from app.core.event_bus import event_bus as _event_bus

    run = session.query(AgentRun).filter(AgentRun.id == run_uuid).first()

    seq = [0]

    # 更新状态为 running
    run.status = RunStatus.running
    run.started_at = datetime.datetime.now(datetime.timezone.utc)
    session.commit()

    # 发布 run.started 事件
    seq[0] += 1
    _publish_event(session, run_uuid, "run.started", "supervisor", {"status": "running"}, _event_bus, seq[0])

    # 创建 LLM 实例
    llm_kwargs: dict = {
        "model": settings.openai_model,
        "api_key": settings.openai_api_key,
    }
    if settings.openai_base_url:
        llm_kwargs["base_url"] = settings.openai_base_url
    llm = ChatOpenAI(**llm_kwargs)

    # 构建初始状态
    initial_state = {
        "messages": [HumanMessage(content=run.goal)],
        "run_id": str(run_uuid),
        "tasks": [],
        "current_task_index": 0,
        "retry_count": 0,
        "iteration_count": 0,
        "sequence_counter": seq[0],
    }

    # 构建 config
    config = {
        "configurable": {
            "llm": llm,
            "session": session,
            "run_id": str(run_uuid),
            "event_bus": _event_bus,
        }
    }

    # 执行 Supervisor 图
    final_state = supervisor_graph.invoke(initial_state, config)

    # 提取最终报告
    summary = {"phase": "completed", "mode": "supervisor"}
    final_message = final_state["messages"][-1] if final_state.get("messages") else None
    if hasattr(final_message, "content") and final_message.content:
        summary["final_answer"] = final_message.content

    # 更新状态为 completed
    run.status = RunStatus.completed
    run.completed_at = datetime.datetime.now(datetime.timezone.utc)
    run.state_summary = summary
    session.commit()

    # 发布 run.completed 事件
    final_seq = final_state.get("sequence_counter", seq[0]) + 1
    _publish_event(session, run_uuid, "run.completed", "supervisor", summary, _event_bus, final_seq)


def _publish_event(
    session: Session,
    run_id: uuid.UUID,
    event_type: str,
    agent_name: str,
    data: dict,
    bus,
    sequence: int,
) -> None:
    """
    写入 AgentEvent 并发布到 event_bus。

    统一处理 DB 持久化和 Redis 发布，两步操作互不影响。
    用于 run.started / run.completed 等生命周期事件，
    与图内部 call_tools 节点的事件发布模式保持一致。

    参数：
        session: SQLAlchemy 数据库会话。
        run_id: 关联的 Run UUID。
        event_type: 事件类型（如 run.started、run.completed）。
        agent_name: 产生事件的 Agent 名称。
        data: 事件负载数据。
        bus: event_bus 实例，用于 Redis 发布。
        sequence: 事件序列号，必须全局唯一以避免前端去重误删。
    """
    from app.models.agent_event import AgentEvent

    try:
        event = AgentEvent(
            id=uuid.uuid4(),
            run_id=run_id,
            event_type=event_type,
            agent_name=agent_name,
            data=data,
            sequence=sequence,
        )
        session.add(event)
        session.commit()

        try:
            bus.publish(run_id, {
                "id": str(event.id),
                "run_id": str(run_id),
                "event_type": event_type,
                "agent_name": agent_name,
                "data": data,
                "sequence": sequence,
                "created_at": event.created_at.isoformat() if event.created_at else None,
            })
        except Exception:
            logger.warning("Redis publish 失败，不影响数据库写入")

    except Exception:
        logger.warning("事件写入失败（不影响主流程）: %s", event_type, exc_info=True)
        session.rollback()
