"""
Agent 事件模型。

定义 append-only 的事件流追踪表，记录 Agent 运行过程中的
所有关键事件（运行创建、Agent 步进、工具调用/返回等），
用于前端时间线展示和运行回放。
"""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, uuid_pk


class AgentEvent(Base):
    """
    Agent 事件表（append-only event log）。

    记录 Agent 运行过程中的不可变事件流。
    不设置 updated_at，应用层不执行 UPDATE/DELETE 操作。
    P2 阶段可考虑添加 PostgreSQL trigger 或 role-based REVOKE 强制执行。
    """

    __tablename__ = "agent_events"

    id: Mapped[uuid_pk]
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_runs.id"), nullable=False
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_tasks.id"), nullable=True,
    )
    event_type: Mapped[str] = mapped_column(
        String(255), nullable=False,
        comment="事件类型如 run.created / agent.step / tool.call / tool.result",
    )
    agent_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="产生事件的 Agent",
    )
    data: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="事件负载，结构因 event_type 而异",
    )
    sequence: Mapped[int] = mapped_column(
        Integer, nullable=False,
        comment="事件在 run 内的顺序号，用于前端时间线排序",
    )
    created_at: Mapped[timestamp_default]
