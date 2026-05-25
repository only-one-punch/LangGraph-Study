"""
Agent 运行模型。

定义一次 Agent 团队协作的完整运行记录，包含目标、状态、
沙箱路径和业务状态摘要。是 Agent 系统的核心调度单元。
"""

import datetime
import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, timestamp_updated, uuid_pk


class RunStatus(str, enum.Enum):
    """Agent 运行状态枚举。"""
    created = "created"
    planning = "planning"
    running = "running"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class AgentRun(Base):
    """
    Agent 运行记录表。

    每条记录代表一次 Agent 团队协作的完整生命周期，
    从用户提交目标到最终完成或失败。
    """

    __tablename__ = "agent_runs"

    id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    thread_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True,
        comment="LangGraph 检查点恢复用的线程 ID",
    )
    celery_task_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True,
        comment="Celery 异步任务的 task_id，用于 cancel 和状态追踪",
    )
    goal: Mapped[str] = mapped_column(Text, nullable=False, comment="用户输入的运行目标")
    status: Mapped[RunStatus] = mapped_column(
        Enum(RunStatus, name="run_status", create_constraint=True),
        default=RunStatus.created,
        nullable=False,
    )
    sandbox_path: Mapped[str | None] = mapped_column(
        String(500), nullable=True, comment="沙箱工作目录路径",
    )
    state_summary: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True,
        comment="业务状态摘要：任务进度、当前阶段、关键产物引用",
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    completed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[timestamp_default]
    updated_at: Mapped[timestamp_updated]
