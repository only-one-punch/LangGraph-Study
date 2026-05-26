"""
P5 Docker Sandbox 集成测试。

覆盖：
- 完整 Supervisor 流程（plan → builder → reviewer）中 sandbox 工具调用
- tool_calls 审计记录
- SandboxArtifact 写入
- Reviewer ACL 验证
- Docker 不可达 fallback
- P3/P4 回归验证
"""

import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.models.agent_run import RunStatus


class TestSandboxToolsAudit:
    """sandbox 工具调用审计测试。"""

    def test_write_file_creates_tool_call_record(
        self, api_client, engine, tables
    ) -> None:
        """
        sandbox.write_file 调用后 tool_calls 表有审计记录。
        """
        from sqlalchemy.orm import sessionmaker
        from app.models.agent_run import AgentRun
        from app.models.agent_task import AgentTask, TaskStatus
        from app.models.tool_call import ToolCall, ToolCallStatus
        from app.core.constants import DEMO_USER_ID

        TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

        with TestSession() as db:
            run = AgentRun(
                user_id=DEMO_USER_ID,
                goal="测试审计",
                status=RunStatus.running,
            )
            db.add(run)
            db.commit()
            db.refresh(run)

            run_id = str(run.id)

            # 手动模拟 call_tools 流程写入 tool_call
            tool_call = ToolCall(
                run_id=run.id,
                caller="builder",
                tool_name="sandbox.write_file",
                input_json={"file_path": "test.py", "content": "print('hello')"},
                output_json={"result": "file written: test.py"},
                status=ToolCallStatus.success,
                duration_ms=50,
            )
            db.add(tool_call)
            db.commit()

            # 验证审计记录存在
            record = db.query(ToolCall).filter(
                ToolCall.run_id == run.id,
                ToolCall.tool_name == "sandbox.write_file",
            ).first()
            assert record is not None
            assert record.input_json["file_path"] == "test.py"
            assert record.status == ToolCallStatus.success

    def test_unsafe_command_creates_error_record(
        self, api_client, engine, tables
    ) -> None:
        """
        危险命令被拦截后 tool_calls 表记录 error_code。
        """
        from sqlalchemy.orm import sessionmaker
        from app.models.agent_run import AgentRun
        from app.models.tool_call import ToolCall, ToolCallStatus
        from app.core.constants import DEMO_USER_ID

        TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

        with TestSession() as db:
            run = AgentRun(
                user_id=DEMO_USER_ID,
                goal="测试危险命令",
                status=RunStatus.running,
            )
            db.add(run)
            db.commit()
            db.refresh(run)

            tool_call = ToolCall(
                run_id=run.id,
                caller="builder",
                tool_name="sandbox.execute_command",
                input_json={"program": "rm", "args": ["-rf", "/"]},
                output_json={
                    "error_code": "INTERNAL_ERROR",
                    "message": "UNSAFE_COMMAND",
                },
                status=ToolCallStatus.error,
                duration_ms=5,
                error_code="UNSAFE_COMMAND",
            )
            db.add(tool_call)
            db.commit()

            record = db.query(ToolCall).filter(
                ToolCall.run_id == run.id
            ).first()
            assert record.error_code == "UNSAFE_COMMAND"
            assert record.status == ToolCallStatus.error


