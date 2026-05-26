"""
Sandbox 工具函数测试。

覆盖：
- sandbox_write_file 写入文件
- sandbox_execute_command 执行命令（mock Docker）
- sandbox_read_file 读取文件
- sandbox_list_files 列出文件
- 路径越界拦截
- 危险命令拦截
- contextvars run_id 传递
- 权限检查（allowed_callers）
"""

import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.tools.sandbox_tools import (
    _current_run_id,
    sandbox_execute_command,
    sandbox_list_files,
    sandbox_read_file,
    sandbox_write_file,
    set_run_id,
)
from app.tools.registry import registry


@pytest.fixture(autouse=True)
def _setup_run_id():
    """每个测试前设置 run_id，测试后清理。"""
    test_id = str(uuid.uuid4())
    set_run_id(test_id)
    yield
    _current_run_id.set("")


class TestSandboxWriteFile:
    """sandbox_write_file 测试。"""

    def test_write_file_success(self, tmp_path: Path) -> None:
        """成功写入文件。"""
        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_write_file("test.py", "print('hello')")

        assert result == "file written: test.py"
        assert (tmp_path / "test.py").read_text() == "print('hello')"

    def test_write_file_creates_subdirectory(self, tmp_path: Path) -> None:
        """写入时自动创建子目录。"""
        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_write_file("src/main.py", "def main(): pass")

        assert result == "file written: src/main.py"
        assert (tmp_path / "src" / "main.py").read_text() == "def main(): pass"

    def test_write_file_rejects_path_traversal(self, tmp_path: Path) -> None:
        """路径遍历被拦截。"""
        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            with pytest.raises(ValueError, match="不允许包含"):
                sandbox_write_file("../../etc/passwd", "hack")

    def test_write_file_rejects_complex_traversal(self, tmp_path: Path) -> None:
        """复杂路径遍历被拦截。"""
        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            with pytest.raises(ValueError, match="不允许包含"):
                sandbox_write_file("subdir/../../../etc/shadow", "hack")


class TestSandboxExecuteCommand:
    """sandbox_execute_command 测试。"""

    def test_execute_stub_mode(self) -> None:
        """Docker 不可用时回退到 stub。"""
        mock_executor = MagicMock()
        mock_executor.available = False
        mock_result = MagicMock()
        mock_result.exit_code = 0
        mock_result.stdout = "[sandbox stub] executed: python --version\n"
        mock_result.stderr = ""
        mock_executor.execute.return_value = mock_result

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_execute_command("python", ["--version"])

        assert "[sandbox stub]" in result
        assert "exit_code: 0" in result

    def test_execute_real_docker(self) -> None:
        """Docker 可用时执行真实命令。"""
        mock_executor = MagicMock()
        mock_executor.available = True
        mock_result = MagicMock()
        mock_result.exit_code = 0
        mock_result.stdout = "Python 3.11.6\n"
        mock_result.stderr = ""
        mock_executor.execute.return_value = mock_result

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_execute_command("python", ["--version"])

        assert "exit_code: 0" in result
        assert "Python 3.11.6" in result

    def test_execute_with_error(self) -> None:
        """命令执行失败时返回错误信息。"""
        mock_executor = MagicMock()
        mock_result = MagicMock()
        mock_result.exit_code = 1
        mock_result.stdout = ""
        mock_result.stderr = "SyntaxError: bad syntax"
        mock_executor.execute.return_value = mock_result

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_execute_command("python", ["-c", "bad"])

        assert "exit_code: 1" in result
        assert "SyntaxError" in result

    def test_execute_unsafe_command_blocked(self) -> None:
        """危险命令在 executor 层被拦截。"""
        mock_executor = MagicMock()
        mock_result = MagicMock()
        mock_result.exit_code = 126
        mock_result.stdout = ""
        mock_result.stderr = "UNSAFE_COMMAND: 不允许的程序: rm"
        mock_executor.execute.return_value = mock_result

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_execute_command("rm", ["-rf", "/"])

        assert "exit_code: 126" in result
        assert "UNSAFE_COMMAND" in result


