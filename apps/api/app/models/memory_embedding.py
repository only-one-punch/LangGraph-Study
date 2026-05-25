"""
记忆向量嵌入模型。

定义记忆条目的向量嵌入表示，使用 pgvector VECTOR(1536) 类型
存储 OpenAI text-embedding-3-small 模型的输出，用于语义搜索。
与 memory_items 形成一对一关系。
"""

import uuid

from pgvector.sqlalchemy import Vector as VECTOR
from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, timestamp_default, uuid_pk


class MemoryEmbedding(Base):
    """
    记忆向量嵌入表。

    每条 memory_item 对应一个向量嵌入，使用 pgvector 的 VECTOR(1536) 类型。
    1536 维度对应 OpenAI text-embedding-3-small 模型输出。
    如需支持其他维度的嵌入模型，需创建新表或做数据迁移。
    """

    __tablename__ = "memory_embeddings"

    id: Mapped[uuid_pk]
    memory_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("memory_items.id"),
        unique=True,
        nullable=False,
        comment="对应 memory_item 的一对一关系",
    )
    # VECTOR 不是标准 Python 类型，使用 mapped_column 裸声明而非 Mapped[] 注解
    embedding = mapped_column(VECTOR(1536), nullable=True, comment="嵌入向量")
    embedding_model: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="使用的嵌入模型名称",
    )
    created_at: Mapped[timestamp_default]
