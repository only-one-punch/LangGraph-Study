"""
工具模块：追踪事件写入工具。

提供事件追踪写入接口。当前实现为 no-op（仅返回确认字符串），
真实的事件写入由 graph tool node 统一处理（写入 agent_events 表
并通过 event_bus 发布）。

此工具的设计意图：
    LLM 在推理过程中可能主动触发追踪事件（如标记关键决策点），
    工具函数本身不做持久化，由图节点的统一 side-effect 层处理，
    避免工具函数直接耦合 DB 写入逻辑。
"""

from typing import Any

from pydantic import BaseModel, Field

from app.tools.base import ToolDefinition
from app.tools.registry import registry


class TraceWriteEventInput(BaseModel):
    """
    追踪事件写入工具输入参数。

    属性：
        event_type: 事件类型标识，如 "decision"、"checkpoint"、"error"。
        data: 事件的附加数据，以字典形式传递。
    """

    event_type: str = Field(..., description="事件类型标识")
    data: dict[str, Any] = Field(
        default_factory=dict, description="事件的附加数据"
    )


def trace_write_event(event_type: str, data: dict[str, Any]) -> str:
    """
    功能：
        写入追踪事件（当前为 no-op 实现）。

        真实的持久化和事件发布由 graph tool node 统一处理，
        本函数仅返回确认字符串，供 LLM 知道事件已被接收。

    参数：
        event_type (str): 事件类型标识。
        data (dict[str, Any]): 事件的附加数据。

    返回：
        str: 确认消息 "event written"。

    示例：
        >>> trace_write_event("decision", {"step": 3, "action": "compute"})
        'event written'
    """
    # no-op：真实写入由 graph tool node 统一处理
    # 此处仅返回确认，避免工具函数直接耦合 DB 和 event_bus
    return "event written"


# 注册到 Registry：仅允许 system 和 react_agent 调用
registry.register(
    ToolDefinition(
        name="trace.write_event",
        description="写入追踪事件。输入事件类型和附加数据。当前为 no-op，真实写入由系统统一处理。",
        input_schema=TraceWriteEventInput,
        tool_fn=trace_write_event,
        allowed_callers={"system", "react_agent"},
        timeout_ms=5000,
    )
)
