"""
Supervisor 图节点函数。

定义 P4 多 Agent 编排图的核心节点：
- plan_tasks: Supervisor LLM 生成结构化 TaskPlan
- execute_task: 调度子 Agent 执行（复用 ReAct 节点函数）
- should_continue_tasks: 判断是否还有任务需要执行
- should_retry: Reviewer 失败时触发返工
- summarize: 拼接所有子 Agent 输出为最终报告
- consolidate_memory: P8 记忆提炼节点（run 完成后自动执行）
"""

import logging
import uuid
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END
from sqlalchemy.orm import Session

from app.agents.definitions import (
    AGENT_REGISTRY,
    TaskPlan,
    get_default_task_plan,
)
from app.core.event_bus import event_bus
from app.graph.nodes import (
    MAX_ITERATIONS,
    _publish_agent_step,
    call_model,
    call_tools,
    should_continue,
)
from app.graph.state import ReActState
from app.graph.supervisor_state import SupervisorState
from app.tools.registry import registry

logger = logging.getLogger(__name__)


def plan_tasks(state: SupervisorState, config: RunnableConfig) -> dict[str, Any]:
    """
    Supervisor 节点：使用 LLM 生成结构化 TaskPlan。

    通过 with_structured_output(TaskPlan, method='function_calling')
    强制 LLM 输出有序子任务列表。生成后进行校验：
    1. 过滤 agent_name 不在 AGENT_REGISTRY 中的条目
    2. 过滤 agent_name='memory' 的条目（P4 stub 不调度）
    3. 过滤后为空则 fallback 到默认 4 步计划

    校验后将任务写入 agent_tasks 表（status=pending）。

    参数：
        state: Supervisor 图状态，包含 messages 中的用户目标。
        config: RunnableConfig，包含 llm、session、run_id 等。

    返回：
        dict: 包含 tasks 列表和更新后的 sequence_counter。
    """
    configurable = config.get("configurable", {})
    llm = configurable.get("llm")
    session: Session | None = configurable.get("session")
    run_id_str: str = configurable.get("run_id", "")
    bus = configurable.get("event_bus")
    seq = state.get("sequence_counter", 0)

    # 从用户第一条消息提取目标
    goal = state["messages"][0].content if state["messages"] else ""

    # P8 记忆检索：从 pgvector 召回相关长期记忆
    memory_context = ""
    try:
        if session and llm:
            from app.memory.embedding import embedding_service
            from app.memory.retrieval import memory_retrieval_service

            query_embedding = embedding_service.embed_text(goal)
            memories = memory_retrieval_service.search(
                session, query_embedding, top_k=5,
            )
            if memories:
                memory_parts = []
                for mem in memories:
                    content = mem.content if hasattr(mem, "content") else str(mem)
                    memory_parts.append(f"- {content}")
                memory_context = "相关的长期记忆：\n" + "\n".join(memory_parts)
                # 发布 memory.retrieved 事件
                seq += 1
                if bus and run_id_str:
                    try:
                        bus.publish(uuid.UUID(run_id_str), {
                            "id": str(uuid.uuid4()),
                            "run_id": run_id_str,
                            "event_type": "memory.retrieved",
                            "agent_name": "supervisor",
                            "data": {"memory_count": len(memories)},
                            "sequence": seq,
                        })
                    except Exception:
                        logger.warning("memory.retrieved 事件发布失败")
    except Exception as exc:
        logger.warning("记忆检索失败（不影响计划生成）: %s", exc)
        memory_context = ""

    # P10 Skill Matching：在 plan 生成前匹配并加载 Skill 内容
    skill_context = ""
    matched: list[str] = []
    try:
        from app.skills.loader import skill_loader
        from app.skills.matcher import skill_matcher

        configurable_skills = configurable.get("skills_metadata")
        if configurable_skills is None:
            # Worker 启动时已 scan，此处 fallback
            from app.core.config import settings
            configurable_skills = skill_loader.scan(settings.skills_dir)

        # 粗筛 + 精筛
        candidates = skill_matcher.coarse_match(goal, configurable_skills)
        if candidates and llm:
            matched = skill_matcher.fine_match(
                goal, candidates, llm,
                metadata_registry=configurable_skills,
            )
        else:
            matched = candidates

        # 加载命中 Skill 的完整内容
        skill_parts = []
        for skill_name in matched:
            content = skill_loader.load_full(skill_name)
            if content:
                skill_parts.append(content)

        if skill_parts:
            skill_context = "\n\n".join(skill_parts)
            # 发布 skill.matched 事件
            seq += 1
            if bus and run_id_str:
                try:
                    bus.publish(uuid.UUID(run_id_str), {
                        "id": str(uuid.uuid4()),
                        "run_id": run_id_str,
                        "event_type": "skill.matched",
                        "agent_name": "supervisor",
                        "data": {"skill_names": matched},
                        "sequence": seq,
                    })
                except Exception:
                    logger.warning("skill.matched 事件发布失败")
    except Exception as exc:
        logger.warning("Skill matching 失败（不影响计划生成）: %s", exc)
        skill_context = ""

    # 使用 with_structured_output 强制结构化输出
    # method='function_calling' 兼容 DashScope/DeepSeek
    plan: TaskPlan | None = None
    try:
        plan_prompt = f"请将以下目标拆解为子任务计划：{goal}"
        context_parts = []
        if memory_context:
            context_parts.append(memory_context)
        if skill_context:
            context_parts.append(f"参考知识：\n{skill_context}")
        if context_parts:
            plan_prompt = (
                "\n\n".join(context_parts)
                + f"\n\n---\n\n请将以下目标拆解为子任务计划：{goal}"
            )
        structured_llm = llm.with_structured_output(TaskPlan, method="function_calling")
        plan = structured_llm.invoke([HumanMessage(content=plan_prompt)])
    except Exception as exc:
        logger.warning("Supervisor 结构化输出失败，使用默认计划: %s", exc)

    # 校验和过滤
    if plan is not None and plan.tasks:
        valid_tasks = []
        for task in plan.tasks:
            # 过滤未注册的 agent_name（LLM 幻觉防护）
            if task.agent_name not in AGENT_REGISTRY:
                logger.warning(
                    "过滤未注册的 agent_name: %s (description: %s)",
                    task.agent_name, task.description,
                )
                continue
            # 过滤 memory agent（P4 stub 不调度）
            if task.agent_name == "memory":
                logger.info("跳过 memory agent 任务（P4 stub）")
                continue
            valid_tasks.append(task)

        if valid_tasks:
            plan = TaskPlan(tasks=valid_tasks)
        else:
            logger.warning("过滤后任务列表为空，使用默认 4 步计划")
            plan = get_default_task_plan(goal)
    else:
        logger.warning("Supervisor 未生成有效计划，使用默认 4 步计划")
        plan = get_default_task_plan(goal)

    # 序列化任务为字典列表
    tasks_dicts = [task.model_dump() for task in plan.tasks]

    # 写入 agent_tasks 表
    if session and run_id_str:
        _write_tasks_to_db(session, uuid.UUID(run_id_str), tasks_dicts)

    # 发布 supervisor.plan 事件
    seq += 1
    if bus and run_id_str:
        try:
            bus.publish(uuid.UUID(run_id_str), {
                "id": str(uuid.uuid4()),
                "run_id": run_id_str,
                "event_type": "supervisor.plan",
                "agent_name": "supervisor",
                "data": {"tasks": tasks_dicts},
                "sequence": seq,
            })
        except Exception:
            logger.warning("supervisor.plan 事件发布失败")

    return {
        "tasks": tasks_dicts,
        "current_task_index": 0,
        "retry_count": 0,
        "sequence_counter": seq,
        "matched_skills": matched,
        "memory_context": memory_context,
    }


