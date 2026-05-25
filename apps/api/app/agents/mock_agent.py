"""
Mock Agent 流程。

模拟 5 步 Agent 运行流程，用于 P2 端到端验证。
P3/P4 将替换为真实 LangGraph 图执行。
"""

import datetime
import logging
import time
import uuid

from sqlalchemy.orm import Session

from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun, RunStatus

logger = logging.getLogger(__name__)

# Mock agent 5 步流程定义
MOCK_STEPS = [
    {"event_type": "run.created", "agent_name": "supervisor", "data": {"phase": "init"}},
    {"event_type": "worker.started", "agent_name": "supervisor", "data": {"status": "running"}},
    {
        "event_type": "mock_agent.step_1",
        "agent_name": "analyst",
        "data": {"description": "分析用户目标并制定执行计划"},
    },
    {
        "event_type": "mock_agent.step_2",
        "agent_name": "executor",
        "data": {"description": "执行分析结果"},
    },
    {"event_type": "run.completed", "agent_name": "supervisor", "data": {"result": "success"}},
]


def run_mock_agent(run_id: uuid.UUID, session: Session) -> None:
    """
    执行 Mock Agent 的 5 步模拟流程。

    每步写入 agent_events、更新 agent_runs 状态、
    并通过 event_bus 发布实时事件到 Redis。

    参数：
        run_id: 要执行的 Run 的 UUID。
        session: SQLAlchemy 数据库会话。

    异常：
        ValueError: 当 run 不存在时。
    """
    run = session.query(AgentRun).filter(AgentRun.id == run_id).first()
    if run is None:
        raise ValueError(f"Run {run_id} 不存在")

    # 更新状态为 running
    run.status = RunStatus.running
    run.started_at = datetime.datetime.now(datetime.timezone.utc)
    session.commit()

    try:
        for i, step in enumerate(MOCK_STEPS, start=1):
            event = AgentEvent(
                id=uuid.uuid4(),
                run_id=run_id,
                event_type=step["event_type"],
                agent_name=step["agent_name"],
                data=step["data"],
                sequence=i,
            )
            session.add(event)
            session.commit()
            logger.info("Mock agent step %d: %s", i, step["event_type"])

            # 发布实时事件到 Redis
            try:
                from app.core.event_bus import event_bus

                event_bus.publish(run_id, {
                    "id": str(event.id),
                    "run_id": str(run_id),
                    "event_type": step["event_type"],
                    "agent_name": step["agent_name"],
                    "data": step["data"],
                    "sequence": i,
                    "created_at": event.created_at.isoformat() if event.created_at else None,
                })
            except Exception:
                logger.warning("Redis publish 失败，不影响数据库写入")

            # 步骤 2-3 之间模拟工作延迟
            if i in (2, 3):
                time.sleep(1.5)

        # 更新状态为 completed
        run.status = RunStatus.completed
        run.completed_at = datetime.datetime.now(datetime.timezone.utc)
        run.state_summary = {
            "phase": "completed",
            "tasks_total": 1,
            "tasks_done": 1,
        }
        session.commit()
        logger.info("Mock agent completed for run %s", run_id)

    except Exception:
        run.status = RunStatus.failed
        run.error_message = "Mock agent 执行失败"
        run.completed_at = datetime.datetime.now(datetime.timezone.utc)
        session.commit()
        logger.exception("Mock agent failed for run %s", run_id)
        raise
