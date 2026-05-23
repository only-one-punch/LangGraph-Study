"""
记忆模型的集成测试。

验证 memory_items 和 memory_embeddings 表的枚举映射、
向量数据读写和一对一唯一约束。
"""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models.agent_run import AgentRun
from app.models.memory_embedding import MemoryEmbedding
from app.models.memory_item import MemoryItem, MemoryScope, MemoryStatus, MemoryType
from app.models.user import User


def _create_user(db_session) -> User:
    """创建测试用户并返回。"""
    user = User(username="memory_test_user")
    db_session.add(user)
    db_session.flush()
    return user


class TestMemoryItemModel:
    """记忆条目模型测试。"""

    def test_create_memory_with_enums(self, db_session):
        """
        验证 MemoryItem 写入并查询，scope/memory_type 枚举正确映射。
        """
        user = _create_user(db_session)
        memory = MemoryItem(
            user_id=user.id,
            scope=MemoryScope.user,
            memory_type=MemoryType.user_preference,
            content="用户偏好使用 Python 进行数据分析",
            importance=8,
            confidence=0.95,
            status=MemoryStatus.active,
        )
        db_session.add(memory)
        db_session.flush()

        result = db_session.execute(
            select(MemoryItem).where(
                MemoryItem.memory_type == MemoryType.user_preference
            )
        ).scalar_one()
        assert result.scope == MemoryScope.user
        assert result.memory_type == MemoryType.user_preference
        assert result.status == MemoryStatus.active
        assert result.importance == 8


class TestMemoryEmbeddingModel:
    """记忆向量嵌入模型测试。"""

    def test_write_and_read_vector(self, db_session):
        """
        验证 MemoryEmbedding 写入向量数据，读取时返回正确维度。

        pgvector 通过 register_vector 将 Python list 映射为 vector 类型。
        """
        user = _create_user(db_session)
        memory = MemoryItem(
            user_id=user.id,
            scope=MemoryScope.agent,
            memory_type=MemoryType.semantic,
            content="LangGraph 是构建 Agent 工作流的框架",
            importance=7,
            confidence=0.85,
        )
        db_session.add(memory)
        db_session.flush()

        # 创建 1536 维度的模拟向量
        embedding_data = [0.1] * 1536
        embedding = MemoryEmbedding(
            memory_item_id=memory.id,
            embedding=embedding_data,
            embedding_model="text-embedding-3-small",
        )
        db_session.add(embedding)
        db_session.flush()

        result = db_session.execute(
            select(MemoryEmbedding).where(
                MemoryEmbedding.memory_item_id == memory.id
            )
        ).scalar_one()
        assert result.embedding is not None
        assert len(result.embedding) == 1536
        assert result.embedding[0] == pytest.approx(0.1, abs=0.01)

    def test_nullable_embedding(self, db_session):
        """
        验证 MemoryEmbedding.embedding 接受 None（nullable）。
        """
        user = _create_user(db_session)
        memory = MemoryItem(
            user_id=user.id,
            scope=MemoryScope.procedural,
            memory_type=MemoryType.procedural,
            content="如何创建文件",
            importance=5,
            confidence=0.7,
        )
        db_session.add(memory)
        db_session.flush()

        embedding = MemoryEmbedding(
            memory_item_id=memory.id,
            embedding=None,
            embedding_model="text-embedding-3-small",
        )
        db_session.add(embedding)
        db_session.flush()

        result = db_session.execute(
            select(MemoryEmbedding).where(
                MemoryEmbedding.memory_item_id == memory.id
            )
        ).scalar_one()
        assert result.embedding is None

    def test_unique_memory_item_id(self, db_session):
        """
        验证 MemoryEmbedding 的 memory_item_id 唯一约束正确（一对一关系）。
        """
        user = _create_user(db_session)
        memory = MemoryItem(
            user_id=user.id,
            scope=MemoryScope.project,
            memory_type=MemoryType.episodic,
            content="项目启动会议",
            importance=6,
            confidence=0.8,
        )
        db_session.add(memory)
        db_session.flush()

        embedding1 = MemoryEmbedding(
            memory_item_id=memory.id,
            embedding=[0.0] * 1536,
            embedding_model="text-embedding-3-small",
        )
        db_session.add(embedding1)
        db_session.flush()

        # 第二个嵌入使用相同 memory_item_id 应违反唯一约束
        embedding2 = MemoryEmbedding(
            memory_item_id=memory.id,
            embedding=[0.5] * 1536,
            embedding_model="text-embedding-3-small",
        )
        db_session.add(embedding2)

        with pytest.raises(IntegrityError):
            db_session.flush()
        db_session.rollback()