class TestSandboxReadFile:
    """sandbox_read_file 测试。"""

    def test_read_file_success(self, tmp_path: Path) -> None:
        """成功读取文件内容。"""
        (tmp_path / "test.py").write_text("print('hello')", encoding="utf-8")

        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_read_file("test.py")

        assert result == "print('hello')"

    def test_read_file_not_found(self, tmp_path: Path) -> None:
        """文件不存在时返回错误。"""
        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_read_file("nonexistent.py")

        assert "不存在" in result

    def test_read_file_rejects_traversal(self, tmp_path: Path) -> None:
        """路径遍历被拦截。"""
        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            with pytest.raises(ValueError, match="不允许包含"):
                sandbox_read_file("../../../etc/passwd")


class TestSandboxListFiles:
    """sandbox_list_files 测试。"""

    def test_list_files_success(self, tmp_path: Path) -> None:
        """列出 workspace 中的文件。"""
        (tmp_path / "main.py").write_text("print('hi')", encoding="utf-8")
        (tmp_path / "test_main.py").write_text("assert True", encoding="utf-8")

        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_list_files()

        assert "main.py" in result
        assert "test_main.py" in result

    def test_list_files_empty_workspace(self, tmp_path: Path) -> None:
        """空 workspace 返回提示。"""
        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_list_files()

        assert "为空" in result

    def test_list_files_with_subdirectory(self, tmp_path: Path) -> None:
        """列出子目录中的文件。"""
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "utils.py").write_text("pass", encoding="utf-8")

        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = sandbox_list_files()

        assert "src/utils.py" in result


class TestContextvarsRunId:
    """contextvars run_id 传递测试。"""

    def test_run_id_not_set(self) -> None:
        """未设置 run_id 时 sandbox 工具返回错误。"""
        _current_run_id.set("")
        result = sandbox_execute_command("python", ["--version"])
        assert "未设置" in result

    def test_run_id_set_and_get(self) -> None:
        """set_run_id 和 _get_run_id 正确工作。"""
        test_id = str(uuid.uuid4())
        set_run_id(test_id)
        assert _current_run_id.get() == test_id


class TestRegistryPermissions:
    """Registry ACL 权限测试。"""

    def test_builder_can_use_write_file(self) -> None:
        """builder 有权使用 sandbox.write_file。"""
        assert registry.check_permission("sandbox.write_file", "builder")

    def test_builder_can_use_execute_command(self) -> None:
        """builder 有权使用 sandbox.execute_command。"""
        assert registry.check_permission("sandbox.execute_command", "builder")

    def test_builder_can_use_read_file(self) -> None:
        """builder 有权使用 sandbox.read_file。"""
        assert registry.check_permission("sandbox.read_file", "builder")

    def test_builder_can_use_list_files(self) -> None:
        """builder 有权使用 sandbox.list_files。"""
        assert registry.check_permission("sandbox.list_files", "builder")

    def test_reviewer_can_use_read_file(self) -> None:
        """reviewer 有权使用 sandbox.read_file。"""
        assert registry.check_permission("sandbox.read_file", "reviewer")

    def test_reviewer_can_use_list_files(self) -> None:
        """reviewer 有权使用 sandbox.list_files。"""
        assert registry.check_permission("sandbox.list_files", "reviewer")

    def test_reviewer_cannot_use_write_file(self) -> None:
        """reviewer 无权使用 sandbox.write_file。"""
        assert not registry.check_permission("sandbox.write_file", "reviewer")

    def test_reviewer_cannot_use_execute_command(self) -> None:
        """reviewer 无权使用 sandbox.execute_command。"""
        assert not registry.check_permission("sandbox.execute_command", "reviewer")


class TestWriteReadRoundTrip:
    """写入后读取往返测试。"""

    def test_write_then_read(self, tmp_path: Path) -> None:
        """写入文件后能读取相同内容。"""
        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            sandbox_write_file("roundtrip.py", "x = 42")
            content = sandbox_read_file("roundtrip.py")

        assert content == "x = 42"

    def test_write_then_list(self, tmp_path: Path) -> None:
        """写入文件后能列出。"""
        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            sandbox_write_file("app.py", "print('hello')")
            files = sandbox_list_files()

        assert "app.py" in files
