"""
数据库种子数据脚本。

插入 demo user、demo run、demo task 和 demo events，
用于开发和测试环境验证数据库 schema 正确性。
使用固定 UUID 确保脚本可重复执行（先删除再插入）。
"""

import uuid

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.constants import DEMO_USER_ID
from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun, RunStatus
from app.models.agent_task import AgentTask, TaskStatus
from app.models.user import User

# 固定 UUID 确保种子数据可重复执行（DEMO_USER_ID 从 constants 共享）
DEMO_RUN_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
DEMO_TASK_ID = uuid.UUID("00000000-0000-0000-0000-000000000003")
DEMO_EVENT_CREATED_ID = uuid.UUID("00000000-0000-0000-0000-000000000004")
DEMO_EVENT_COMPLETED_ID = uuid.UUID("00000000-0000-0000-0000-000000000005")


def seed_database(engine=None) -> None:
    """
    执行种子数据插入。

    使用固定 UUID 插入 demo 数据，支持重复执行（先删除旧数据再插入）。
    插入内容：1 个 demo user、1 个 demo run（状态 completed）、
    1 个 demo task、2 个 demo events（run.created + run.completed）。

    参数：
        engine: 可选的 SQLAlchemy 引擎。未提供时从 Settings 创建。
    """
    own_engine = engine is None
    if own_engine:
        engine = create_engine(settings.database_url)
    Session = sessionmaker(bind=engine)

    with Session() as session:
        # 按依赖顺序删除旧数据（反向外键顺序）
        session.query(AgentEvent).filter(
            AgentEvent.id.in_([DEMO_EVENT_CREATED_ID, DEMO_EVENT_COMPLETED_ID])
        ).delete(synchronize_session=False)
        session.query(AgentTask).filter(
            AgentTask.id == DEMO_TASK_ID
        ).delete(synchronize_session=False)
        session.query(AgentRun).filter(
            AgentRun.id == DEMO_RUN_ID
        ).delete(synchronize_session=False)
        session.query(User).filter(
            User.id == DEMO_USER_ID
        ).delete(synchronize_session=False)
        session.commit()

        # 插入 demo user
        demo_user = User(
            id=DEMO_USER_ID,
            username="demo_user",
            email="demo@example.com",
        )
        session.add(demo_user)
        session.flush()

        # 插入 demo run（状态 completed）
        demo_run = AgentRun(
            id=DEMO_RUN_ID,
            user_id=DEMO_USER_ID,
            goal="演示 Agent 运行流程",
            status=RunStatus.completed,
            state_summary={"phase": "completed", "tasks_total": 1, "tasks_done": 1},
        )
        session.add(demo_run)
        session.flush()

        # 插入 demo task
        demo_task = AgentTask(
            id=DEMO_TASK_ID,
            run_id=DEMO_RUN_ID,
            agent_name="supervisor",
            description="分析用户目标并制定执行计划",
            status=TaskStatus.completed,
            output_summary="目标已分析完毕，制定了执行计划",
            order_index=0,
        )
        session.add(demo_task)
        session.flush()

        # 插入 demo events（append-only）
        event_created = AgentEvent(
            id=DEMO_EVENT_CREATED_ID,
            run_id=DEMO_RUN_ID,
            event_type="run.created",
            agent_name="supervisor",
            data={"goal": "演示 Agent 运行流程"},
            sequence=1,
        )
        event_completed = AgentEvent(
            id=DEMO_EVENT_COMPLETED_ID,
            run_id=DEMO_RUN_ID,
            task_id=DEMO_TASK_ID,
            event_type="run.completed",
            agent_name="supervisor",
            data={"result": "success"},
            sequence=2,
        )
        session.add(event_created)
        session.add(event_completed)

        session.commit()
        print("种子数据插入完成:")
        print(f"  - User: {demo_user.username} ({demo_user.id})")
        print(f"  - Run: {demo_run.goal} [{demo_run.status.value}] ({demo_run.id})")
        print(f"  - Task: {demo_task.description} [{demo_task.status.value}]")
        print(f"  - Events: {event_created.event_type}, {event_completed.event_type}")

    if own_engine:
        engine.dispose()


if __name__ == "__main__":
    seed_database()
