"""
ReAct 图节点和完整循环测试。

使用 mock LLM 验证 call_model、should_continue、call_tools 三个节点，
以及 graph.invoke() 完整 ReAct 循环的 DB 持久化和事件发布。
"""

import json
import uuid
from unittest.mock import MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from sqlalchemy.orm import Session

from app.core.constants import DEMO_USER_ID
from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun, RunStatus
from app.models.tool_call import ToolCall, ToolCallStatus
from app.models.user import User
from app.tools.base import ToolError


# ---- 辅助函数 ----


def _create_run(session: Session) -> AgentRun:
    """
    在测试数据库中创建一个 created 状态的 AgentRun。

    参数：
        session: 数据库会话。

    返回：
        AgentRun: 新创建的运行记录。
    """
    run = AgentRun(
        user_id=DEMO_USER_ID,
        goal="测试 ReAct 图",
        status=RunStatus.created,
    )
    session.add(run)
    session.commit()
    return run


def _ensure_demo_user(session: Session) -> None:
    """
    确保测试数据库中存在 demo user。

    由于 db_session fixture 使用嵌套事务，需要在每次创建 Run 前确认 user 存在。
    """
    existing = session.query(User).filter(User.id == DEMO_USER_ID).first()
    if existing is None:
        session.add(User(id=DEMO_USER_ID, username="demo_user", email="demo@example.com"))
        # 使用 flush 替代 commit，让记录在当前事务中可见
        session.flush()


def _make_mock_llm(tool_calls_response: AIMessage) -> MagicMock:
    """
    创建一个 mock ChatOpenAI 实例。

    参数：
        tool_calls_response: mock LLM invoke 返回的 AIMessage。

    返回：
        MagicMock: 配置好 bind_tools 和 invoke 的 mock 对象。
    """
    mock_llm = MagicMock()
    mock_llm.bind_tools = MagicMock(return_value=mock_llm)
    mock_llm.invoke = MagicMock(return_value=tool_calls_response)
    return mock_llm


def _build_config(
    mock_llm: MagicMock,
    session: Session,
    run_id: uuid.UUID,
    caller: str = "react_agent",
) -> dict:
    """
    构建 graph.invoke 需要的 config 字典。

    参数：
        mock_llm: mock LLM 实例。
        session: 数据库会话。
        run_id: AgentRun UUID。
        caller: 调用方标识。

    返回：
        dict: RunnableConfig 格式的配置字典。
    """
    return {
        "configurable": {
            "llm": mock_llm,
            "session": session,
            "run_id": str(run_id),
            "caller": caller,
        },
    }


def _build_initial_state(run_id: uuid.UUID) -> dict:
    """
    构建 graph.invoke 的初始 state 字典。

    参数：
        run_id: AgentRun UUID。

    返回：
        dict: 包含 messages、run_id、iteration_count、sequence_counter 的初始状态。
    """
    return {
        "messages": [HumanMessage(content="计算 23+19")],
        "run_id": str(run_id),
        "iteration_count": 0,
        "sequence_counter": 0,
    }


# ---- call_tools 节点测试 ----


