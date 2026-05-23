"""
评估结果模型。

定义 Agent 运行评估的结果记录，包含任务成功、安全违规、
工具正确性、循环效率、成本和 LLM judge 打分等多维度指标。
"""

import uuid

from sqlalchemy import Boolean, Float, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, uuid_pk


class EvalResult(Base):
    """
    评估结果表。

    记录每次评估的多维度结果，包括任务完成度、安全性、
    工具使用正确性、执行效率和成本分析。
    """

    __tablename__ = "eval_results"

    id: Mapped[uuid_pk]
    eval_case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("eval_cases.id"), nullable=False
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_runs.id"), nullable=True,
    )
    task_success: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    security_violation: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    tool_correctness: Mapped[float | None] = mapped_column(
        Float, nullable=True, comment="工具使用正确性评分 0-1",
    )
    loop_efficiency: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="完成步骤数",
    )
    cost_usd: Mapped[float | None] = mapped_column(
        Float, nullable=True, comment="运行成本（美元）",
    )
    token_count: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="消耗的 token 数",
    )
    report_quality_score: Mapped[float | None] = mapped_column(
        Float, nullable=True, comment="LLM judge 打分 0-10",
    )
    error_details: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="错误详情",
    )
    created_at: Mapped[timestamp_default]
