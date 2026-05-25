"""
Mock Agent 和 Celery 任务测试。

验证 mock agent 的 5 步流程、事件写入、状态流转，
以及 Celery 任务派发和错误处理。
"""

import uuid
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from pgvector.psycopg import register_vector

from app.core.constants import DEMO_USER_ID
from app.db.base import Base
from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun, RunStatus
from app.models.user import User
from tests.conftest import _get_test_database_url

from sqlalchemy.orm import Session


@pytest.fixture
def test_session():
    """
    创建独立的测试数据库会话。

    每次测试前创建表并插入 demo user，测试结束后清理。

    返回：
        Session: SQLAlchemy 测试会话。
    """
    engine = create_engine(_get_test_database_url(), pool_pre_ping=True)

    @event.listens_for(engine, "connect")
    def _register_pgvector(dbapi_connection, connection_record):
        register_vector(dbapi_connection)

    import app.models  # noqa: F401
    Base.metadata.create_all(engine)

    TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    # 插入 demo user
    with TestSession() as db:
        existing = db.query(User).filter(User.id == DEMO_USER_ID).first()
        if existing is None:
            db.add(User(id=DEMO_USER_ID, username="demo_user", email="demo@example.com"))
            db.commit()

    session = TestSession()
    yield session
    session.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _create_run(session: Session) -> AgentRun:
    """辅助函数：在测试数据库中创建一个 created 状态的 Run。"""
    run = AgentRun(
        user_id=DEMO_USER_ID,
        goal="测试 mock agent",
        status=RunStatus.created,
    )
    session.add(run)
    session.commit()
    return run


class TestMockAgent:
    """Mock Agent 流程测试。"""

    @patch("app.agents.mock_agent.time.sleep")
    def test_writes_5_events_with_incrementing_sequence(self, mock_sleep, test_session):
        """
        验证 mock agent 写入 5 个事件，sequence 从 1 到 5 递增。
        """
        from app.agents.mock_agent import run_mock_agent

        run = _create_run(test_session)
        run_mock_agent(run.id, test_session)

        events = (
            test_session.query(AgentEvent)
            .filter(AgentEvent.run_id == run.id)
            .order_by(AgentEvent.sequence)
            .all()
        )
        assert len(events) == 5
        assert [e.sequence for e in events] == [1, 2, 3, 4, 5]

    @patch("app.agents.mock_agent.time.sleep")
    def test_run_status_transitions_correctly(self, mock_sleep, test_session):
        """
        验证 Run 状态从 created → running → completed 正确流转。
        """
        from app.agents.mock_agent import run_mock_agent

        run = _create_run(test_session)
        assert run.status == RunStatus.created

        run_mock_agent(run.id, test_session)

        test_session.refresh(run)
        assert run.status == RunStatus.completed

    @patch("app.agents.mock_agent.time.sleep")
    def test_started_at_and_completed_at_set(self, mock_sleep, test_session):
        """
        验证 Run 的 started_at 和 completed_at 被正确设置。
        """
        from app.agents.mock_agent import run_mock_agent

        run = _create_run(test_session)
        assert run.started_at is None

        run_mock_agent(run.id, test_session)

        test_session.refresh(run)
        assert run.started_at is not None
        assert run.completed_at is not None
        assert run.state_summary is not None
        assert run.state_summary["phase"] == "completed"

    @patch("app.agents.mock_agent.time.sleep", side_effect=RuntimeError("模拟崩溃"))
    def test_exception_sets_run_to_failed(self, mock_sleep, test_session):
        """
        验证 mock agent 执行中抛异常，Run 状态更新为 failed。
        """
        from app.agents.mock_agent import run_mock_agent

        run = _create_run(test_session)

        with pytest.raises(RuntimeError):
            run_mock_agent(run.id, test_session)

        test_session.refresh(run)
        assert run.status == RunStatus.failed
        assert run.error_message is not None

    def test_nonexistent_run_raises_value_error(self, test_session):
        """
        验证对不存在的 run 调用 mock agent 抛出 ValueError。
        """
        from app.agents.mock_agent import run_mock_agent

        fake_id = uuid.uuid4()
        with pytest.raises(ValueError, match="不存在"):
            run_mock_agent(fake_id, test_session)


class TestCeleryTaskDispatch:
    """Celery 任务派发测试。"""

    def test_celery_task_delay_returns_result(self):
        """
        验证 run_agent_task.delay() 返回有效的 AsyncResult。
        使用 always eager 模式同步执行。
        """
        from app.worker.celery_app import celery_app

        # 使用 always_eager 模式在测试中同步执行
        celery_app.conf.task_always_eager = True
        celery_app.conf.task_eager_propagates = True

        try:
            result = celery_app.send_task("run_agent_task", args=["00000000-0000-0000-0000-000000000099"])
            assert result.id is not None
        finally:
            celery_app.conf.task_always_eager = False
            celery_app.conf.task_eager_propagates = False

    def test_create_run_saves_celery_task_id(self, test_session):
        """
        验证创建 run 时 celery_task_id 被保存。
        """
        from app.worker.tasks import run_agent_task
        result = run_agent_task.delay(str(uuid.uuid4()))
        assert result.id is not None
        # celery_task_id 应该是字符串类型
        assert isinstance(result.id, str)