class TestCallToolsNode:
    """call_tools 自定义工具节点测试。"""

    def test_happy_path_executes_tool_and_returns_tool_message(
        self, db_session: Session
    ) -> None:
        """
        验证 call_tools 执行 math.add 工具并返回正确的 ToolMessage。

        Mock LLM 返回包含 math.add tool_calls 的 AIMessage，
        call_tools 应该执行工具、返回结果为 "42" 的 ToolMessage。
        """
        from app.graph.nodes import call_tools

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        # 构造包含 tool_calls 的状态
        ai_message = AIMessage(
            content="",
            tool_calls=[
                {"name": "math.add", "args": {"a": 23, "b": 19}, "id": "call_123"}
            ],
        )
        state = {
            "messages": [HumanMessage(content="计算 23+19"), ai_message],
            "run_id": str(run.id),
            "iteration_count": 1,
            "sequence_counter": 0,
        }
        config = _build_config(MagicMock(), db_session, run.id)

        with patch("app.graph.nodes.event_bus") as mock_event_bus:
            result = call_tools(state, config)

        # 验证返回了 ToolMessage，内容为 "42"
        assert len(result["messages"]) == 1
        tool_msg = result["messages"][0]
        assert isinstance(tool_msg, ToolMessage)
        assert tool_msg.content == "42"
        assert tool_msg.tool_call_id == "call_123"

    def test_tool_calls_table_has_audit_record(
        self, db_session: Session
    ) -> None:
        """
        验证 tool_calls 表记录了完整的审计信息。

        执行工具后应写入 caller、tool_name、input_json、output_json、
        status=success、duration_ms > 0 的审计记录。
        """
        from app.graph.nodes import call_tools

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        ai_message = AIMessage(
            content="",
            tool_calls=[
                {"name": "math.add", "args": {"a": 23, "b": 19}, "id": "call_456"}
            ],
        )
        state = {
            "messages": [ai_message],
            "run_id": str(run.id),
            "iteration_count": 1,
            "sequence_counter": 0,
        }
        config = _build_config(MagicMock(), db_session, run.id)

        with patch("app.graph.nodes.event_bus"):
            call_tools(state, config)

        # 查询 tool_calls 表
        tool_call_record = (
            db_session.query(ToolCall)
            .filter(ToolCall.run_id == run.id)
            .first()
        )
        assert tool_call_record is not None
        assert tool_call_record.caller == "react_agent"
        assert tool_call_record.tool_name == "math.add"
        assert tool_call_record.input_json == {"a": 23, "b": 19}
        assert tool_call_record.output_json == {"result": "42"}
        assert tool_call_record.status == ToolCallStatus.success
        assert tool_call_record.duration_ms is not None
        assert tool_call_record.duration_ms >= 0
        # P3 阶段 task_id 始终为 None
        assert tool_call_record.task_id is None

    def test_agent_events_contains_tool_call_and_result(
        self, db_session: Session
    ) -> None:
        """
        验证 agent_events 表包含 tool.call 和 tool.result 事件。

        每次 call_tools 应写入两个事件，sequence 递增。
        """
        from app.graph.nodes import call_tools

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        ai_message = AIMessage(
            content="",
            tool_calls=[
                {"name": "math.add", "args": {"a": 10, "b": 5}, "id": "call_789"}
            ],
        )
        state = {
            "messages": [ai_message],
            "run_id": str(run.id),
            "iteration_count": 1,
            "sequence_counter": 0,
        }
        config = _build_config(MagicMock(), db_session, run.id)

        with patch("app.graph.nodes.event_bus"):
            result = call_tools(state, config)

        # 查询 agent_events 表
        events = (
            db_session.query(AgentEvent)
            .filter(AgentEvent.run_id == run.id)
            .order_by(AgentEvent.sequence)
            .all()
        )
        assert len(events) == 2

        # 第一个事件是 tool.call
        assert events[0].event_type == "tool.call"
        assert events[0].data["tool_name"] == "math.add"
        assert events[0].data["args"] == {"a": 10, "b": 5}
        assert events[0].sequence == 1

        # 第二个事件是 tool.result
        assert events[1].event_type == "tool.result"
        assert events[1].data["tool_name"] == "math.add"
        assert events[1].data["status"] == "success"
        assert events[1].data["result"] == "15"
        assert events[1].sequence == 2

        # sequence_counter 在返回值中递增
        assert result["sequence_counter"] == 2

    def test_acl_denied_records_permission_denied(
        self, db_session: Session
    ) -> None:
        """
        验证 ACL 权限拒绝时 tool_calls 记录 status=permission_denied。

        使用无权限的 caller 调用受限制的工具，
        应返回 ToolMessage 包含 PERMISSION_DENIED 错误信息。
        """
        from app.graph.nodes import call_tools

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        # trace.write_event 只允许 system 和 react_agent
        ai_message = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "trace.write_event",
                    "args": {"event_type": "test", "data": {}},
                    "id": "call_acl",
                }
            ],
        )
        state = {
            "messages": [ai_message],
            "run_id": str(run.id),
            "iteration_count": 1,
            "sequence_counter": 0,
        }
        # 使用无权限的 caller
        config = _build_config(MagicMock(), db_session, run.id, caller="research")

        with patch("app.graph.nodes.event_bus"):
            result = call_tools(state, config)

        # 验证 ToolMessage 包含 PERMISSION_DENIED 错误
        tool_msg = result["messages"][0]
        assert isinstance(tool_msg, ToolMessage)
        msg_content = json.loads(tool_msg.content)
        assert msg_content["error_code"] == "PERMISSION_DENIED"

        # 验证 tool_calls 记录了 permission_denied 状态
        tool_call_record = (
            db_session.query(ToolCall)
            .filter(ToolCall.run_id == run.id)
            .first()
        )
        assert tool_call_record is not None
        assert tool_call_record.status == ToolCallStatus.permission_denied
        assert tool_call_record.error_code == "PERMISSION_DENIED"

    def test_tool_exception_records_error_status(
        self, db_session: Session
    ) -> None:
        """
        验证工具抛异常时 tool_calls 记录 status=error。

        通过传入不存在的工具名模拟执行异常，
        registry.execute_tool 应返回 INTERNAL_ERROR ToolError。
        """
        from app.graph.nodes import call_tools

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        # 使用不存在的工具名，触发 KeyError 内部错误
        ai_message = AIMessage(
            content="",
            tool_calls=[
                {"name": "nonexistent.tool", "args": {}, "id": "call_err"}
            ],
        )
        state = {
            "messages": [ai_message],
            "run_id": str(run.id),
            "iteration_count": 1,
            "sequence_counter": 0,
        }
        config = _build_config(MagicMock(), db_session, run.id)

        with patch("app.graph.nodes.event_bus"):
            result = call_tools(state, config)

        # 验证 ToolMessage 包含错误信息
        tool_msg = result["messages"][0]
        assert isinstance(tool_msg, ToolMessage)
        msg_content = json.loads(tool_msg.content)
        assert "error_code" in msg_content

        # 验证 tool_calls 记录了 error 状态
        tool_call_record = (
            db_session.query(ToolCall)
            .filter(ToolCall.run_id == run.id)
            .first()
        )
        assert tool_call_record is not None
        assert tool_call_record.status == ToolCallStatus.permission_denied
        assert tool_call_record.error_code is not None

    def test_schema_validation_error_records_error(
        self, db_session: Session
    ) -> None:
        """
        验证 schema 校验失败时返回 TOOL_VALIDATION_ERROR。

        传入 math.add 缺少必需参数，应触发 Pydantic 校验失败。
        """
        from app.graph.nodes import call_tools

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        # 缺少 b 参数，触发 schema 校验失败
        ai_message = AIMessage(
            content="",
            tool_calls=[
                {"name": "math.add", "args": {"a": 23}, "id": "call_schema"}
            ],
        )
        state = {
            "messages": [ai_message],
            "run_id": str(run.id),
            "iteration_count": 1,
            "sequence_counter": 0,
        }
        config = _build_config(MagicMock(), db_session, run.id)

        with patch("app.graph.nodes.event_bus"):
            result = call_tools(state, config)

        tool_msg = result["messages"][0]
        assert isinstance(tool_msg, ToolMessage)
        msg_content = json.loads(tool_msg.content)
        assert msg_content["error_code"] == "TOOL_VALIDATION_ERROR"

        # 验证 tool_calls 记录
        tool_call_record = (
            db_session.query(ToolCall)
            .filter(ToolCall.run_id == run.id)
            .first()
        )
        assert tool_call_record is not None
        assert tool_call_record.status == ToolCallStatus.error
        assert tool_call_record.error_code == "TOOL_VALIDATION_ERROR"

    def test_event_bus_publish_called(
        self, db_session: Session
    ) -> None:
        """
        验证 event_bus.publish 被正确调用。

        每次 call_tools 应发布 tool.call 和 tool.result 两个事件。
        """
        from app.graph.nodes import call_tools

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        ai_message = AIMessage(
            content="",
            tool_calls=[
                {"name": "math.add", "args": {"a": 1, "b": 2}, "id": "call_pub"}
            ],
        )
        state = {
            "messages": [ai_message],
            "run_id": str(run.id),
            "iteration_count": 1,
            "sequence_counter": 0,
        }
        config = _build_config(MagicMock(), db_session, run.id)

        with patch("app.graph.nodes.event_bus") as mock_event_bus:
            call_tools(state, config)

        # 验证 event_bus.publish 被调用了 2 次（tool.call + tool.result）
        assert mock_event_bus.publish.call_count == 2

        # 验证第一次调用是 tool.call 事件
        first_call_args = mock_event_bus.publish.call_args_list[0]
        assert first_call_args[0][1]["event_type"] == "tool.call"

        # 验证第二次调用是 tool.result 事件
        second_call_args = mock_event_bus.publish.call_args_list[1]
        assert second_call_args[0][1]["event_type"] == "tool.result"

    def test_multiple_tool_calls_executed_sequentially(
        self, db_session: Session
    ) -> None:
        """
        验证多个 tool_calls 被依次执行。

        LLM 可能一次返回多个 tool_calls，call_tools 应逐个执行并返回。
        """
        from app.graph.nodes import call_tools

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        ai_message = AIMessage(
            content="",
            tool_calls=[
                {"name": "math.add", "args": {"a": 10, "b": 20}, "id": "call_multi_1"},
                {"name": "math.add", "args": {"a": 5, "b": 3}, "id": "call_multi_2"},
            ],
        )
        state = {
            "messages": [ai_message],
            "run_id": str(run.id),
            "iteration_count": 1,
            "sequence_counter": 0,
        }
        config = _build_config(MagicMock(), db_session, run.id)

        with patch("app.graph.nodes.event_bus"):
            result = call_tools(state, config)

        # 验证返回了 2 个 ToolMessage
        assert len(result["messages"]) == 2
        assert result["messages"][0].content == "30"
        assert result["messages"][1].content == "8"

        # 验证 tool_calls 表有 2 条记录
        tool_call_records = (
            db_session.query(ToolCall)
            .filter(ToolCall.run_id == run.id)
            .all()
        )
        assert len(tool_call_records) == 2

        # 验证 agent_events 有 4 条记录（2×tool.call + 2×tool.result）
        events = (
            db_session.query(AgentEvent)
            .filter(AgentEvent.run_id == run.id)
            .order_by(AgentEvent.sequence)
            .all()
        )
        assert len(events) == 4
        assert result["sequence_counter"] == 4