def _write_tasks_to_db(
    session: Session,
    run_id: uuid.UUID,
    tasks: list[dict],
) -> None:
    """
    将任务计划写入 agent_tasks 表。

    每个任务以 status=pending 写入，包含 agent_name、description、order_index。

    参数：
        session: SQLAlchemy 数据库会话。
        run_id: 关联的 Run UUID。
        tasks: 任务字典列表。
    """
    try:
        from app.models.agent_task import AgentTask, TaskStatus

        for task_dict in tasks:
            task_record = AgentTask(
                id=uuid.uuid4(),
                run_id=run_id,
                agent_name=task_dict["agent_name"],
                description=task_dict["description"],
                order_index=task_dict["order_index"],
                status=TaskStatus.pending,
            )
            session.add(task_record)
        session.commit()
        logger.info("写入 %d 个任务到 agent_tasks 表", len(tasks))
    except Exception:
        logger.warning("agent_tasks 写入失败", exc_info=True)
        session.rollback()


def execute_task(state: SupervisorState, config: RunnableConfig) -> dict[str, Any]:
    """
    执行当前索引对应的子 Agent 任务。

    在函数内部创建独立的 ReActState，循环调用 call_model + should_continue + call_tools
    完成子 Agent 的 ReAct 循环。每个子 Agent 的 state 完全独立（独立的 messages、
    iteration_count）。只有 sequence_counter 从 SupervisorState 传入并在执行后更新回来。

    子 Agent 执行前后更新 agent_task status（running → completed/failed）。

    参数：
        state: Supervisor 图状态，包含 tasks 和 current_task_index。
        config: RunnableConfig，包含 llm、session、run_id 等。

    返回：
        dict: 包含更新后的 current_task_index、retry_count、sequence_counter。
    """
    configurable = config.get("configurable", {})
    llm = configurable.get("llm")
    session: Session | None = configurable.get("session")
    run_id_str: str = configurable.get("run_id", "")
    bus = configurable.get("event_bus")
    seq = state.get("sequence_counter", 0)

    task_index = state["current_task_index"]
    tasks = state["tasks"]

    if task_index >= len(tasks):
        logger.warning("task_index %d 超出范围（共 %d 个任务）", task_index, len(tasks))
        return {
            "current_task_index": task_index,
            "sequence_counter": seq,
        }

    task = tasks[task_index]
    agent_name = task["agent_name"]
    description = task["description"]

    # 获取 Agent 配置
    agent_config = AGENT_REGISTRY.get(agent_name)
    if not agent_config:
        logger.warning("Agent %s 未注册，跳过任务", agent_name)
        return {
            "current_task_index": task_index + 1,
            "sequence_counter": seq,
        }

    # 获取 ACL 过滤后的工具集
    filtered_tools = registry.get_tools_for_caller(agent_name)

    # 设置 sandbox run_id（通过 contextvars 传递给 sandbox 工具函数）
    from app.tools.sandbox_tools import set_run_id as _set_sandbox_run_id
    from app.tools.sandbox_tools import set_session as _set_current_session

    _set_sandbox_run_id(run_id_str)
    if session:
        _set_current_session(session)

    # 查找 agent_task 记录 ID
    task_id = _get_task_id(session, run_id_str, task["order_index"])

    # 更新 agent_task status → running
    _update_task_status(session, task_id, "running")

    # 发布 task.started 事件
    seq += 1
    if bus and run_id_str:
        try:
            bus.publish(uuid.UUID(run_id_str), {
                "id": str(uuid.uuid4()),
                "run_id": run_id_str,
                "event_type": "task.started",
                "agent_name": agent_name,
                "data": {"task_index": task_index, "description": description},
                "sequence": seq,
            })
        except Exception:
            logger.warning("task.started 事件发布失败")

    # 构建子 Agent 的独立 ReActState
    sub_state: ReActState = {
        "messages": [
            SystemMessage(content=agent_config.system_prompt),
            HumanMessage(content=description),
        ],
        "run_id": run_id_str,
        "iteration_count": 0,
        "sequence_counter": seq,
    }

    # 持久化子 Agent 初始消息（P7）
    if session and run_id_str:
        try:
            from app.memory.message_persistence import message_persistence
            initial_messages = [
                SystemMessage(content=agent_config.system_prompt),
                HumanMessage(content=description),
            ]
            message_persistence.persist_messages(
                session, initial_messages, run_id_str,
                agent_name=agent_name,
                task_id=str(task_id) if task_id else None,
            )
        except Exception:
            logger.warning("子 Agent 初始消息持久化失败（不影响推理）")

    # 构建子 Agent 的 config
    sub_configurable: dict[str, Any] = {
        "llm": llm,
        "session": session,
        "run_id": run_id_str,
        "caller": agent_name,
        "event_bus": bus,
        "tools": filtered_tools,
    }
    # 仅在 task_id 有效时注入，避免 str(None) 导致 UUID 解析失败
    if task_id:
        sub_configurable["task_id"] = str(task_id)
    sub_config: RunnableConfig = {"configurable": sub_configurable}

    # 获取 Agent 的上下文预算（P7 context budget）
    from app.memory.context_budget import (
        DEFAULT_CONTEXT_BUDGET,
        should_summarize,
    )
    from app.core.config import settings
    budget = agent_config.context_budget or getattr(settings, "context_budget_default", DEFAULT_CONTEXT_BUDGET)

    # 执行子 Agent ReAct 循环
    output_summary = ""
    task_status = "completed"
    try:
        for _ in range(MAX_ITERATIONS):
            # P7: 在 call_model 前检查 context budget
            if should_summarize(sub_state["messages"], budget, llm=llm):
                try:
                    from app.memory.summarizer import summarizer_service
                    old_msgs, recent_msgs = summarizer_service.split_messages(sub_state["messages"])
                    if old_msgs and llm:
                        summary = summarizer_service.summarize(old_msgs, llm)
                        sub_state["messages"] = summarizer_service.build_compressed_messages(
                            summary, recent_msgs,
                        )
                        # 持久化摘要消息
                        if session and run_id_str:
                            try:
                                from app.memory.message_persistence import message_persistence
                                summary_msg = sub_state["messages"][0]
                                message_persistence.persist_messages(
                                    session, [summary_msg], run_id_str,
                                    agent_name=agent_name,
                                    task_id=str(task_id) if task_id else None,
                                )
                            except Exception:
                                logger.warning("摘要消息持久化失败（不影响推理）")
                        logger.info(
                            "Context budget 触发压缩: %d 条旧消息 → 摘要",
                            len(old_msgs),
                        )
                except Exception:
                    logger.warning("Summarizer 压缩失败（不影响推理）", exc_info=True)

            # call_model
            model_result = call_model(sub_state, sub_config)
            sub_state["messages"].extend(model_result["messages"])
            sub_state["iteration_count"] = model_result["iteration_count"]
            sub_state["sequence_counter"] = model_result["sequence_counter"]

            # should_continue
            route = should_continue(sub_state)
            if route == END:
                break

            # call_tools
            tools_result = call_tools(sub_state, sub_config)
            sub_state["messages"].extend(tools_result["messages"])
            sub_state["sequence_counter"] = tools_result["sequence_counter"]

        # 提取子 Agent 最终回复作为 output_summary
        final_message = sub_state["messages"][-1]
        if isinstance(final_message, AIMessage) and final_message.content:
            output_summary = final_message.content
        else:
            # 尝试找最后一条有内容的 AIMessage
            for msg in reversed(sub_state["messages"]):
                if isinstance(msg, AIMessage) and msg.content:
                    output_summary = msg.content
                    break

        seq = sub_state["sequence_counter"]

    except Exception as exc:
        logger.error("子 Agent %s 执行异常: %s", agent_name, exc, exc_info=True)
        task_status = "failed"
        output_summary = f"执行失败: {exc}"

    # 更新 agent_task status + output_summary
    _update_task_status(session, task_id, task_status, output_summary)

    # 更新 supervisor state 中对应任务的执行结果
    tasks[task_index] = {**task, "status": task_status, "output_summary": output_summary}

    # 发布 task.completed 事件
    seq += 1
    if bus and run_id_str:
        try:
            bus.publish(uuid.UUID(run_id_str), {
                "id": str(uuid.uuid4()),
                "run_id": run_id_str,
                "event_type": "task.completed",
                "agent_name": agent_name,
                "data": {
                    "task_index": task_index,
                    "status": task_status,
                    "output_summary": output_summary[:500],
                },
                "sequence": seq,
            })
        except Exception:
            logger.warning("task.completed 事件发布失败")

    # 返工判断：如果 Reviewer 失败且 retry_count < 1，需要回到 Builder
    new_retry_count = state["retry_count"]
    new_task_index = task_index + 1
    if agent_name == "reviewer" and task_status == "failed" and state["retry_count"] < 1:
        new_retry_count = state["retry_count"] + 1
        # 回退到 Builder 的 task_index
        for i, t in enumerate(tasks):
            if t["agent_name"] == "builder":
                new_task_index = i
                break
        logger.info(
            "Reviewer 失败，触发返工: retry_count=%d, 回退到 task_index=%d",
            new_retry_count, new_task_index,
        )

    return {
        "current_task_index": new_task_index,
        "retry_count": new_retry_count,
        "sequence_counter": seq,
        "tasks": tasks,
    }


