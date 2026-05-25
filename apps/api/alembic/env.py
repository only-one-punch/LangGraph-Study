"""
Alembic 迁移环境配置。

从 Pydantic Settings 动态读取数据库连接 URL，
导入所有模型以支持 autogenerate 自动检测 schema 变更，
注册 pgvector VECTOR 类型的自定义渲染器。
"""

import os
import sys
from logging.config import fileConfig

from alembic import context
from alembic.autogenerate import renderers
from pgvector.sqlalchemy import Vector as VECTOR
from sqlalchemy import engine_from_config, pool

# 将项目根目录加入 sys.path，确保 app 包可被正确导入
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from app.core.config import settings
from app.db.base import Base

# 导入所有模型模块，确保 Alembic autogenerate 能发现所有表
# 每添加新模型文件时需在此追加导入
from app.models import (  # noqa: F401
    user,
    agent_run,
    agent_task,
    agent_message,
    tool_call,
    agent_event,
    sandbox_artifact,
    memory_item,
    memory_embedding,
    eval_case,
    eval_result,
)

config = context.config

# 从 Pydantic Settings 动态设置数据库连接 URL
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


@renderers.dispatch_for(VECTOR)
def _render_vector(type_, autogen_context):
    """
    自定义渲染器：将 SQLAlchemy VECTOR 类型渲染为 Alembic 迁移脚本中的可读形式。

    参数：
        type_: SQLAlchemy VECTOR 类型实例。
        autogen_context: Alembic 自动生成上下文。

    返回：
        str: 渲染后的类型表达式，如 'VECTOR(1536)'。
    """
    return f"VECTOR({type_.dim})"


def run_migrations_offline() -> None:
    """
    离线模式运行迁移：生成 SQL 脚本而不连接数据库。

    适用于需要在目标数据库不可用时审查迁移 DDL 的场景。
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    在线模式运行迁移：连接数据库并执行迁移。

    使用连接池模式确保迁移过程中的连接管理安全。
    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
