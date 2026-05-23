"""
用户模型。

定义系统用户表，作为 Agent 运行的所有者和权限主体。
"""

import datetime
import uuid

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, timestamp_updated, uuid_pk


class User(Base):
    """
    系统用户表。

    存储用户基本信息，作为 agent_runs 的所有者。
    """

    __tablename__ = "users"

    id: Mapped[uuid_pk]
    username: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    created_at: Mapped[timestamp_default]
    updated_at: Mapped[timestamp_updated]