def _get_task_id(
    session: Session | None,
    run_id_str: str,
    order_index: int,
) -> uuid.UUID | None:
    """
    根据 run_id 和 order_index 查询 agent_task 记录的 ID。

    参数：
        session: SQLAlchemy 数据库会话。
        run_id_str: Run UUID 字符串。
        order_index: 任务顺序索引。

    返回：
        uuid.UUID | None: 任务 ID，查询失败返回 None。
    """
    if not session or not run_id_str:
        return None
    try:
        from app.models.agent_task import AgentTask

        task = (
            session.query(AgentTask)
            .filter(
                AgentTask.run_id == uuid.UUID(run_id_str),
                AgentTask.order_index == order_index,
            )
            .first()
        )
        return task.id if task else None
    except Exception:
        logger.warning("查询 agent_task ID 失败", exc_info=True)
        return None


def _update_task_status(
    session: Session | None,
    task_id: uuid.UUID | None,
    status: str,
    output_summary: str | None = None,
) -> None:
    """
    更新 agent_task 状态和输出摘要。

    参数：
        session: SQLAlchemy 数据库会话。
        task_id: 要更新的任务 ID。
        status: 新状态（running/completed/failed）。
        output_summary: 子 Agent 的输出摘要（可选）。
    """
    if not session or not task_id:
        return
    try:
        from app.models.agent_task import AgentTask, TaskStatus

        task = session.query(AgentTask).filter(AgentTask.id == task_id).first()
        if task:
            task.status = TaskStatus(status)
            if output_summary is not None:
                task.output_summary = output_summary
            session.commit()
    except Exception:
        logger.warning("更新 agent_task status 失败", exc_info=True)
        session.rollback()


