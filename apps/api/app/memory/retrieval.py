"""
记忆检索服务。

基于 pgvector 余弦距离的混合检索，支持按 scope 过滤、
相似度去重和 top-k 结果排序，为 P8 记忆系统提供检索基础设施。
"""

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.memory_embedding import MemoryEmbedding
from app.models.memory_item import MemoryItem, MemoryScope, MemoryStatus

logger = logging.getLogger(__name__)


@dataclass
class MemorySearchResult:
    """
    功能：
        记忆检索结果条目。

    属性：
        memory_item: 匹配到的 MemoryItem 记录。
        similarity: 余弦相似度（0-2，越小越相似）。
    """
    memory_item: MemoryItem
    similarity: float


class MemoryRetrievalService:
    """
    功能：
        记忆检索服务，基于 pgvector 向量检索和 metadata 过滤。

    提供混合检索（embedding + scope 过滤）和去重检查功能，
    支持 P8 记忆系统的写入前去重和运行时检索。
    """

    def search(
        self,
        session: Session,
        query_embedding: list[float],
        scope: MemoryScope | None = None,
        top_k: int = 5,
    ) -> list[MemorySearchResult]:
        """
        功能：
            基于向量相似度检索 active 状态的记忆。

        使用 pgvector 的 <=> 余弦距离操作符排序，
        可选按 scope 过滤，返回 top-k 结果。

        参数：
            session: SQLAlchemy 数据库会话。
            query_embedding: 查询文本的 embedding 向量。
            scope: 可选的作用域过滤条件。
            top_k: 返回的最大结果数。

        返回：
            list[MemorySearchResult]: 按相似度排序的检索结果。
        """
        # 将向量转换为 PostgreSQL 数组字符串
        vector_str = "[" + ",".join(str(v) for v in query_embedding) + "]"

        # 构建原始 SQL 查询（使用 pgvector 余弦距离操作符）
        sql = """
            SELECT
                mi.*,
                me.embedding <=> :query_vector::vector AS distance
            FROM memory_items mi
            JOIN memory_embeddings me ON me.memory_item_id = mi.id
            WHERE mi.status = :status
        """
        params: dict = {
            "query_vector": vector_str,
            "status": MemoryStatus.active.value,
        }

        if scope is not None:
            sql += " AND mi.scope = :scope"
            params["scope"] = scope.value

        sql += " ORDER BY me.embedding <=> :query_vector::vector LIMIT :limit"
        params["limit"] = top_k

        try:
            rows = session.execute(text(sql), params).fetchall()
            results = []
            for row in rows:
                # row[0] 是 id，需要重新查询 MemoryItem 以获取完整对象
                item = session.query(MemoryItem).filter(
                    MemoryItem.id == row[0]
                ).first()
                if item:
                    results.append(MemorySearchResult(
                        memory_item=item,
                        similarity=float(row[-1]),
                    ))
            return results
        except Exception:
            logger.warning("记忆检索失败", exc_info=True)
            return []

    def check_duplicate(
        self,
        session: Session,
        content: str,
        content_embedding: list[float],
        threshold: float = 0.05,
    ) -> MemoryItem | None:
        """
        功能：
            检查是否存在语义重复的 active 记忆。

        使用余弦距离检查是否有相似度超过阈值的已有记忆，
        用于写入前去重，避免记忆无限膨胀。

        参数：
            session: SQLAlchemy 数据库会话。
            content: 待检查的内容文本。
            content_embedding: 内容的 embedding 向量。
            threshold: 余弦距离阈值（越小表示越相似），默认 0.05。

        返回：
            MemoryItem | None: 找到的相似记忆，无则返回 None。
        """
        vector_str = "[" + ",".join(str(v) for v in content_embedding) + "]"

        sql = """
            SELECT mi.id
            FROM memory_items mi
            JOIN memory_embeddings me ON me.memory_item_id = mi.id
            WHERE mi.status = :status
              AND me.embedding <=> :query_vector::vector < :threshold
            ORDER BY me.embedding <=> :query_vector::vector
            LIMIT 1
        """
        try:
            row = session.execute(text(sql), {
                "query_vector": vector_str,
                "status": MemoryStatus.active.value,
                "threshold": threshold,
            }).fetchone()

            if row:
                return session.query(MemoryItem).filter(
                    MemoryItem.id == row[0]
                ).first()
            return None
        except Exception:
            logger.warning("记忆去重检查失败", exc_info=True)
            return None

    def store_embedding(
        self,
        session: Session,
        memory_item_id: uuid.UUID,
        embedding: list[float],
        model_name: str = "",
    ) -> MemoryEmbedding | None:
        """
        功能：
            将 embedding 向量写入 memory_embeddings 表。

        参数：
            session: SQLAlchemy 数据库会话。
            memory_item_id: 关联的 MemoryItem ID。
            embedding: embedding 向量。
            model_name: 使用的 embedding 模型名称。

        返回：
            MemoryEmbedding | None: 写入成功返回记录，失败返回 None。
        """
        try:
            record = MemoryEmbedding(
                memory_item_id=memory_item_id,
                embedding=embedding,
                embedding_model=model_name or "text-embedding-3-small",
            )
            session.add(record)
            session.commit()
            return record
        except Exception:
            logger.warning("Embedding 写入失败", exc_info=True)
            session.rollback()
            return None


# 模块级单例
memory_retrieval_service = MemoryRetrievalService()
