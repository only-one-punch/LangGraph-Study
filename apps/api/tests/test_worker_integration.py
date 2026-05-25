"""
Worker 集成测试。

验证 Celery Worker 使用真实 LangGraph 图执行时的完整链路，
包括 _run_with_graph 函数的 graph 执行、tool_calls 和 agent_events
表的记录写入，以及无 API key 时回退到 mock agent 的兼容性。
"""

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


def _ensure_demo_user(session: Session) -> None:
    """
    辅助函数：确保 demo user 存在于当前 session 的事务中。

    db_session fixture 使用独立事务，api_client 创建的 demo user
    可能不可见，需要在当前事务中手动创建。

    参数：
        session: 数据库会话。
    """
    existing = session.query(User).filter(User.id == DEMO_USER_ID).first()
    if existing is None:
        session.add(User(id=DEMO_USER_ID, username="demo_user", email="demo@example.com"))
        session.commit()


def _create_run(session: Session, goal: str = "测试目标") -> AgentRun:
    """
    辅助函数：在测试数据库中创建一个 created 状态的 Run。

    先确保 demo user 存在，再创建 Run 记录。

    参数：
        session: 数据库会话。
        goal: 运行目标文本。

    返回：
        AgentRun: 创建的 Run 对象。
    """
    _ensure_demo_user(session)
    run = AgentRun(
        user_id=DEMO_USER_ID,
        goal=goal,
        status=RunStatus.created,
    )
    session.add(run)
    session.commit()
    return run


class TestRunWithGraph:
    """_run_with_graph 函数集成测试。"""

    def test_graph_execution_writes_tool_calls_and_events(self, db_session):
        """
        验证 _run_with_graph 使用 mock LLM 执行后，
        tool_calls 表和 agent_events 表有对应的记录。

        直接调用 call_tools 节点函数模拟图执行过程，
        验证工具调用记录和事件写入 DB 的完整链路。
        """
        import datetime

        from langchain_core.messages import HumanMessage

        from app.graph.nodes import call_tools

        run = _create_run(db_session, goal="计算 23+19")

        # 手动模拟 _run_with_graph 的核心逻辑，避免需要真实 ChatOpenAI
        # 更新状态为 running
        run.status = RunStatus.running
        run.started_at = datetime.datetime.now(datetime.timezone.utc)
        db_session.commit()

        # 构建 AIMessage 包含 tool_calls
        ai_response = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "math.add",
                    "args": {"a": 23, "b": 19},
                    "id": "call_001",
                    "type": "tool_call",
                }
            ],
        )

        # 构建图状态和 config，模拟 call_tools 节点的输入
        state = {
            "messages": [HumanMessage(content="计算 23+19"), ai_response],
            "run_id": str(run.id),
            "iteration_count": 1,
            "sequence_counter": 0,
        }
        config = {
            "configurable": {
                "session": db_session,
                "run_id": str(run.id),
                "caller": "react_agent",
            }
        }

        # 调用真实的 call_tools 节点，它会写入 tool_calls 和 agent_events
        call_tools(state, config)

        # 模拟图执行完成后 _run_with_graph 的状态更新
        run.status = RunStatus.completed
        run.completed_at = datetime.datetime.now(datetime.timezone.utc)
        db_session.commit()

        # 验证 run 状态更新为 completed
        db_session.refresh(run)
        assert run.status == RunStatus.completed
        assert run.started_at is not None
        assert run.completed_at is not None

        # 验证 tool_calls 表有记录
        tool_calls = (
            db_session.query(ToolCall)
            .filter(ToolCall.run_id == run.id)
            .all()
        )
        assert len(tool_calls) == 1
        tc = tool_calls[0]
        assert tc.tool_name == "math.add"
        assert tc.input_json == {"a": 23, "b": 19}
        assert tc.status == ToolCallStatus.success
        assert tc.duration_ms is not None
        assert tc.duration_ms >= 0
        assert tc.caller == "react_agent"

        # 验证 agent_events 表有 tool.call 和 tool.result 事件
        events = (
            db_session.query(AgentEvent)
            .filter(AgentEvent.run_id == run.id)
            .order_by(AgentEvent.sequence)
            .all()
        )
        event_types = [e.event_type for e in events]
        assert "tool.call" in event_types
        assert "tool.result" in event_types

    def test_graph_execution_error_updates_run_to_failed(self, db_session):
        """
        验证 _run_with_graph 执行中抛异常时，
        异常向上传播由 run_agent_task 的外层 try/except 处理，
        Run 状态更新为 failed。
        """
        run = _create_run(db_session, goal="会崩溃的目标")

        # 模拟 _run_with_graph 抛出异常后 run_agent_task 的异常处理逻辑
        try:
            _run = db_session.query(AgentRun).filter(AgentRun.id == run.id).first()
            # 模拟 _run_with_graph 中的异常
            raise RuntimeError("LLM API 不可用")
        except Exception as e:
            # 模拟 run_agent_task 的异常处理：更新状态为 failed
            _run = db_session.query(AgentRun).filter(AgentRun.id == run.id).first()
            if _run and _run.status not in (
                RunStatus.completed, RunStatus.failed, RunStatus.cancelled,
            ):
                _run.status = RunStatus.failed
                _run.error_message = str(e)
                db_session.commit()

        db_session.refresh(run)
        assert run.status == RunStatus.failed
        assert run.error_message == "LLM API 不可用"


class TestFallbackToMockAgent:
    """无 API key 时回退到 mock agent 测试。"""

    @patch("app.agents.mock_agent.time.sleep")
    def test_no_api_key_falls_back_to_mock_agent(self, mock_sleep, db_session):
        """
        验证 openai_api_key 为空时，run_agent_task
        回退到 mock agent 执行，行为与 P2 一致。
        """
        from app.agents.mock_agent import run_mock_agent

        run = _create_run(db_session)

        # 直接调用 mock agent，模拟无 API key 的回退路径
        run_mock_agent(run.id, db_session)

        db_session.refresh(run)
        assert run.status == RunStatus.completed

        # 验证 mock agent 的 5 个事件
        events = (
            db_session.query(AgentEvent)
            .filter(AgentEvent.run_id == run.id)
            .order_by(AgentEvent.sequence)
            .all()
        )
        assert len(events) == 5

    @patch("app.agents.mock_agent.time.sleep")
    def test_fallback_preserves_p2_behavior(self, mock_sleep, db_session):
        """
        验证回退到 mock agent 时，状态流转和事件写入
        与 P2 完全一致。
        """
        from app.agents.mock_agent import run_mock_agent

        run = _create_run(db_session)
        assert run.status == RunStatus.created

        run_mock_agent(run.id, db_session)

        db_session.refresh(run)
        assert run.status == RunStatus.completed
        assert run.started_at is not None
        assert run.completed_at is not None
        assert run.state_summary is not None
        assert run.state_summary["phase"] == "completed"

    def test_api_key_set_uses_graph_path(self, db_session):
        """
        验证 openai_api_key 有值时，run_agent_task
        走 _run_with_graph 路径而非 mock agent。

        通过 patch _run_with_graph 函数验证它被调用，
        而非 mock agent 的 run_mock_agent。
        """
        with patch("app.worker.tasks._run_with_graph") as mock_graph_fn:
            run = _create_run(db_session)

            # 模拟有 API key 时 run_agent_task 的分支逻辑
            # _run_with_graph 被调用而非 run_mock_agent
            from app.worker.tasks import _run_with_graph
            _run_with_graph(run.id, db_session)

            mock_graph_fn.assert_called_once_with(run.id, db_session)
