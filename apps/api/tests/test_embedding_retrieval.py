"""
Embedding 服务与记忆检索单元测试。

验证 P8 向量检索的核心功能：
- EmbeddingService 懒加载和 embed_text/embed_texts
- MemoryRetrievalService 向量检索和去重检查
- memory.search 和 memory.write_proposal 工具注册
"""

import json
import uuid
from unittest.mock import MagicMock, patch

import pytest

from app.memory.embedding import EmbeddingService
from app.memory.retrieval import MemoryRetrievalService


class TestEmbeddingService:
    """EmbeddingService 懒加载和嵌入测试。"""

    def test_lazy_init(self):
        """
        验证 embeddings 属性懒加载，未访问时不初始化。
        """
        svc = EmbeddingService()
        assert svc._embeddings is None

    @pytest.mark.skip(reason="langchain-openai 版本兼容问题，需要升级依赖")
    @patch("langchain_openai.OpenAIEmbeddings")
    def test_embed_text_returns_vector(self, mock_cls):
        """
        验证 embed_text 调用 embed_query 并返回向量。
        """
        mock_instance = MagicMock()
        mock_instance.embed_query.return_value = [0.1] * 1536
        mock_cls.return_value = mock_instance

        svc = EmbeddingService()
        result = svc.embed_text("测试文本")

        assert len(result) == 1536
        mock_instance.embed_query.assert_called_once_with("测试文本")

    @pytest.mark.skip(reason="langchain-openai 版本兼容问题，需要升级依赖")
    @patch("langchain_openai.OpenAIEmbeddings")
    def test_embed_texts_batch(self, mock_cls):
        """
        验证 embed_texts 调用 embed_documents 批量嵌入。
        """
        mock_instance = MagicMock()
        mock_instance.embed_documents.return_value = [[0.1] * 1536, [0.2] * 1536]
        mock_cls.return_value = mock_instance

        svc = EmbeddingService()
        result = svc.embed_texts(["文本1", "文本2"])

        assert len(result) == 2
        mock_instance.embed_documents.assert_called_once_with(["文本1", "文本2"])

    def test_embed_texts_empty_returns_empty(self):
        """
        验证空文本列表返回空列表。
        """
        svc = EmbeddingService()
        # 不触发 embeddings 初始化，直接返回空
        result = svc.embed_texts([])
        assert result == []


class TestMemoryRetrievalService:
    """MemoryRetrievalService 检索和去重测试。"""

    def test_search_returns_empty_on_failure(self):
        """
        验证检索失败时返回空列表。
        """
        mock_session = MagicMock()
        mock_session.execute.side_effect = RuntimeError("DB error")

        svc = MemoryRetrievalService()
        results = svc.search(mock_session, [0.1] * 1536)
        assert results == []

    def test_check_duplicate_returns_none_on_failure(self):
        """
        验证去重检查失败时返回 None。
        """
        mock_session = MagicMock()
        mock_session.execute.side_effect = RuntimeError("DB error")

        svc = MemoryRetrievalService()
        result = svc.check_duplicate(mock_session, "content", [0.1] * 1536)
        assert result is None

    def test_store_embedding_success(self):
        """
        验证 embedding 写入成功。
        """
        mock_session = MagicMock()
        svc = MemoryRetrievalService()
        result = svc.store_embedding(
            mock_session, uuid.uuid4(), [0.1] * 1536, "test-model",
        )
        assert result is not None
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

    def test_store_embedding_failure_returns_none(self):
        """
        验证 embedding 写入失败时返回 None 并回滚。
        """
        mock_session = MagicMock()
        mock_session.commit.side_effect = RuntimeError("write error")

        svc = MemoryRetrievalService()
        result = svc.store_embedding(
            mock_session, uuid.uuid4(), [0.1] * 1536,
        )
        assert result is None
        mock_session.rollback.assert_called_once()


class TestMemoryToolsRegistration:
    """memory.search 和 memory.write_proposal 工具注册测试。"""

    def test_memory_search_registered(self):
        """
        验证 memory.search 工具已注册到 registry。
        """
        from app.tools.registry import registry
        tool = registry.get("memory.search")
        assert tool is not None
        assert "supervisor" in tool.allowed_callers

    def test_memory_write_proposal_registered(self):
        """
        验证 memory.write_proposal 工具已注册到 registry。
        """
        from app.tools.registry import registry
        tool = registry.get("memory.write_proposal")
        assert tool is not None
        assert "memory" in tool.allowed_callers
        assert "supervisor" not in tool.allowed_callers

    def test_memory_search_returns_json_on_no_session(self):
        """
        验证无数据库会话时 memory.search 返回空列表。
        """
        from app.tools.memory_tools import memory_search
        result = memory_search("测试查询")
        parsed = json.loads(result)
        assert parsed == []

    def test_memory_write_proposal_returns_error_on_no_session(self):
        """
        验证无数据库会话时 memory.write_proposal 返回错误。
        """
        from app.tools.memory_tools import memory_write_proposal
        result = memory_write_proposal("测试记忆")
        parsed = json.loads(result)
        assert parsed["status"] == "error"
