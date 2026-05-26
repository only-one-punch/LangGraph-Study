"""
Supervisor 图构建模块。

提供 build_supervisor_graph 工厂函数，组装多 Agent 编排图：
START → plan_tasks → execute_task → should_continue_tasks → execute_task/should_retry
→ should_retry → execute_task(返工)/summarize → END
"""

import logging

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph as CompiledGraph

from app.graph.supervisor_nodes import (
    execute_task,
    plan_tasks,
    should_continue_tasks,
    should_retry,
    summarize,
)
from app.graph.supervisor_state import SupervisorState

logger = logging.getLogger(__name__)


def build_supervisor_graph() -> CompiledGraph:
    """
    构建 Supervisor 多 Agent 编排图。

    组装 LangGraph StateGraph，定义 4 个节点：
    - plan_tasks: Supervisor LLM 生成结构化 TaskPlan
    - execute_task: 子 Agent ReAct 循环执行
    - should_retry: 返工判断（条件路由）
    - summarize: 拼接最终报告

    拓扑：
        START → plan_tasks → execute_task
        execute_task → should_continue_tasks → execute_task（下一个任务）
                                           → should_retry → execute_task（返工）
                                                          → summarize → END

    返回：
        CompiledGraph: 编译后的 Supervisor 图实例。

    示例：
        >>> graph = build_supervisor_graph()
        >>> result = graph.invoke(
        ...     {"messages": [...], "run_id": "...", "tasks": [], ...},
        ...     config={"configurable": {"llm": llm, "session": session, ...}},
        ... )
    """
    graph = StateGraph(SupervisorState)

    # 注册节点
    graph.add_node("plan_tasks", plan_tasks)
    graph.add_node("execute_task", execute_task)
    graph.add_node("summarize", summarize)

    # 入口边
    graph.add_edge(START, "plan_tasks")

    # plan_tasks 完成后开始执行第一个任务
    graph.add_edge("plan_tasks", "execute_task")

    # execute_task 后根据任务是否还有剩余路由
    graph.add_conditional_edges(
        "execute_task",
        should_continue_tasks,
        {
            "execute_task": "execute_task",
            "should_retry": "should_retry_node",
        },
    )

    # should_retry 作为条件路由的中间节点
    # 实际路由在 execute_task 内部处理（返工时回退 task_index）
    # should_continue_tasks 返回 "should_retry" 时意味着所有任务已执行完
    # 添加一个虚拟节点来桥接到 should_retry 逻辑
    graph.add_node("should_retry_node", lambda state: state)
    graph.add_conditional_edges(
        "should_retry_node",
        should_retry,
        {
            "execute_task": "execute_task",
            "summarize": "summarize",
        },
    )

    # summarize 后结束
    graph.add_edge("summarize", END)

    return graph.compile()


# 模块级编译：图结构在 import 时确定
supervisor_graph = build_supervisor_graph()
