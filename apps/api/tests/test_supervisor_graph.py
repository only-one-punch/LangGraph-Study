"""
Supervisor 图单元测试。

覆盖 plan_tasks、execute_task、should_continue_tasks、should_retry、
summarize 五个节点的 happy path、error path 和 edge case。
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agents.definitions import TaskItem, TaskPlan, get_default_task_plan
from app.graph.supervisor_nodes import (
    execute_task,
    plan_tasks,
    should_continue_tasks,
    should_retry,
    summarize,
    _write_tasks_to_db,
)
from app.graph.supervisor_state import SupervisorState


# ---- Fixtures ----


def _make_config(
    llm=None,
    session=None,
    run_id: str | None = None,
    event_bus=None,
) -> dict:
    """
    构建测试用的 RunnableConfig。

    参数：
        llm: LLM mock 实例。
        session: SQLAlchemy session mock。
        run_id: Run UUID 字符串。
        event_bus: event_bus mock。

    返回：
        dict: RunnableConfig 字典。
    """
    return {
        "configurable": {
            "llm": llm or MagicMock(),
            "session": session or MagicMock(),
            "run_id": run_id or str(uuid.uuid4()),
            "event_bus": event_bus or MagicMock(),
        }
    }


def _make_state(**overrides) -> SupervisorState:
    """
    构建测试用的 SupervisorState。

    参数：
        **overrides: 要覆盖的默认字段值。

    返回：
        SupervisorState: 初始化后的状态。
    """
    defaults = {
        "messages": [HumanMessage(content="帮我写一个 Python 二分查找")],
        "run_id": str(uuid.uuid4()),
        "tasks": [],
        "current_task_index": 0,
        "retry_count": 0,
        "iteration_count": 0,
        "sequence_counter": 0,
    }
    defaults.update(overrides)
    return defaults


# ---- plan_tasks 测试 ----


class TestPlanTasks:
    """Supervisor 任务规划节点测试。"""

    def test_plan_tasks_generates_valid_plan(self) -> None:
        """
        LLM 生成有效的 TaskPlan，返回任务字典列表。

        验证 plan_tasks 正确调用 with_structured_output 并返回序列化的 tasks。
        """
        mock_plan = TaskPlan(tasks=[
            TaskItem(agent_name="research", description="调研二分查找", order_index=1),
            TaskItem(agent_name="planner", description="制定方案", order_index=2),
            TaskItem(agent_name="builder", description="编写代码", order_index=3),
            TaskItem(agent_name="reviewer", description="审查代码", order_index=4),
        ])

        mock_llm = MagicMock()
        mock_structured = MagicMock()
        mock_structured.invoke.return_value = mock_plan
        mock_llm.with_structured_output.return_value = mock_structured

        config = _make_config(llm=mock_llm, session=None)
        state = _make_state()

        result = plan_tasks(state, config)

        assert len(result["tasks"]) == 4
        assert result["tasks"][0]["agent_name"] == "research"
        assert result["tasks"][3]["agent_name"] == "reviewer"
        assert result["current_task_index"] == 0
        assert result["retry_count"] == 0

    def test_plan_tasks_filters_invalid_agent_name(self) -> None:
        """
        过滤 AGENT_REGISTRY 中不存在的 agent_name（LLM 幻觉防护）。
        """
        mock_plan = TaskPlan(tasks=[
            TaskItem(agent_name="research", description="调研", order_index=1),
            TaskItem(agent_name="hacker", description="破坏系统", order_index=2),
            TaskItem(agent_name="builder", description="构建", order_index=3),
        ])

        mock_llm = MagicMock()
        mock_structured = MagicMock()
        mock_structured.invoke.return_value = mock_plan
        mock_llm.with_structured_output.return_value = mock_structured

        config = _make_config(llm=mock_llm, session=None)
        state = _make_state()

        result = plan_tasks(state, config)

        # hacker 被过滤，只保留 research 和 builder
        assert len(result["tasks"]) == 2
        assert all(t["agent_name"] != "hacker" for t in result["tasks"])

    def test_plan_tasks_filters_memory_agent(self) -> None:
        """
        过滤 memory agent（P4 stub 不调度）。
        """
        mock_plan = TaskPlan(tasks=[
            TaskItem(agent_name="research", description="调研", order_index=1),
            TaskItem(agent_name="memory", description="记忆检索", order_index=2),
        ])

        mock_llm = MagicMock()
        mock_structured = MagicMock()
        mock_structured.invoke.return_value = mock_plan
        mock_llm.with_structured_output.return_value = mock_structured

        config = _make_config(llm=mock_llm, session=None)
        state = _make_state()

        result = plan_tasks(state, config)

        assert len(result["tasks"]) == 1
        assert result["tasks"][0]["agent_name"] == "research"

    def test_plan_tasks_fallback_on_parse_failure(self) -> None:
        """
        with_structured_output 失败时使用默认 4 步计划。
        """
        mock_llm = MagicMock()
        mock_structured = MagicMock()
        mock_structured.invoke.side_effect = Exception("解析失败")
        mock_llm.with_structured_output.return_value = mock_structured

        config = _make_config(llm=mock_llm, session=None)
        state = _make_state()

        result = plan_tasks(state, config)

        assert len(result["tasks"]) == 4
        assert result["tasks"][0]["agent_name"] == "research"
        assert result["tasks"][3]["agent_name"] == "reviewer"

    def test_plan_tasks_fallback_on_empty_plan(self) -> None:
        """
        LLM 返回空计划时使用默认 4 步 fallback。
        """
        mock_plan = TaskPlan(tasks=[])

        mock_llm = MagicMock()
        mock_structured = MagicMock()
        mock_structured.invoke.return_value = mock_plan
        mock_llm.with_structured_output.return_value = mock_structured

        config = _make_config(llm=mock_llm, session=None)
        state = _make_state()

        result = plan_tasks(state, config)

        assert len(result["tasks"]) == 4

    def test_plan_tasks_fallback_on_all_filtered(self) -> None:
        """
        所有任务都被过滤后使用默认 4 步 fallback。
        """
        mock_plan = TaskPlan(tasks=[
            TaskItem(agent_name="hacker", description="破坏", order_index=1),
        ])

        mock_llm = MagicMock()
        mock_structured = MagicMock()
        mock_structured.invoke.return_value = mock_plan
        mock_llm.with_structured_output.return_value = mock_structured

        config = _make_config(llm=mock_llm, session=None)
        state = _make_state()

        result = plan_tasks(state, config)

        assert len(result["tasks"]) == 4

    def test_plan_tasks_writes_to_db(self) -> None:
        """
        plan_tasks 将任务写入 agent_tasks 表。
        """
        mock_plan = TaskPlan(tasks=[
            TaskItem(agent_name="research", description="调研", order_index=1),
        ])

        mock_llm = MagicMock()
        mock_structured = MagicMock()
        mock_structured.invoke.return_value = mock_plan
        mock_llm.with_structured_output.return_value = mock_structured

        mock_session = MagicMock()
        config = _make_config(llm=mock_llm, session=mock_session)
        state = _make_state()

        plan_tasks(state, config)

        # 验证 session.add 被调用（写入 agent_task 记录）
        assert mock_session.add.called
        mock_session.commit.assert_called()


# ---- should_continue_tasks 测试 ----


class TestShouldContinueTasks:
    """任务继续判断测试。"""

    def test_continue_when_more_tasks(self) -> None:
        """
        current_task_index < len(tasks) 时继续执行。
        """
        state = _make_state(
            tasks=[
                {"agent_name": "research", "description": "调研", "order_index": 1, "status": "completed"},
                {"agent_name": "builder", "description": "构建", "order_index": 2},
            ],
            current_task_index=1,
        )
        assert should_continue_tasks(state) == "execute_task"

    def test_stop_when_no_more_tasks(self) -> None:
        """
        current_task_index >= len(tasks) 时转到 should_retry。
        """
        state = _make_state(
            tasks=[
                {"agent_name": "research", "description": "调研", "order_index": 1, "status": "completed"},
            ],
            current_task_index=1,
        )
        assert should_continue_tasks(state) == "should_retry"


# ---- should_retry 测试 ----


class TestShouldRetry:
    """返工判断测试。"""

    def test_always_goes_to_summarize(self) -> None:
        """
        should_retry 始终返回 "summarize"（返工逻辑在 execute_task 内部处理）。
        """
        state = _make_state(retry_count=0)
        assert should_retry(state) == "summarize"


# ---- execute_task 测试 ----


class TestExecuteTask:
    """子 Agent 执行节点测试。"""

    def test_execute_task_runs_sub_agent(self) -> None:
        """
        execute_task 正确执行子 Agent ReAct 循环并更新状态。
        """
        # Mock LLM: 第一次调用返回带 tool_call 的 AIMessage，第二次返回纯文本
        tool_call_msg = AIMessage(
            content="",
            tool_calls=[{"name": "docs.read", "args": {"file_path": "intro.md"}, "id": "tc_1"}],
        )
        final_msg = AIMessage(content="调研完成：已收集到相关资料")

        mock_llm = MagicMock()
        call_count = [0]

        def mock_invoke(messages):
            call_count[0] += 1
            if call_count[0] == 1:
                return tool_call_msg
            return final_msg

        mock_bound = MagicMock()
        mock_bound.invoke.side_effect = mock_invoke
        mock_llm.bind_tools.return_value = mock_bound

        tasks = [
            {"agent_name": "research", "description": "调研二分查找", "order_index": 1},
        ]
        config = _make_config(llm=mock_llm, session=None)
        state = _make_state(tasks=tasks, current_task_index=0)

        result = execute_task(state, config)

        # 任务索引递增
        assert result["current_task_index"] == 1
        # 任务状态更新
        assert result["tasks"][0]["status"] == "completed"
        assert "调研" in result["tasks"][0]["output_summary"]

    def test_execute_task_handles_failure(self) -> None:
        """
        子 Agent 执行异常时 status=failed。
        """
        mock_llm = MagicMock()
        mock_llm.bind_tools.side_effect = RuntimeError("LLM 崩溃")

        tasks = [
            {"agent_name": "research", "description": "调研", "order_index": 1},
        ]
        config = _make_config(llm=mock_llm, session=None)
        state = _make_state(tasks=tasks, current_task_index=0)

        result = execute_task(state, config)

        assert result["tasks"][0]["status"] == "failed"
        assert "执行失败" in result["tasks"][0]["output_summary"]

    def test_execute_task_out_of_range(self) -> None:
        """
        task_index 超出范围时安全返回，不崩溃。
        """
        config = _make_config(session=None)
        state = _make_state(tasks=[], current_task_index=0)

        result = execute_task(state, config)

        assert result["current_task_index"] == 0

    def test_execute_task_reviewer_failure_triggers_retry(self) -> None:
        """
        Reviewer 失败时 retry_count 递增，current_task_index 回退到 Builder。
        """
        mock_llm = MagicMock()
        mock_llm.bind_tools.side_effect = RuntimeError("审查失败")

        tasks = [
            {"agent_name": "research", "description": "调研", "order_index": 1, "status": "completed"},
            {"agent_name": "planner", "description": "规划", "order_index": 2, "status": "completed"},
            {"agent_name": "builder", "description": "构建", "order_index": 3, "status": "completed"},
            {"agent_name": "reviewer", "description": "审查", "order_index": 4},
        ]
        config = _make_config(llm=mock_llm, session=None)
        state = _make_state(tasks=tasks, current_task_index=3, retry_count=0)

        result = execute_task(state, config)

        # retry_count 递增
        assert result["retry_count"] == 1
        # task_index 回退到 builder（index=2）
        assert result["current_task_index"] == 2

    def test_execute_task_no_retry_when_exhausted(self) -> None:
        """
        retry_count >= 1 时不再返工，正常递增 task_index。
        """
        mock_llm = MagicMock()
        mock_llm.bind_tools.side_effect = RuntimeError("再次失败")

        tasks = [
            {"agent_name": "builder", "description": "构建", "order_index": 3, "status": "completed"},
            {"agent_name": "reviewer", "description": "审查", "order_index": 4},
        ]
        config = _make_config(llm=mock_llm, session=None)
        state = _make_state(tasks=tasks, current_task_index=1, retry_count=1)

        result = execute_task(state, config)

        # retry_count 不变
        assert result["retry_count"] == 1
        # 正常递增，不回退
        assert result["current_task_index"] == 2


# ---- summarize 测试 ----


class TestSummarize:
    """最终总结节点测试。"""

    def test_summarize_concatenates_outputs(self) -> None:
        """
        summarize 拼接所有子 Agent 的 output_summary。
        """
        tasks = [
            {"agent_name": "research", "description": "调研", "order_index": 1,
             "status": "completed", "output_summary": "调研结果：xxx"},
            {"agent_name": "builder", "description": "构建", "order_index": 2,
             "status": "completed", "output_summary": "构建完成：yyy"},
        ]
        config = _make_config(session=None)
        state = _make_state(tasks=tasks)

        result = summarize(state, config)

        messages = result["messages"]
        assert len(messages) == 1
        assert "research: 调研结果：xxx" in messages[0].content
        assert "builder: 构建完成：yyy" in messages[0].content

    def test_summarize_updates_run_state_summary(self) -> None:
        """
        summarize 更新 run.state_summary。
        """
        tasks = [
            {"agent_name": "research", "description": "调研", "order_index": 1,
             "status": "completed", "output_summary": "调研完成"},
        ]
        mock_session = MagicMock()
        mock_run = MagicMock()
        mock_session.query.return_value.filter.return_value.first.return_value = mock_run
        config = _make_config(session=mock_session)
        state = _make_state(tasks=tasks)

        result = summarize(state, config)

        assert mock_run.state_summary is not None
        assert "research" in mock_run.state_summary["summary"]


# ---- 集成测试：Supervisor 图构建 ----


class TestSupervisorGraphBuild:
    """Supervisor 图构建验证。"""

    def test_supervisor_graph_compiles(self) -> None:
        """
        Supervisor 图能成功编译。
        """
        from app.graph.supervisor_graph import build_supervisor_graph

        graph = build_supervisor_graph()
        assert graph is not None

    def test_supervisor_graph_module_singleton(self) -> None:
        """
        模块级 supervisor_graph 单例可用。
        """
        from app.graph.supervisor_graph import supervisor_graph

        assert supervisor_graph is not None

    def test_supervisor_state_has_required_fields(self) -> None:
        """
        SupervisorState 包含所有必需字段。
        """
        from app.graph.supervisor_state import SupervisorState

        state = SupervisorState(
            messages=[],
            run_id="test-uuid",
            tasks=[],
            current_task_index=0,
            retry_count=0,
            iteration_count=0,
            sequence_counter=0,
        )
        assert "run_id" in state
        assert "tasks" in state
        assert "current_task_index" in state
        assert "retry_count" in state
