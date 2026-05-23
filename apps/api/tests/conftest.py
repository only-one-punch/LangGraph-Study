"""
Pytest 全局配置与共享 fixtures。

提供测试用的数据库引擎、会话和表创建/清理 fixture。
测试使用独立的测试数据库（基于 DATABASE_URL 追加 _test 后缀，
或通过 TEST_DATABASE_URL 环境变量指定）。
"""

import os

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# 将项目根目录加入 sys.path
import sys
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from app.core.config import settings
from app.db.base import Base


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
