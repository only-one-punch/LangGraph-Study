"""
ReAct 图状态定义。

定义 LangGraph StateGraph 所需的状态结构，
继承 MessagesState 以支持消息列表自动追加（add_messages reducer），
扩展 run_id、iteration_count、sequence_counter 等控制字段。
"""

from typing import Annotated

from langgraph.graph import MessagesState, add_messages


class ReActState(MessagesState):
    """
    ReAct 图的完整状态结构。

    在 MessagesState 基础上扩展运行控制字段，
    支持迭代计数限制和事件序列号生成。

    属性：
        messages: 对话消息列表，使用 add_messages reducer 自动追加。
        run_id: 当前 AgentRun 的 UUID 字符串，用于 DB 写入和事件发布。
        iteration_count: ReAct 循环迭代计数器，默认 0，每次 agent 节点调用后 +1。
        sequence_counter: agent_events 序列号计数器，默认 0，
            每次 tool.call / tool.result 事件写入后 +1，
            避免每次查询数据库获取当前最大 sequence。
    """

    run_id: str
    iteration_count: int
    sequence_counter: int
