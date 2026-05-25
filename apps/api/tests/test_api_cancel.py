"""
Cancel 端点测试。

验证 POST /api/runs/{run_id}/cancel 的正确性，
包括状态验证、Celery revoke 和事件写入。
"""

import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event as sa_event
from sqlalchemy.orm import sessionmaker

from pgvector.psycopg import register_vector

from app.core.constants import DEMO_USER_ID
from app.db.base import Base
from app.db.session import get_db
from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun, RunStatus
from app.models.user import User
from tests.conftest import _get_test_database_url


@pytest.fixture
def client():
    """
    创建 FastAPI 测试客户端并预插入 demo user。

    返回：
        TestClient: FastAPI 测试客户端实例。
    """
    from app.main import app as fastapi_app

    engine = create_engine(_get_test_database_url(), pool_pre_ping=True)

    @sa_event.listens_for(engine, "connect")
    def _register_pgvector(dbapi_connection, connection_record):
        register_vector(dbapi_connection)

    import app.models  # noqa: F401
    Base.metadata.create_all(engine)

    TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    with TestSession() as db:
        existing = db.query(User).filter(User.id == DEMO_USER_ID).first()
        if existing is None:
            db.add(User(id=DEMO_USER_ID, username="demo_user", email="demo@example.com"))
            db.commit()

    def _override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    fastapi_app.dependency_overrides[get_db] = _override_get_db

    # 禁用 Celery 任务派发（lazy import 场景，patch 模块级别）
    with patch("app.worker.tasks.run_agent_task") as mock_task:
        mock_task.delay.return_value.id = "fake-task-id"
        client = TestClient(fastapi_app)
        yield client

    Base.metadata.drop_all(engine)
    fastapi_app.dependency_overrides.clear()
    engine.dispose()


class TestCancelRun:
    """POST /api/runs/{run_id}/cancel 测试。"""

    def test_cancel_created_run_without_celery_task_id(self, client):
        """
        验证取消 created 状态的 run（无 celery_task_id），仅更新数据库。
        """
        # 创建 run（mock Celery 但不设置 celery_task_id）
        create_resp = client.post("/api/runs", json={"goal": "取消测试"})
        run_id = create_resp.json()["id"]

        # 手动清除 celery_task_id 模拟未被 Worker 拾取的情况
        from app.main import app as fastapi_app
        db_gen = fastapi_app.dependency_overrides[get_db]()
        db = next(db_gen)
        run = db.query(AgentRun).filter(AgentRun.id == uuid.UUID(run_id)).first()
        run.celery_task_id = None
        db.commit()
        db.close()

        response = client.post(f"/api/runs/{run_id}/cancel")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "cancelled"

    def test_cancel_running_run_with_celery_task_id(self, client):
        """
        验证取消 running 状态的 run（有 celery_task_id），调用 revoke。
        """
        create_resp = client.post("/api/runs", json={"goal": "取消 running"})
        run_id = create_resp.json()["id"]

        # 手动设置为 running 状态
        from app.main import app as fastapi_app
        db_gen = fastapi_app.dependency_overrides[get_db]()
        db = next(db_gen)
        run = db.query(AgentRun).filter(AgentRun.id == uuid.UUID(run_id)).first()
        run.status = RunStatus.running
        run.celery_task_id = "test-task-id-123"
        db.commit()
        db.close()

        with patch("app.worker.celery_app.celery_app") as mock_celery:
            response = client.post(f"/api/runs/{run_id}/cancel")
            assert response.status_code == 200
            assert response.json()["status"] == "cancelled"
            mock_celery.control.revoke.assert_called_once_with(
                "test-task-id-123", terminate=True
            )

    def test_cancel_completed_run_returns_409(self, client):
        """
        验证取消已完成的 run 返回 409 Conflict。
        """
        create_resp = client.post("/api/runs", json={"goal": "已完成"})
        run_id = create_resp.json()["id"]

        # 设置为 completed
        from app.main import app as fastapi_app
        db_gen = fastapi_app.dependency_overrides[get_db]()
        db = next(db_gen)
        run = db.query(AgentRun).filter(AgentRun.id == uuid.UUID(run_id)).first()
        run.status = RunStatus.completed
        db.commit()
        db.close()

        response = client.post(f"/api/runs/{run_id}/cancel")
        assert response.status_code == 409

    def test_cancel_nonexistent_run_returns_404(self, client):
        """
        验证取消不存在的 run 返回 404。
        """
        fake_id = "00000000-0000-0000-0000-999999999999"
        response = client.post(f"/api/runs/{fake_id}/cancel")
        assert response.status_code == 404

    def test_cancel_writes_cancel_event(self, client):
        """
        验证取消操作写入 agent_events（event_type=run.cancelled）。
        """
        create_resp = client.post("/api/runs", json={"goal": "事件验证"})
        run_id = create_resp.json()["id"]

        client.post(f"/api/runs/{run_id}/cancel")

        from app.main import app as fastapi_app
        db_gen = fastapi_app.dependency_overrides[get_db]()
        db = next(db_gen)
        events = (
            db.query(AgentEvent)
            .filter(
                AgentEvent.run_id == uuid.UUID(run_id),
                AgentEvent.event_type == "run.cancelled",
            )
            .all()
        )
        db.close()
        assert len(events) == 1
        assert events[0].data["reason"] == "用户取消"