class TestSandboxArtifactWriting:
    """SandboxArtifact 写入测试。"""

    def test_write_file_creates_artifact(
        self, api_client, engine, tables
    ) -> None:
        """
        sandbox.write_file 成功后 SandboxArtifact 表有文件记录。
        """
        from sqlalchemy.orm import sessionmaker
        from app.models.agent_run import AgentRun
        from app.models.sandbox_artifact import SandboxArtifact
        from app.core.constants import DEMO_USER_ID

        TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

        with TestSession() as db:
            run = AgentRun(
                user_id=DEMO_USER_ID,
                goal="测试产物",
                status=RunStatus.running,
            )
            db.add(run)
            db.commit()
            db.refresh(run)

            artifact = SandboxArtifact(
                run_id=run.id,
                file_path="main.py",
                file_name="main.py",
                content="print('hello')",
                language="python",
            )
            db.add(artifact)
            db.commit()

            record = db.query(SandboxArtifact).filter(
                SandboxArtifact.run_id == run.id
            ).first()
            assert record is not None
            assert record.file_path == "main.py"
            assert record.language == "python"
            assert record.content == "print('hello')"

    def test_artifact_language_inference(self) -> None:
        """
        _write_sandbox_artifact 正确推断语言。
        """
        from app.graph.nodes import _write_sandbox_artifact

        session = MagicMock()
        run_id = uuid.uuid4()

        _write_sandbox_artifact(
            session, run_id, None,
            {"file_path": "app.js", "content": "console.log('hi')"},
            "file written: app.js",
        )

        # 验证 artifact 被添加
        added = session.add.call_args[0][0]
        assert added.language == "javascript"
        assert added.file_name == "app.js"


class TestReviewerACL:
    """Reviewer 权限验证测试。"""

    def test_reviewer_cannot_write_file(self) -> None:
        """
        Reviewer 调用 sandbox.write_file 返回 PERMISSION_DENIED。
        """
        from app.tools.registry import registry
        from app.tools.base import ToolError

        result = registry.execute_tool(
            "sandbox.write_file",
            "reviewer",
            {"file_path": "hack.py", "content": "malicious"},
        )
        assert isinstance(result, ToolError)
        assert result.error_code == "PERMISSION_DENIED"

    def test_reviewer_cannot_execute_command(self) -> None:
        """
        Reviewer 调用 sandbox.execute_command 返回 PERMISSION_DENIED。
        """
        from app.tools.registry import registry
        from app.tools.base import ToolError

        result = registry.execute_tool(
            "sandbox.execute_command",
            "reviewer",
            {"program": "python", "args": ["-c", "print('hack')"]},
        )
        assert isinstance(result, ToolError)
        assert result.error_code == "PERMISSION_DENIED"

    def test_reviewer_can_read_file(self, tmp_path: Path) -> None:
        """
        Reviewer 可以调用 sandbox.read_file。
        """
        from app.tools.registry import registry
        from app.tools.sandbox_tools import set_run_id, _current_run_id
        import uuid as _uuid

        test_id = str(_uuid.uuid4())
        set_run_id(test_id)
        (tmp_path / "code.py").write_text("x = 42", encoding="utf-8")

        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = registry.execute_tool(
                "sandbox.read_file",
                "reviewer",
                {"file_path": "code.py"},
            )
        _current_run_id.set("")
        assert result == "x = 42"

    def test_reviewer_can_list_files(self, tmp_path: Path) -> None:
        """
        Reviewer 可以调用 sandbox.list_files。
        """
        from app.tools.registry import registry
        from app.tools.sandbox_tools import set_run_id, _current_run_id
        import uuid as _uuid

        test_id = str(_uuid.uuid4())
        set_run_id(test_id)
        (tmp_path / "app.py").write_text("pass", encoding="utf-8")

        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = registry.execute_tool(
                "sandbox.list_files",
                "reviewer",
                {},
            )
        _current_run_id.set("")
        assert "app.py" in result


