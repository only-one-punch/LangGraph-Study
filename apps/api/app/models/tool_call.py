"""
工具调用审计模型。

记录 Agent 对工具的每次调用，包含完整的输入/输出、
执行状态和耗时信息，用于审计和回溯分析。
"""

import enum
import uuid

from sqlalchemy import Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, uuid_pk


class ToolCallStatus(str, enum.Enum):
    """工具调用状态枚举。"""
    pending = "pending"
    success = "success"
    error = "error"
    timeout = "timeout"
    permission_denied = "permission_denied"


class ToolCall(Base):
    """
    工具调用审计表。

    完整记录每次工具调用的上下文和结果，包括调用方、
    工具标识、输入输出参数、执行耗时和错误分类。
    """

    __tablename__ = "tool_calls"

    id: Mapped[uuid_pk]
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_runs.id"), nullable=False
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_tasks.id"), nullable=True,
    )
    caller: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="调用方 Agent 名称，用于 ACL 校验",
    )
    tool_name: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="工具标识，如 sandbox.execute_command",
    )
    input_json: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="工具输入参数",
    )
    output_json: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="工具返回结果",
    )
    status: Mapped[ToolCallStatus] = mapped_column(
        Enum(ToolCallStatus, name="tool_call_status", create_constraint=True),
        default=ToolCallStatus.pending,
        nullable=False,
    )
    duration_ms: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="执行耗时（毫秒）",
    )
    error_code: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="错误分类如 TOOL_VALIDATION_ERROR",
    )
    created_at: Mapped[timestamp_default]