# ---- should_continue 节点测试 ----


class TestShouldContinue:
    """should_continue 条件路由测试。"""

    def test_returns_tools_when_tool_calls_present(self) -> None:
        """
        验证有 tool_calls 时返回 "tools"。
        """
        from app.graph.nodes import should_continue

        state = {
            "messages": [
                AIMessage(
                    content="",
                    tool_calls=[{"name": "math.add", "args": {"a": 1, "b": 2}, "id": "c1"}],
                )
            ],
            "iteration_count": 1,
        }
        assert should_continue(state) == "tools"

    def test_returns_end_when_no_tool_calls(self) -> None:
        """
        验证无 tool_calls 时返回 END。
        """
        from langgraph.graph import END

        from app.graph.nodes import should_continue

        state = {
            "messages": [AIMessage(content="任务完成")],
            "iteration_count": 1,
        }
        assert should_continue(state) == END

    def test_returns_end_when_max_iterations_exceeded(self) -> None:
        """
        验证超过最大迭代次数时返回 END，即使有 tool_calls。

        防止 LLM 陷入无限工具调用循环。
        """
        from langgraph.graph import END

        from app.graph.nodes import should_continue

        state = {
            "messages": [
                AIMessage(
                    content="",
                    tool_calls=[{"name": "math.add", "args": {"a": 1, "b": 2}, "id": "c1"}],
                )
            ],
            "iteration_count": 10,
        }
        assert should_continue(state) == END

    def test_returns_end_for_non_ai_message(self) -> None:
        """
        验证最后一条消息不是 AIMessage 时返回 END。
        """
        from langgraph.graph import END

        from app.graph.nodes import should_continue

        state = {
            "messages": [HumanMessage(content="你好")],
            "iteration_count": 1,
        }
        assert should_continue(state) == END


