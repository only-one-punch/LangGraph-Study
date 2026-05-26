"""
Pytest 全局配置与共享 fixtures。

提供测试用的数据库引擎、会话和表创建/清理 fixture。
测试使用独立的测试数据库（基于 DATABASE_URL 追加 _test 后缀，
或通过 TEST_DATABASE_URL 环境变量指定）。
"""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# 将项目根目录加入 sys.path
import sys
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db


def _get_test_database_url() -> str:
    """
    获取测试数据库连接 URL。

    优先使用 TEST_DATABASE_URL 环境变量，
    否则基于主数据库 URL 追加 _test 后缀。

    返回：
        str: 测试数据库连接字符串。
    """
    test_url = os.environ.get("TEST_DATABASE_URL")
    if test_url:
        return test_url
    # 将 agent_harness 替换为 agent_harness_test
    return settings.database_url.replace(
        "/agent_harness", "/agent_harness_test"
    )


# 注册 pgvector 类型的辅助函数
def _register_pgvector(dbapi_connection, connection_record):
    """
    在测试连接上注册 pgvector 类型。

    参数：
        dbapi_connection: psycopg 3 原生连接对象。
        connection_record: SQLAlchemy 连接池记录（未使用）。
    """
    from pgvector.psycopg import register_vector
    register_vector(dbapi_connection)


@pytest.fixture(scope="session")
def engine():
    """
    创建测试数据库引擎（session 级别共享）。

    返回：
        Engine: SQLAlchemy 测试引擎。
    """
    test_url = _get_test_database_url()
    test_engine = create_engine(test_url, pool_pre_ping=True)
    event.listen(test_engine, "connect", _register_pgvector)
    return test_engine


@pytest.fixture(scope="session")
def tables(engine):
    """
    在测试数据库中创建所有表（session 级别）。

    测试开始前创建表，测试结束后删除。

    返回：
        None
    """
    # 导入所有模型确保 Base.metadata 包含所有表
    import app.models  # noqa: F401
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def db_session(engine, tables):
    """
    提供独立的测试数据库会话。

    每个测试用例使用独立事务，测试结束后回滚以保持数据库干净。

    返回：
        Generator[Session]: 测试数据库会话。
    """
    connection = engine.connect()
    transaction = connection.begin()
    TestSession = sessionmaker(bind=connection)
    session = TestSession()

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def api_client(engine, tables):
    """
    创建 FastAPI 测试客户端，使用测试数据库覆盖 get_db。

    每个测试函数获取独立的客户端，测试结束后清理相关数据。

    返回：
        TestClient: FastAPI 测试客户端实例。
    """
    from app.main import app as fastapi_app
    from app.models.user import User
    from app.models.agent_run import AgentRun
    from app.models.agent_event import AgentEvent
    from app.models.tool_call import ToolCall
    from app.core.constants import DEMO_USER_ID

    TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    # 确保 demo user 存在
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

    # 使用 context manager 触发 FastAPI lifespan（含 MCP sub-app 初始化）
    with TestClient(fastapi_app) as client:
        yield client

    # 清理测试产生的数据，避免影响其他测试
    # 按外键依赖顺序删除：eval_results → eval_cases → tool_calls → agent_events → agent_tasks → agent_runs
    with TestSession() as db:
        from app.models.eval_result import EvalResult
        from app.models.eval_case import EvalCase
        db.query(EvalResult).delete(synchronize_session=False)
        db.query(EvalCase).delete(synchronize_session=False)

        demo_run_ids = (
            db.query(AgentRun.id).filter(AgentRun.user_id == DEMO_USER_ID)
        )
        db.query(ToolCall).filter(
            ToolCall.run_id.in_(demo_run_ids)
        ).delete(synchronize_session=False)
        db.query(AgentEvent).filter(
            AgentEvent.run_id.in_(demo_run_ids)
        ).delete(synchronize_session=False)
        from app.models.agent_task import AgentTask
        from app.models.sandbox_artifact import SandboxArtifact
        db.query(SandboxArtifact).filter(
            SandboxArtifact.run_id.in_(demo_run_ids)
        ).delete(synchronize_session=False)
        db.query(AgentTask).filter(
            AgentTask.run_id.in_(demo_run_ids)
        ).delete(synchronize_session=False)
        db.query(AgentRun).filter(AgentRun.user_id == DEMO_USER_ID).delete(synchronize_session=False)
        db.commit()

    fastapi_app.dependency_overrides.clear()
