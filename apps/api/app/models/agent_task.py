"""
Agent 任务模型。

定义一次 Agent 运行中的具体任务分解记录，支持子任务嵌套
和任务间依赖关系。每个任务由指定 Agent 执行。
"""

import enum
import uuid

from sqlalchemy import Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, timestamp_updated, uuid_pk


class TaskStatus(str, enum.Enum):
    """任务状态枚举。"""
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    skipped = "skipped"


class AgentTask(Base):
    """
    Agent 任务表。

    将 AgentRun 的目标分解为具体任务，支持嵌套和依赖关系。
    每个 task 由指定的 Agent 负责执行。
    """

    __tablename__ = "agent_tasks"

    id: Mapped[uuid_pk]
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_runs.id"), nullable=False
    )
    parent_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_tasks.id"), nullable=True,
        comment="父任务 ID，支持子任务嵌套",
    )
    agent_name: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="执行此任务的 Agent 名称",
    )
    description: Mapped[str] = mapped_column(Text, nullable=False, comment="任务描述")
    status: Mapped[TaskStatus] = mapped_column(
        Enum(TaskStatus, name="task_status", create_constraint=True),
        default=TaskStatus.pending,
        nullable=False,
    )
    output_summary: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="子 Agent 返回的摘要",
    )
    order_index: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="任务在 plan 中的顺序",
    )
    depends_on: Mapped[list | None] = mapped_column(
        JSONB, nullable=True, comment="依赖的任务 ID 列表",
    )
    created_at: Mapped[timestamp_default]
    updated_at: Mapped[timestamp_updated]
