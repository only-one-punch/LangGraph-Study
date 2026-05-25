"""
Celery 任务定义。

定义 run_agent_task 异步任务，在 Worker 中加载 Run
并调用 mock agent 执行。使用 lazy import 避免循环依赖。
"""

import logging
import uuid

from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="run_agent_task")
def run_agent_task(self, run_id: str) -> None:
    """
    异步执行 Agent Run 的 Celery 任务。

    在 Worker 进程中加载 Run 记录，调用 mock agent 执行流程，
    异常时更新状态为 failed。

    参数：
        self: Celery 任务实例（bind=True）。
        run_id: 要执行的 Run 的 UUID 字符串。
    """
    # lazy import 避免循环依赖
    from app.agents.mock_agent import run_mock_agent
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

        logger.info("开始执行 Run %s", run_id)
        run_mock_agent(run_uuid, session)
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
