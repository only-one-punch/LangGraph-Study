"""
Run CRUD API 集成测试。

验证 POST/GET/GET:id 三个端点的正确性，
包括创建、列表查询、详情查询和错误处理。
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from pgvector.psycopg import register_vector

from app.core.constants import DEMO_USER_ID
from app.db.base import Base
from app.db.session import get_db
from app.models.user import User
from tests.conftest import _get_test_database_url


@pytest.fixture
def client():
    """
    创建 FastAPI 测试客户端。

    使用独立的测试数据库，预插入 demo user，
    每次测试结束后清理表数据。

    返回：
        TestClient: FastAPI 测试客户端实例。
    """
    from app.main import app as fastapi_app

    engine = create_engine(_get_test_database_url(), pool_pre_ping=True)

    @event.listens_for(engine, "connect")
    def _register_pgvector(dbapi_connection, connection_record):
        register_vector(dbapi_connection)

    # 导入所有模型确保 Base.metadata 包含所有表
    import app.models  # noqa: F401
    Base.metadata.create_all(engine)

    TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    # 插入 demo user（满足外键约束）
    with TestSession() as db:
        existing = db.query(User).filter(User.id == DEMO_USER_ID).first()
        if existing is None:
            db.add(User(
                id=DEMO_USER_ID,
                username="demo_user",
                email="demo@example.com",
            ))
            db.commit()

    def _override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(fastapi_app)

    yield client

    Base.metadata.drop_all(engine)
    fastapi_app.dependency_overrides.clear()
    engine.dispose()


class TestCreateRun:
    """POST /api/runs 创建 Run 测试。"""

    def test_create_run_returns_run_id_and_created_status(self, client):
        """
        验证创建 run 返回 run_id 和 status=created。

        正常创建应返回 201 状态码，id 非空，
        status 为 created，goal 与输入一致。
        """
        response = client.post("/api/runs", json={"goal": "测试目标"})
        assert response.status_code == 201
        data = response.json()
        assert data["id"] is not None
        assert data["status"] == "created"
        assert data["goal"] == "测试目标"

    def test_create_run_with_empty_goal_returns_422(self, client):
        """
        验证空 goal 返回 422 验证错误。
        """
        response = client.post("/api/runs", json={"goal": ""})
        assert response.status_code == 422


class TestListRuns:
    """GET /api/runs 列表查询测试。"""

    def test_list_runs_returns_created_run(self, client):
        """
        验证列表包含刚创建的 run。
        """
        client.post("/api/runs", json={"goal": "列表测试目标"})

        response = client.get("/api/runs")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert data["total"] >= 1
        goals = [r["goal"] for r in data["items"]]
        assert "列表测试目标" in goals

    def test_list_runs_filter_by_status(self, client):
        """
        验证 status 筛选仅返回对应状态的 run。
        """
        response = client.get("/api/runs", params={"status": "completed"})
        assert response.status_code == 200
        data = response.json()
        for item in data["items"]:
            assert item["status"] == "completed"

    def test_list_runs_pagination(self, client):
        """
        验证分页参数 limit 和 offset 正常工作。
        """
        response = client.get("/api/runs", params={"limit": 1, "offset": 0})
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) <= 1


class TestGetRun:
    """GET /api/runs/{run_id} 详情查询测试。"""

    def test_get_run_returns_detail(self, client):
        """
        验证查询已有 run 返回完整详情。
        """
        create_resp = client.post("/api/runs", json={"goal": "详情测试"})
        run_id = create_resp.json()["id"]

        response = client.get(f"/api/runs/{run_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == run_id
        assert data["goal"] == "详情测试"
        assert data["status"] == "created"

    def test_get_nonexistent_run_returns_404(self, client):
        """
        验证查询不存在的 run 返回 404。
        """
        fake_id = "00000000-0000-0000-0000-999999999999"
        response = client.get(f"/api/runs/{fake_id}")
        assert response.status_code == 404