def should_continue_tasks(state: SupervisorState) -> str:
    """
    条件路由：判断是否还有任务需要执行。

    当 current_task_index < len(tasks) 时继续执行下一个任务，
    否则转到 should_retry 判断是否需要返工。

    参数：
        state: Supervisor 图状态。

    返回：
        str: "execute_task" 继续执行，"should_retry" 检查返工。
    """
    if state["current_task_index"] < len(state["tasks"]):
        return "execute_task"
    return "should_retry"


def should_retry(state: SupervisorState) -> str:
    """
    条件路由：判断是否需要返工。

    检查最后一个 Reviewer 任务是否失败且 retry_count < 1。
    满足条件则回到 execute_task 重新执行 Builder+Reviewer 段，
    否则转到 summarize 生成最终报告。

    注意：返工判断已在 execute_task 内部处理（回退 task_index + 递增 retry_count），
    此处只需检查 retry_count 是否已消耗。

    参数：
        state: Supervisor 图状态。

    返回：
        str: "execute_task" 返工，"summarize" 结束并总结。
    """
    # 检查是否存在 Reviewer 失败但未返工的情况
    # execute_task 内部已处理返工逻辑（回退 task_index），
    # 如果走到这里说明所有任务已执行完毕
    return "summarize"


def summarize(state: SupervisorState, config: RunnableConfig) -> dict[str, Any]:
    """
    拼接所有子 Agent 的 output_summary 为最终报告（不调用 LLM）。

    格式为每个子 Agent 一行："{agent_name}: {output_summary}"
    同时更新 run.state_summary。

    参数：
        state: Supervisor 图状态，包含 tasks 列表。
        config: RunnableConfig，包含 session 和 run_id。

    返回：
        dict: 包含最终消息和更新后的 sequence_counter。
    """
    configurable = config.get("configurable", {})
    session: Session | None = configurable.get("session")
    run_id_str: str = configurable.get("run_id", "")
    bus = configurable.get("event_bus")
    seq = state.get("sequence_counter", 0)

    # 拼接所有子 Agent 输出
    lines = []
    for task in state["tasks"]:
        agent_name = task.get("agent_name", "unknown")
        summary = task.get("output_summary", "（无输出）")
        status = task.get("status", "unknown")
        lines.append(f"{agent_name}: {summary}")

    final_summary = "\n".join(lines)

    # 更新 run.state_summary
    if session and run_id_str:
        try:
            from app.models.agent_run import AgentRun

            run = session.query(AgentRun).filter(
                AgentRun.id == uuid.UUID(run_id_str)
            ).first()
            if run:
                run.state_summary = {"summary": final_summary}
                session.commit()
        except Exception:
            logger.warning("更新 run.state_summary 失败", exc_info=True)
            session.rollback()

    # 发布 supervisor.summarize 事件
    seq += 1
    if bus and run_id_str:
        try:
            bus.publish(uuid.UUID(run_id_str), {
                "id": str(uuid.uuid4()),
                "run_id": run_id_str,
                "event_type": "supervisor.summarize",
                "agent_name": "supervisor",
                "data": {"summary": final_summary[:1000]},
                "sequence": seq,
            })
        except Exception:
            logger.warning("supervisor.summarize 事件发布失败")

    return {
        "messages": [AIMessage(content=final_summary)],
        "sequence_counter": seq,
    }


