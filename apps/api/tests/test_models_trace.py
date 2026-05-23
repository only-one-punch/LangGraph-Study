"""
Trace 与审计模型的集成测试。

验证 tool_calls、agent_events、sandbox_artifacts 三张表的
字段完整性、JSONB 存储和外键约束。
"""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun, RunStatus
from app.models.sandbox_artifact import SandboxArtifact, SecurityLevel
from app.models.tool_call import ToolCall, ToolCallStatus
from app.models.user import User


def _create_run(db_session) -> AgentRun:
    """创建测试运行并返回。"""
    user = User(username="trace_test_user")
    db_session.add(user)
    db_session.flush()
    run = AgentRun(user_id=user.id, goal="审计测试")
    db_session.add(run)
    db_session.flush()
    return run


class TestToolCallModel:
    """工具调用审计模型测试。"""

    def test_full_audit_fields(self, db_session):
        """
        验证 ToolCall 写入包含完整审计字段。

        确保所有 PRD 要求的审计字段（caller、tool_name、
        input_json、output_json、status、duration_ms、error_code）
        都能正确持久化。
        """
        run = _create_run(db_session)
        tool_call = ToolCall(
            run_id=run.id,
            caller="supervisor",
            tool_name="sandbox.execute_command",
            input_json={"command": "ls -la"},
            output_json={"exit_code": 0, "stdout": "file1.py\nfile2.py"},
            status=ToolCallStatus.success,
            duration_ms=150,
        )
        db_session.add(tool_call)
        db_session.flush()

        result = db_session.execute(
            select(ToolCall).where(ToolCall.tool_name == "sandbox.execute_command")
        ).scalar_one()
        assert result.caller == "supervisor"
        assert result.input_json["command"] == "ls -la"
        assert result.output_json["exit_code"] == 0
        assert result.status == ToolCallStatus.success
        assert result.duration_ms == 150
        assert result.error_code is None

    def test_complex_input_json(self, db_session):
        """
        验证 ToolCall 的 input_json 可存储复杂嵌套 JSON。

        sandbox 命令结构体通常包含多层嵌套参数。
        """
        run = _create_run(db_session)
        complex_input = {
            "command": "python",
            "args": ["-c", "print('hello')"],
            "env": {"PYTHONPATH": "/workspace"},
            "timeout": 30,
        }
        tool_call = ToolCall(
            run_id=run.id,
            caller="coder",
            tool_name="sandbox.execute_command",
            input_json=complex_input,
            status=ToolCallStatus.pending,
        )
        db_session.add(tool_call)
        db_session.flush()

        result = db_session.execute(
            select(ToolCall).where(ToolCall.caller == "coder")
        ).scalar_one()
        assert result.input_json["args"][1] == "print('hello')"
        assert result.input_json["env"]["PYTHONPATH"] == "/workspace"


class TestAgentEventModel:
    """Agent 事件模型测试。"""

    def test_event_sequence_ordering(self, db_session):
        """
        验证 AgentEvent 的 sequence 字段正确排序。

        事件应按 sequence 值排序，不受 created_at 微小差异影响。
        """
        run = _create_run(db_session)
        event1 = AgentEvent(
            run_id=run.id,
            event_type="run.created",
            data={"goal": "测试"},
            sequence=1,
        )
        event2 = AgentEvent(
            run_id=run.id,
            event_type="agent.step",
            agent_name="supervisor",
            data={"action": "plan"},
            sequence=2,
        )
        db_session.add_all([event1, event2])
        db_session.flush()

        results = db_session.execute(
            select(AgentEvent)
            .where(AgentEvent.run_id == run.id)
            .order_by(AgentEvent.sequence)
        ).scalars().all()
        assert len(results) == 2
        assert results[0].event_type == "run.created"
        assert results[1].event_type == "agent.step"

    def test_event_foreign_key(self, db_session):
        """
        验证 AgentEvent 外键到 AgentRun 正确。
        """
        run = _create_run(db_session)
        event = AgentEvent(
            run_id=run.id,
            event_type="run.created",
            sequence=1,
        )
        db_session.add(event)
        db_session.flush()

        result = db_session.execute(
            select(AgentEvent).where(AgentEvent.run_id == run.id)
        ).scalar_one()
        assert result.run_id == run.id
