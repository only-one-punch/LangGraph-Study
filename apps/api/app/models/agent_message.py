"""
Agent 消息模型。

定义 Agent 对话流中的消息记录，支持 human/ai/system/tool 四种角色。
消息是 Agent 间通信和对外输出的基本单元。
"""

import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, uuid_pk


class MessageRole(str, enum.Enum):
    """消息角色枚举。"""
    human = "human"
    ai = "ai"
    system = "system"
    tool = "tool"


class AgentMessage(Base):
    """
    Agent 消息表。

    记录 Agent 运行过程中的所有对话消息，包括用户输入、
    Agent 回复、系统提示和工具调用结果。
    """

    __tablename__ = "agent_messages"

    id: Mapped[uuid_pk]
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_runs.id"), nullable=False
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_tasks.id"), nullable=True,
    )
    role: Mapped[MessageRole] = mapped_column(
        Enum(MessageRole, name="message_role", create_constraint=True),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    agent_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="产生此消息的 Agent",
    )
    metadata_json: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="额外元数据如 tool_call_id 等",
    )
    created_at: Mapped[timestamp_default]
