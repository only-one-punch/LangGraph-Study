"""
记忆条目模型。

定义 Agent 系统的长期记忆存储，支持情景记忆、语义记忆、
程序记忆和用户偏好四种类型，按作用域（用户/项目/Agent/程序级）管理。
"""

import enum
import uuid

from sqlalchemy import Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, timestamp_updated, uuid_pk


class MemoryScope(str, enum.Enum):
    """记忆作用域枚举。"""
    user = "user"
    project = "project"
    agent = "agent"
    procedural = "procedural"


class MemoryType(str, enum.Enum):
    """记忆类型枚举。"""
    episodic = "episodic"
    semantic = "semantic"
    procedural = "procedural"
    user_preference = "user_preference"


class MemoryStatus(str, enum.Enum):
    """记忆状态枚举。"""
    pending_approval = "pending_approval"
    active = "active"
    disabled = "disabled"


class MemoryItem(Base):
    """
    记忆条目表。

    存储 Agent 提炼后的结构化记忆事实，支持多种记忆类型和作用域。
    每条记忆可关联到特定用户或运行，并带有重要性和置信度评分。
    """

    __tablename__ = "memory_items"

    id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True,
        comment="用户偏好类型关联用户",
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_runs.id"), nullable=True,
        comment="情景记忆来源 run",
    )
    scope: Mapped[MemoryScope] = mapped_column(
        Enum(MemoryScope, name="memory_scope", create_constraint=True),
        nullable=False,
    )
    memory_type: Mapped[MemoryType] = mapped_column(
        Enum(MemoryType, name="memory_type", create_constraint=True),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="提炼后的记忆事实文本")
    importance: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="重要性评分 1-10",
    )
    confidence: Mapped[float] = mapped_column(
        nullable=False, comment="置信度评分 0-1",
    )
    status: Mapped[MemoryStatus] = mapped_column(
        Enum(MemoryStatus, name="memory_status", create_constraint=True),
        default=MemoryStatus.pending_approval,
        nullable=False,
    )
    source_summary: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="记忆来源摘要",
    )
    created_at: Mapped[timestamp_default]
    updated_at: Mapped[timestamp_updated]
