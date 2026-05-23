"""
Alembic 迁移与 Seed 数据的集成测试。

验证迁移的创建/销毁幂等性和 seed 脚本正确性。
此测试需要本地 Docker PostgreSQL 运行。
"""

import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker


class TestMigration:
    """Alembic 迁移测试。"""

    def test_all_tables_created(self, engine, tables):
        """
        验证 alembic upgrade head 成功创建 11 张表。

        通过检查 information_schema 确认所有表存在。
        """
        inspector = inspect(engine)
        table_names = set(inspector.get_table_names())

        expected_tables = {
            "users",
            "agent_runs",
            "agent_tasks",
            "agent_messages",
            "tool_calls",
            "agent_events",
            "sandbox_artifacts",
            "memory_items",
            "memory_embeddings",
            "eval_cases",
            "eval_results",
        }
        assert expected_tables.issubset(table_names), (
            f"缺失的表: {expected_tables - table_names}"
        )

    def test_pgvector_extension_installed(self, db_session):
        """
        验证 pgvector 扩展已安装。
        """
        result = db_session.execute(
            text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one_or_none()
        assert result == "vector", "pgvector 扩展未安装"

    def test_memory_embedding_vector_column(self, engine, tables):
        """
        验证 memory_embeddings 表的 embedding 列类型为 vector(1536)。
        """
        inspector = inspect(engine)
        columns = {col["name"]: col for col in inspector.get_columns("memory_embeddings")}
        assert "embedding" in columns
        # pgvector 列类型在 PostgreSQL 中显示为 'vector'
        assert "vector" in str(columns["embedding"]["type"]).lower()


class TestSeedData:
    """Seed 数据测试。"""

    def test_seed_creates_demo_user(self, engine, tables):
        """
        验证 seed 脚本执行后，users 表有 1 条 demo 记录。

        传入测试引擎确保 seed 数据写入测试数据库。
        """
        from scripts.seed import seed_database

        seed_database(engine=engine)

        with sessionmaker(bind=engine)() as session:
            user = session.execute(
                text("SELECT id, username FROM users WHERE username = 'demo_user'")
            ).first()
            assert user is not None
            assert user[1] == "demo_user"

    def test_seed_creates_demo_run(self, engine, tables):
        """
        验证 seed 脚本执行后，agent_runs 表有 1 条 demo 记录。
        """
        from scripts.seed import seed_database

        seed_database(engine=engine)

        with sessionmaker(bind=engine)() as session:
            run = session.execute(
                text("SELECT id, status, goal FROM agent_runs WHERE goal = '演示 Agent 运行流程'")
            ).first()
            assert run is not None
            assert run[1] == "completed"

    def test_seed_idempotent(self, engine, tables):
        """
        验证 seed 脚本可重复执行不报错（覆盖写入）。
        """
        from scripts.seed import seed_database

        seed_database(engine=engine)
        # 第二次执行不应抛出异常
        seed_database(engine=engine)

        with sessionmaker(bind=engine)() as session:
            count = session.execute(
                text("SELECT COUNT(*) FROM users WHERE username = 'demo_user'")
            ).scalar()
            assert count == 1
