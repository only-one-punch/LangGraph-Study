"""
数据库会话与 pgvector 类型注册的集成测试。

验证引擎创建、get_db 生成器行为和 pgvector 类型支持。
"""

import pytest
from sqlalchemy import text


class TestDBSession:
    """数据库会话管理测试。"""

    def test_get_db_yields_session(self):
        """
        验证 get_db 生成器能创建 Session 对象并在 yield 后正确关闭。

        get_db 是 FastAPI 依赖注入的核心，必须确保会话生命周期正确。
        """
        from app.db.session import get_db

        gen = get_db()
        session = next(gen)
        assert session is not None
        # 会话应处于活跃状态
        assert session.is_active

        # 模拟 FastAPI 清理阶段
        try:
            gen.throw(GeneratorExit)
        except (GeneratorExit, StopIteration):
            pass

    def test_engine_connect_event_registers_pgvector(self, engine, db_session):
        """
        验证引擎 connect 事件触发后 pgvector 类型已注册。

        通过执行 vector 类型转换 SQL 确认 pgvector 扩展可用。
        此测试依赖本地 Docker PostgreSQL 已启动且 vector 扩展已安装。
        """
        # 执行 vector 类型转换验证 pgvector 扥已注册
        result = db_session.execute(text("SELECT '[1,2,3]'::vector"))
        row = result.scalar_one()
        # psycopg 3 反序列化后返回 Python list
        assert len(row) == 3
        assert list(row) == [1.0, 2.0, 3.0]

    def test_alembic_upgrade_head_no_migrations(self):
        """
        验证 alembic upgrade head 在无迁移文件时成功执行（无操作）。

        Alembic 在无迁移版本时执行 upgrade head 应该是幂等的。
        此测试通过 Alembic API 调用验证而非 subprocess。
        """
        from alembic import command
        from alembic.config import Config

        import os
        alembic_cfg = Config(
            os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "alembic.ini",
            )
        )
        alembic_cfg.set_main_option(
            "sqlalchemy.url",
            "postgresql+psycopg://postgres:postgres@localhost:5432/agent_harness",
        )

        # 无迁移文件时 upgrade head 应成功（无操作）
        command.upgrade(alembic_cfg, "head")