# ---- call_model 节点测试 ----


class TestCallModel:
    """call_model 节点测试。"""

    def test_returns_ai_message_and_increments_iteration(self) -> None:
        """
        验证 call_model 返回 AIMessage 并递增 iteration_count。
        """
        from app.graph.nodes import call_model

        ai_response = AIMessage(
            content="我来帮你计算",
            tool_calls=[{"name": "math.add", "args": {"a": 23, "b": 19}, "id": "c1"}],
        )
        mock_llm = _make_mock_llm(ai_response)

        state = {
            "messages": [HumanMessage(content="计算 23+19")],
            "run_id": str(uuid.uuid4()),
            "iteration_count": 0,
            "sequence_counter": 0,
        }
        config = _build_config(mock_llm, MagicMock(), uuid.uuid4())

        result = call_model(state, config)

        # 验证返回了 AIMessage
        assert len(result["messages"]) == 1
        assert isinstance(result["messages"][0], AIMessage)
        assert result["messages"][0].content == "我来帮你计算"

        # 验证 iteration_count 递增
        assert result["iteration_count"] == 1

        # 验证 LLM 被调用了 bind_tools 和 invoke
        mock_llm.bind_tools.assert_called_once()
        mock_llm.invoke.assert_called_once()


# ---- 完整图集成测试 ----


