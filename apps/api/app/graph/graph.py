"""
ReAct 图构建模块。

提供 build_react_graph 工厂函数和模块级编译的 react_graph 单例，
供 Worker 任务直接使用。图结构遵循标准 ReAct 模式：

START → agent(call_model) → should_continue → tools(call_tools) → agent → ...
                                   ↓
                                  END
"""

import logging

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph as CompiledGraph

from app.graph.nodes import call_model, call_tools, should_continue
from app.graph.state import ReActState

logger = logging.getLogger(__name__)


def build_react_graph() -> CompiledGraph:
    """
    构建 ReAct 工具调用图。

    组装 LangGraph StateGraph，定义 agent 和 tools 两个节点，
    以及 agent → should_continue → tools/END 的条件路由。
    编译后的图可通过 invoke() 或 stream() 执行。

    返回：
        CompiledGraph: 编译后的 LangGraph 图实例。

    示例：
        >>> graph = build_react_graph()
        >>> result = graph.invoke(
        ...     {"messages": [...], "run_id": "...", "iteration_count": 0, "sequence_counter": 0},
        ...     config={"configurable": {"llm": llm, "session": session, ...}},
        ... )
    """
    graph = StateGraph(ReActState)

    # 注册两个核心节点
    graph.add_node("agent", call_model)
    graph.add_node("tools", call_tools)

    # 入口边：从 START 到 agent 节点
    graph.add_edge(START, "agent")

    # 条件边：agent 节点根据 LLM 输出决定路由
    # - 有 tool_calls → 转到 tools 节点执行工具
    # - 无 tool_calls → 到达 END 结束循环
    graph.add_conditional_edges(
        "agent",
        should_continue,
        {"tools": "tools", END: END},
    )

    # 回环边：工具执行完成后回到 agent 节点继续推理
    graph.add_edge("tools", "agent")

    return graph.compile()


# 模块级编译：图结构在 import 时确定，后续调用复用同一实例
# Worker 每次执行通过 config 传入不同的 LLM/session/run_id
react_graph = build_react_graph()
