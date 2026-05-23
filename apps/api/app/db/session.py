"""
数据库引擎、会话工厂与 FastAPI 依赖注入。

创建同步 SQLAlchemy 引擎（psycopg 3 驱动），注册 pgvector 类型支持，
导出 SessionLocal 供 Celery Worker 直接使用，提供 get_db 生成器供 FastAPI 路由注入。
"""

import logging

from pgvector.psycopg import register_vector
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)

# 同步引擎：pool_pre_ping 检测断开的连接并自动重连
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def _register_pgvector(dbapi_connection, connection_record):
    """
    在每个新连接上注册 pgvector 类型。

    psycopg 3 需要显式注册才能正确序列化/反序列化 vector 类型数据。

    参数：
        dbapi_connection: psycopg 3 原生连接对象。
        connection_record: SQLAlchemy 连接池记录（未使用）。
    """
    try:
        register_vector(dbapi_connection)
    except Exception as e:
        # pgvector 扩展未安装时给出清晰提示
        logger.error(
            "pgvector 类型注册失败，请确认已运行 make migrate 且 "
            "PostgreSQL 已安装 vector 扩展。错误：%s",
            e,
        )
        raise


# 会话工厂：导出供 Celery Worker 直接使用
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
)


def get_db():
    """
    FastAPI 依赖注入：获取数据库会话。

    使用 yield 模式确保请求结束后会话自动关闭。

    返回：
        Generator[Session]: 数据库会话对象。

    示例：
        >>> @app.get("/users")
        ... def list_users(db: Session = Depends(get_db)):
        ...     return db.query(User).all()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