def consolidate_memory(state: SupervisorState, config: RunnableConfig) -> dict[str, Any]:
    """
    P8 记忆提炼节点：run 完成后自动提炼长期记忆提案。

    读取 agent_messages 中的完整对话历史，调用 LLM 提炼记忆提案，
    写入 memory_items 表（pending_approval 状态）。
    提炼失败不阻断 run 完成（best-effort 模式）。

    参数：
        state: Supervisor 图状态。
        config: RunnableConfig，包含 llm、session、run_id 等。

    返回：
        dict: 更新后的 sequence_counter。
    """
    configurable = config.get("configurable", {})
    llm = configurable.get("llm")
    session: Session | None = configurable.get("session")
    run_id_str: str = configurable.get("run_id", "")
    bus = configurable.get("event_bus")
    seq = state.get("sequence_counter", 0)

    if not session or not run_id_str or not llm:
        logger.info("缺少必要参数，跳过记忆提炼")
        return {"sequence_counter": seq}

    try:
        from app.memory.consolidator import memory_consolidator

        proposals = memory_consolidator.consolidate(
            run_id=run_id_str,
            session=session,
            llm=llm,
        )

        # 发布 memory.consolidated 事件
        seq += 1
        if bus:
            try:
                bus.publish(uuid.UUID(run_id_str), {
                    "id": str(uuid.uuid4()),
                    "run_id": run_id_str,
                    "event_type": "memory.consolidated",
                    "agent_name": "memory",
                    "data": {"proposal_count": len(proposals)},
                    "sequence": seq,
                })
            except Exception:
                logger.warning("memory.consolidated 事件发布失败")

        logger.info("记忆提炼完成：生成 %d 条提案", len(proposals))
    except Exception as exc:
        logger.warning("记忆提炼失败（不影响 run 完成）: %s", exc, exc_info=True)

    return {"sequence_counter": seq}
