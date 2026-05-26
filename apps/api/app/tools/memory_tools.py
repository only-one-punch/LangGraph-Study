"""
工具模块：记忆搜索与提案工具。

提供真实记忆检索（memory.search，替换原 stub）和
记忆提案写入（memory.write_proposal）两个工具。
P8 阶段接入 pgvector 向量检索引擎。
"""

import json
import logging

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.tools.base import ToolDefinition
from app.tools.registry import registry

logger = logging.getLogger(__name__)


class MemorySearchInput(BaseModel):
    """
    记忆搜索工具输入参数。

    属性：
        query: 搜索查询文本。
        top_k: 返回结果数量上限，默认 3 条。
    """

    query: str = Field(..., description="搜索查询文本")
    top_k: int = Field(default=3, description="返回结果数量上限", ge=1, le=10)


class MemoryWriteProposalInput(BaseModel):
    """
    记忆提案写入工具输入参数。

    属性：
        content: 记忆内容文本。
        memory_type: 记忆类型（episodic/semantic/procedural/user_preference）。
        importance: 重要性评分（1-10）。
        scope: 记忆作用域（user/project/agent/procedural）。
    """

    content: str = Field(..., description="记忆内容文本")
    memory_type: str = Field(
        default="semantic",
        description="记忆类型：episodic/semantic/procedural/user_preference",
    )
    importance: int = Field(default=5, description="重要性评分 1-10", ge=1, le=10)
    scope: str = Field(default="user", description="作用域：user/project/agent/procedural")


def memory_search(query: str, top_k: int = 3) -> str:
    """
    功能：
        真实记忆搜索，基于 pgvector 向量检索。

    从 runnable config 获取 session 和 embedding 服务，
    对查询文本生成 embedding 后在 memory_embeddings 中检索。

    参数：
        query: 搜索查询文本。
        top_k: 返回结果数量上限。

    返回：
        str: JSON 格式的搜索结果列表。

    示例：
        >>> memory_search("中文 Docstring 偏好")
        '[{"content": "用户偏好中文 Docstring", "score": 0.12}]'
    """
    try:
        # 从 contextvars 获取 session（在 execute_task 中设置）
        from app.memory.embedding import embedding_service
        from app.memory.retrieval import memory_retrieval_service
        from app.tools.sandbox_tools import get_session

        session = get_session()
        if not session:
            return json.dumps([], ensure_ascii=False)

        # 生成查询 embedding
        query_embedding = embedding_service.embed_text(query)

        # 检索相关记忆
        results = memory_retrieval_service.search(
            session, query_embedding, top_k=top_k,
        )

        # 格式化结果
        output = [
            {
                "content": r.memory_item.content[:200],
                "memory_type": r.memory_item.memory_type.value,
                "importance": r.memory_item.importance,
                "similarity": round(r.similarity, 4),
            }
            for r in results
        ]
        return json.dumps(output, ensure_ascii=False)

    except Exception as exc:
        logger.warning("记忆搜索失败，返回空结果: %s", exc)
        return json.dumps([], ensure_ascii=False)


def memory_write_proposal(
    content: str,
    memory_type: str = "semantic",
    importance: int = 5,
    scope: str = "user",
) -> str:
    """
    功能：
        写入记忆提案（pending_approval 状态）。

    Memory Agent 调用此工具将提炼的记忆写入 memory_items 表，
    等待用户审批后才变为 active 状态。

    参数：
        content: 记忆内容文本。
        memory_type: 记忆类型。
        importance: 重要性评分。
        scope: 记忆作用域。

    返回：
        str: 操作结果 JSON。
    """
    try:
        from app.models.memory_item import MemoryItem, MemoryType, MemoryScope, MemoryStatus
        from app.tools.sandbox_tools import get_session, get_run_id

        session = get_session()
        if not session:
            return json.dumps({"status": "error", "message": "无数据库会话"}, ensure_ascii=False)

        # 校验枚举值
        try:
            mt = MemoryType(memory_type)
            ms = MemoryScope(scope)
        except ValueError as e:
            return json.dumps({"status": "error", "message": f"无效的枚举值: {e}"}, ensure_ascii=False)

        proposal = MemoryItem(
            content=content,
            memory_type=mt,
            importance=importance,
            scope=ms,
            status=MemoryStatus.pending_approval,
        )

        # 关联 run_id（如果可用）
        run_id_str = get_run_id()
        if run_id_str:
            import uuid
            proposal.run_id = uuid.UUID(run_id_str)

        session.add(proposal)
        session.commit()

        return json.dumps({
            "status": "ok",
            "message": "记忆提案已提交，等待审批",
            "proposal_id": str(proposal.id),
        }, ensure_ascii=False)

    except Exception as exc:
        logger.warning("记忆提案写入失败: %s", exc)
        return json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False)


# 注册真实记忆搜索工具（替换原 stub）
registry.register(
    ToolDefinition(
        name="memory.search",
        description="在长期记忆库中搜索与查询相关的记忆。返回内容、类型和相似度。",
        input_schema=MemorySearchInput,
        tool_fn=memory_search,
        allowed_callers={"supervisor", "research", "react_agent"},
        timeout_ms=10000,
    )
)

# 注册记忆提案写入工具（仅 Memory Agent 可调用）
registry.register(
    ToolDefinition(
        name="memory.write_proposal",
        description="写入记忆提案。提炼的事实或偏好以 pending_approval 状态存储，等待用户审批。",
        input_schema=MemoryWriteProposalInput,
        tool_fn=memory_write_proposal,
        allowed_callers={"memory"},
        timeout_ms=5000,
    )
)
