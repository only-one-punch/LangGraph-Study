"""
评估用例模型。

定义自动化评估的测试用例，包含任务描述、难度、预期工具调用
和断言规则。P1 阶段预定义 schema，P11 阶段实际使用。
"""

import uuid

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, timestamp_updated, uuid_pk


class EvalCase(Base):
    """
    评估用例表。

    预定义的评估场景，包含任务描述、难度级别、
    预期工具调用和断言规则。P11 阶段用于 Agent 自动化评估。
    """

    __tablename__ = "eval_cases"

    id: Mapped[uuid_pk]
    name: Mapped[str] = mapped_column(String(255), nullable=False, comment="用例名称")
    description: Mapped[str] = mapped_column(Text, nullable=False, comment="任务描述")
    difficulty: Mapped[str | None] = mapped_column(
        String(50), nullable=True, comment="难度：easy/medium/hard",
    )
    expected_tools: Mapped[list | None] = mapped_column(
        JSONB, nullable=True, comment="预期调用的工具列表",
    )
    assertions: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="断言规则",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False,
    )
    created_at: Mapped[timestamp_default]
    updated_at: Mapped[timestamp_updated]