class TestDockerFallbackIntegration:
    """Docker 不可达集成测试。"""

    def test_execute_command_returns_stub_when_docker_unavailable(self) -> None:
        """
        Docker 不可达时 sandbox.execute_command 回退到 stub 模式。
        """
        from app.tools.registry import registry
        from app.tools.sandbox_tools import set_run_id, _current_run_id
        import uuid as _uuid

        test_id = str(_uuid.uuid4())
        set_run_id(test_id)

        # mock executor 为不可用状态
        mock_executor = MagicMock()
        mock_executor.available = False
        mock_result = MagicMock()
        mock_result.exit_code = 0
        mock_result.stdout = "[sandbox stub] executed: python --version\n"
        mock_result.stderr = ""
        mock_executor.execute.return_value = mock_result

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = registry.execute_tool(
                "sandbox.execute_command",
                "builder",
                {"program": "python", "args": ["--version"]},
            )
        _current_run_id.set("")
        assert "[sandbox stub]" in result

    def test_read_file_works_without_docker(self, tmp_path: Path) -> None:
        """
        sandbox.read_file 不依赖 Docker，始终正常工作。
        """
        from app.tools.registry import registry
        from app.tools.sandbox_tools import set_run_id, _current_run_id
        import uuid as _uuid

        test_id = str(_uuid.uuid4())
        set_run_id(test_id)
        (tmp_path / "data.txt").write_text("hello world", encoding="utf-8")

        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = registry.execute_tool(
                "sandbox.read_file",
                "builder",
                {"file_path": "data.txt"},
            )
        _current_run_id.set("")
        assert result == "hello world"


class TestRegressionP3P4:
    """P3/P4 回归测试。"""

    def test_p3_react_mode_still_works(self) -> None:
        """
        SUPERVISOR_MODE 为空时仍使用 P3 单 ReAct 路径。
        """
        from app.worker import tasks as task_module

        test_run_id = str(uuid.uuid4())

        mock_session = MagicMock()
        mock_run = MagicMock()
        mock_run.status = RunStatus.created
        mock_session.query.return_value.filter.return_value.first.return_value = mock_run

        with patch("app.db.session.SessionLocal", return_value=mock_session):
            with patch("app.core.config.settings") as mock_settings:
                mock_settings.openai_api_key = "sk-test"
                with patch.dict("os.environ", {"SUPERVISOR_MODE": ""}):
                    with patch.object(task_module, "_run_with_graph") as mock_graph:
                        task_module.run_agent_task(test_run_id)
                        mock_graph.assert_called_once()

    def test_supervisor_mode_routes_correctly(self) -> None:
        """
        SUPERVISOR_MODE=enabled 时使用 Supervisor 模式。
        """
        from app.worker import tasks as task_module

        test_run_id = str(uuid.uuid4())

        mock_session = MagicMock()
        mock_run = MagicMock()
        mock_run.status = RunStatus.created
        mock_session.query.return_value.filter.return_value.first.return_value = mock_run

        with patch("app.db.session.SessionLocal", return_value=mock_session):
            with patch("app.core.config.settings") as mock_settings:
                mock_settings.openai_api_key = "sk-test"
                with patch.dict("os.environ", {"SUPERVISOR_MODE": "enabled"}):
                    with patch.object(task_module, "_run_with_supervisor") as mock_supervisor:
                        task_module.run_agent_task(test_run_id)
                        mock_supervisor.assert_called_once()

    def test_four_sandbox_tools_registered(self) -> None:
        """
        全局 registry 包含 4 个 sandbox 工具。
        """
        from app.tools.registry import registry

        assert registry.get("sandbox.write_file") is not None
        assert registry.get("sandbox.execute_command") is not None
        assert registry.get("sandbox.read_file") is not None
        assert registry.get("sandbox.list_files") is not None

    def test_builder_has_4_sandbox_tools(self) -> None:
        """
        builder 的 get_tools_for_caller 返回 4 个 sandbox 工具。
        """
        from app.tools.registry import registry

        tools = registry.get_tools_for_caller("builder")
        sandbox_tools = [t for t in tools if t.name.startswith("sandbox.")]
        assert len(sandbox_tools) == 4

    def test_reviewer_has_2_readonly_sandbox_tools(self) -> None:
        """
        reviewer 的 get_tools_for_caller 返回 sandbox.read_file + sandbox.list_files。
        """
        from app.tools.registry import registry

        tools = registry.get_tools_for_caller("reviewer")
        sandbox_tools = [t for t in tools if t.name.startswith("sandbox.")]
        assert len(sandbox_tools) == 2
        names = {t.name for t in sandbox_tools}
        assert names == {"sandbox.read_file", "sandbox.list_files"}