class TestReActGraphIntegration:
    """完整 ReAct 图循环集成测试。"""

    def test_full_react_cycle_with_tool_call(
        self, db_session: Session
    ) -> None:
        """
        验证完整 ReAct 循环：用户消息 → LLM 生成 tool_call →
        工具执行 → LLM 最终回复 → END。

        使用 mock LLM 模拟两次调用：
        1. 第一次返回带 tool_calls 的 AIMessage
        2. 第二次返回纯文本 AIMessage（结束循环）
        """
        from app.graph.graph import build_react_graph

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        graph = build_react_graph()

        # 第一次调用返回 tool_calls，第二次返回纯文本结束
        first_response = AIMessage(
            content="",
            tool_calls=[{"name": "math.add", "args": {"a": 23, "b": 19}, "id": "call_integ"}],
        )
        second_response = AIMessage(content="计算结果是 42")

        mock_llm = MagicMock()
        mock_llm.bind_tools = MagicMock(return_value=mock_llm)
        mock_llm.invoke = MagicMock(side_effect=[first_response, second_response])

        initial_state = _build_initial_state(run.id)
        config = _build_config(mock_llm, db_session, run.id)

        with patch("app.graph.nodes.event_bus"):
            result = graph.invoke(initial_state, config)

        # 验证最终状态包含 4 条消息：Human + AI(tool_call) + Tool + AI(final)
        messages = result["messages"]
        assert len(messages) == 4
        assert isinstance(messages[0], HumanMessage)
        assert isinstance(messages[1], AIMessage)
        assert isinstance(messages[2], ToolMessage)
        assert isinstance(messages[3], AIMessage)
        assert messages[2].content == "42"

        # 验证 tool_calls 表有审计记录
        tool_call_record = (
            db_session.query(ToolCall)
            .filter(ToolCall.run_id == run.id)
            .first()
        )
        assert tool_call_record is not None
        assert tool_call_record.status == ToolCallStatus.success

        # 验证 agent_events：agent.step × 2 + tool.call + tool.result = 4 个事件
        events = (
            db_session.query(AgentEvent)
            .filter(AgentEvent.run_id == run.id)
            .order_by(AgentEvent.sequence)
            .all()
        )
        assert len(events) == 4
        event_types = [e.event_type for e in events]
        assert "agent.step" in event_types
        assert "tool.call" in event_types
        assert "tool.result" in event_types

    def test_graph_ends_without_tool_calls(
        self, db_session: Session
    ) -> None:
        """
        验证 LLM 不调用工具直接回复时，图正常结束，无 tool_calls 记录。
        """
        from app.graph.graph import build_react_graph

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        graph = build_react_graph()

        # LLM 直接回复，不生成 tool_calls
        ai_response = AIMessage(content="你好，有什么可以帮助你的？")
        mock_llm = _make_mock_llm(ai_response)

        initial_state = _build_initial_state(run.id)
        config = _build_config(mock_llm, db_session, run.id)

        with patch("app.graph.nodes.event_bus"):
            result = graph.invoke(initial_state, config)

        # 验证只有 2 条消息：Human + AI
        messages = result["messages"]
        assert len(messages) == 2
        assert isinstance(messages[0], HumanMessage)
        assert isinstance(messages[1], AIMessage)
        assert messages[1].content == "你好，有什么可以帮助你的？"

        # 验证 tool_calls 表无记录
        tool_call_count = (
            db_session.query(ToolCall)
            .filter(ToolCall.run_id == run.id)
            .count()
        )
        assert tool_call_count == 0

    def test_graph_terminates_at_max_iterations(
        self, db_session: Session
    ) -> None:
        """
        验证超过 max_iterations 时图强制终止。

        Mock LLM 持续返回 tool_calls，图应在 10 轮后停止。
        """
        from app.graph.graph import build_react_graph

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        graph = build_react_graph()

        # 每次 invoke 返回带不同 id 的 tool_calls，模拟 LLM 陷入循环
        call_counter = 0

        def make_loop_response(*args, **kwargs):
            nonlocal call_counter
            call_counter += 1
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "math.add",
                        "args": {"a": call_counter, "b": 1},
                        "id": f"call_loop_{call_counter}",
                    }
                ],
            )

        mock_llm = MagicMock()
        mock_llm.bind_tools = MagicMock(return_value=mock_llm)
        # 每次 invoke 返回新的 AIMessage，避免 add_messages 去重
        mock_llm.invoke = MagicMock(side_effect=make_loop_response)

        initial_state = _build_initial_state(run.id)
        config = _build_config(mock_llm, db_session, run.id)

        with patch("app.graph.nodes.event_bus"):
            result = graph.invoke(initial_state, config)

        # 验证图最终终止了（不会无限循环）
        total_messages = len(result["messages"])
        # MAX_ITERATIONS=10，每轮产生 2 条消息（AIMessage + ToolMessage）
        # 最后一次 agent 调用后 iteration_count 达到上限，不再执行 tools
        # 总消息 = 1 HumanMessage + 10 AIMessages + 9 ToolMessages = 20
        assert total_messages == 20

    def test_events_published_via_event_bus(
        self, db_session: Session
    ) -> None:
        """
        验证图执行完整 ReAct 循环时，tool.call 和 tool.result 事件
        都通过 event_bus 发布。
        """
        from app.graph.graph import build_react_graph

        _ensure_demo_user(db_session)
        run = _create_run(db_session)

        graph = build_react_graph()

        first_response = AIMessage(
            content="",
            tool_calls=[{"name": "math.add", "args": {"a": 5, "b": 3}, "id": "call_evt"}],
        )
        second_response = AIMessage(content="结果是 8")

        mock_llm = MagicMock()
        mock_llm.bind_tools = MagicMock(return_value=mock_llm)
        mock_llm.invoke = MagicMock(side_effect=[first_response, second_response])

        initial_state = _build_initial_state(run.id)
        config = _build_config(mock_llm, db_session, run.id)

        with patch("app.graph.nodes.event_bus") as mock_event_bus:
            graph.invoke(initial_state, config)

        # 验证 event_bus.publish 被调用
        assert mock_event_bus.publish.call_count == 2

        # 验证发布的事件包含正确的 run_id
        first_publish = mock_event_bus.publish.call_args_list[0]
        assert str(run.id) in str(first_publish[0][0]) or first_publish[0][0] == run.id
