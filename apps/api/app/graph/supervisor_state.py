"""
Supervisor 图状态定义。

定义 P4 多 Agent 编排图所需的状态结构，
包含任务计划、执行索引、返工计数和全局序列号等控制字段。
P7+P8+P10 扩展：上下文预算、记忆上下文、技能匹配等字段。
"""

from typing import Any

from langgraph.graph import MessagesState


class SupervisorState(MessagesState):
    """
    Supervisor 图的完整状态结构。

    在 MessagesState 基础上扩展任务编排控制字段，
    支持任务拆解、顺序执行、返工判断和事件序列号管理。

    属性：
        run_id: 当前 AgentRun 的 UUID 字符串。
        tasks: 结构化任务计划列表，每个元素为 TaskItem 的字典表示。
        current_task_index: 当前正在执行的任务索引（0-based）。
        retry_count: 返工次数计数器，P4 最多允许 1 次返工。
        iteration_count: 当前任务的 ReAct 循环迭代计数。
        sequence_counter: 全局事件序列号计数器，跨子 Agent 共享。
        context_budget_used: 当前已用 token 估算值（P7）。
        scratchpad_summary: summarizer 产生的摘要文本（P7）。
        matched_skills: 命中的 skill 名称列表（P10）。
        memory_context: 从 pgvector 检索到的相关记忆文本（P8）。
    """

    run_id: str
    tasks: list[dict[str, Any]]
    current_task_index: int
    retry_count: int
    iteration_count: int
    sequence_counter: int
    context_budget_used: int = 0
    scratchpad_summary: str = ""
    matched_skills: list[str] = []
    memory_context: str = ""
