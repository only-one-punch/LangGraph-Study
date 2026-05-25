"""
工具模块：记忆搜索工具（Stub 实现）。

提供记忆检索的模拟接口，返回固定的 mock 数据。
P3 阶段不接入真实的向量存储和检索引擎，
仅用固定 mock 数据验证 Agent 的工具调用和推理链路。

P5/P7 阶段将替换为真实的长期记忆检索实现。
"""

from pydantic import BaseModel, Field

from app.tools.base import ToolDefinition
from app.tools.registry import registry


class MemorySearchInput(BaseModel):
    """
    记忆搜索工具输入参数。

    属性：
        query: 搜索查询文本。
        top_k: 返回结果数量上限，默认 3 条。
    """

    query: str = Field(..., description="搜索查询文本")
    top_k: int = Field(default=3, description="返回结果数量上限", ge=1, le=10)


def memory_search_stub(query: str, top_k: int = 3) -> str:
    """
    功能：
        模拟记忆搜索，返回固定的 mock 数据。

        P3 阶段为 stub 实现，不论 query 和 top_k 如何变化，
        始终返回包含一条 mock 结果的 JSON 格式字符串。
        真实的向量检索将在后续阶段实现。

    参数：
        query (str): 搜索查询文本。
        top_k (int): 返回结果数量上限（当前未使用）。默认 3。

    返回：
        str: JSON 格式的 mock 搜索结果字符串。

    示例：
        >>> memory_search_stub("测试查询")
        '[{"content": "mock result for \'测试查询\'", "score": 0.95}]'
    """
    # stub 实现：固定返回一条 mock 结果，供 Agent 推理链路验证
    # 真实实现将替换为向量检索引擎调用
    import json

    mock_results = [
        {"content": f"mock result for '{query}'", "score": 0.95}
    ]
    return json.dumps(mock_results, ensure_ascii=False)


# 注册到 Registry：允许 supervisor/research/react_agent 调用
registry.register(
    ToolDefinition(
        name="memory.search_stub",
        description="模拟记忆搜索。输入查询文本和返回数量上限，返回 mock 搜索结果。",
        input_schema=MemorySearchInput,
        tool_fn=memory_search_stub,
        allowed_callers={"supervisor", "research", "react_agent"},
        timeout_ms=5000,
    )
)
