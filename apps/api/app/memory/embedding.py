"""
Embedding 生成服务。

封装 OpenAI Embeddings API，提供单条和批量文本嵌入功能，
支持通过 openai_base_url 配置兼容 DashScope 等服务。
"""

import logging
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """
    功能：
        文本嵌入服务，封装 OpenAI Embeddings API。

    提供单条和批量文本的向量生成能力，
    用于 P8 记忆系统的 embedding 写入和检索。
    """

    def __init__(self) -> None:
        self._embeddings: Any = None

    @property
    def embeddings(self) -> Any:
        """
        功能：
            懒加载 OpenAIEmbeddings 实例。

        首次访问时初始化，支持通过 settings 配置模型和 base_url。

        返回：
            OpenAIEmbeddings 实例。
        """
        if self._embeddings is None:
            try:
                from langchain_openai import OpenAIEmbeddings

                kwargs: dict[str, Any] = {
                    "model": settings.embedding_model,
                    "dimensions": settings.embedding_dimensions,
                }
                if settings.openai_base_url:
                    kwargs["base_url"] = settings.openai_base_url
                if settings.openai_api_key:
                    kwargs["api_key"] = settings.openai_api_key

                self._embeddings = OpenAIEmbeddings(**kwargs)
            except Exception:
                logger.error("OpenAIEmbeddings 初始化失败", exc_info=True)
                raise
        return self._embeddings

    def embed_text(self, text: str) -> list[float]:
        """
        功能：
            生成单条文本的 embedding 向量。

        参数：
            text: 待嵌入的文本内容。

        返回：
            list[float]: embedding 向量（维度由 settings.embedding_dimensions 决定）。

        异常：
            Exception: embedding API 调用失败时抛出。
        """
        return self.embeddings.embed_query(text)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """
        功能：
            批量生成多条文本的 embedding 向量。

        参数：
            texts: 待嵌入的文本列表。

        返回：
            list[list[float]]: embedding 向量列表。
        """
        if not texts:
            return []
        return self.embeddings.embed_documents(texts)


# 模块级单例
embedding_service = EmbeddingService()
