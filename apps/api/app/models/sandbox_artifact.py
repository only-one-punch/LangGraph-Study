"""
沙箱产物模型。

定义 Agent 在 Docker 沙箱中生成的文件产物记录，
包含文件路径、内容、语言标识和安全等级。
"""

import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, uuid_pk


class SecurityLevel(str, enum.Enum):
    """文件安全等级枚举。"""
    safe = "safe"
    reviewed = "reviewed"
    blocked = "blocked"


class SandboxArtifact(Base):
    """
    沙箱产物表。

    记录 Agent 在 Docker 沙箱中生成的文件，
    支持安全审查和前端语法高亮展示。
    """

    __tablename__ = "sandbox_artifacts"

    id: Mapped[uuid_pk]
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_runs.id"), nullable=False
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_tasks.id"), nullable=True,
    )
    file_path: Mapped[str] = mapped_column(
        String(500), nullable=False, comment="沙箱内相对路径",
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="文件内容或摘要",
    )
    language: Mapped[str | None] = mapped_column(
        String(100), nullable=True, comment="编程语言标识，用于前端语法高亮",
    )
    security_level: Mapped[SecurityLevel] = mapped_column(
        Enum(SecurityLevel, name="security_level", create_constraint=True),
        default=SecurityLevel.safe,
        nullable=False,
    )
    created_at: Mapped[timestamp_default]
