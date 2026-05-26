"""
第一批工具实现的单元测试。

覆盖 math.add、docs.read、trace.write_event、memory.search
四个工具的 happy path、error path 和集成验证。
"""

import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.tools.base import ToolError
from app.tools.registry import ToolRegistry, registry


# ---- Fixtures ----


@pytest.fixture
def fresh_registry() -> ToolRegistry:
    """
    创建空的 ToolRegistry 实例，手动注册所有 4 个工具。

    避免使用全局 registry 单例，确保测试间状态隔离。

    返回：
        ToolRegistry: 包含全部 4 个工具的注册表。
    """
    reg = ToolRegistry()

    # 手动导入工具函数和 schema，避免触发全局 registry 的注册
    from app.tools.math_tools import MathAddInput, math_add
    from app.tools.docs_tools import DocsReadInput, docs_read
    from app.tools.trace_tools import TraceWriteEventInput, trace_write_event
    from app.tools.memory_tools import MemorySearchInput, memory_search

    from app.tools.base import ToolDefinition

    reg.register(ToolDefinition(
        name="math.add",
        description="计算两个数字的和",
        input_schema=MathAddInput,
        tool_fn=math_add,
        allowed_callers={"all"},
        timeout_ms=5000,
    ))
    reg.register(ToolDefinition(
        name="docs.read",
        description="读取文档",
        input_schema=DocsReadInput,
        tool_fn=docs_read,
        allowed_callers={"research", "planner", "reviewer", "react_agent"},
        timeout_ms=10000,
    ))
    reg.register(ToolDefinition(
        name="trace.write_event",
        description="写入追踪事件",
        input_schema=TraceWriteEventInput,
        tool_fn=trace_write_event,
        allowed_callers={"system", "react_agent"},
        timeout_ms=5000,
    ))
    reg.register(ToolDefinition(
        name="memory.search",
        description="搜索相关记忆",
        input_schema=MemorySearchInput,
        tool_fn=memory_search,
        allowed_callers={"supervisor", "research", "react_agent"},
        timeout_ms=5000,
    ))

    # P4 Builder sandbox stub 工具
    from app.tools.sandbox_tools import (
        SandboxWriteFileInput,
        SandboxExecuteCommandInput,
        sandbox_write_file,
        sandbox_execute_command,
    )

    reg.register(ToolDefinition(
        name="sandbox.write_file",
        description="写文件（stub）",
        input_schema=SandboxWriteFileInput,
        tool_fn=sandbox_write_file,
        allowed_callers={"builder"},
        timeout_ms=5000,
    ))
    reg.register(ToolDefinition(
        name="sandbox.execute_command",
        description="执行命令（stub）",
        input_schema=SandboxExecuteCommandInput,
        tool_fn=sandbox_execute_command,
        allowed_callers={"builder"},
        timeout_ms=5000,
    ))

    return reg


@pytest.fixture
def docs_base_dir(tmp_path: Path) -> Path:
    """
    创建临时 docs 目录和测试文件，并 patch docs_tools 的基准目录。

    通过 patch 替换 docs_tools 模块中的 _DOCS_BASE_DIR，
    使 docs.read 在测试中使用临时目录而非真实 docs/。

    参数：
        tmp_path: pytest 提供的临时目录 fixture。

    返回：
        Path: 临时 docs 目录路径。
    """
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    # 创建测试用文件
    (docs_dir / "intro.md").write_text("# 简介\n\n这是测试文档内容。", encoding="utf-8")
    (docs_dir / "sub").mkdir()
    (docs_dir / "sub" / "nested.md").write_text("嵌套文档", encoding="utf-8")
    return docs_dir


# ---- math.add 测试 ----


class TestMathAdd:
    """加法工具测试。"""

    def test_add_integers(self, fresh_registry: ToolRegistry) -> None:
        """
        两个整数相加返回正确的字符串结果。

        验证 23 + 19 = "42"。
        """
        result = fresh_registry.execute_tool(
            "math.add", "react_agent", {"a": 23, "b": 19}
        )
        assert result == "42"

    def test_add_floats(self, fresh_registry: ToolRegistry) -> None:
        """
        两个浮点数相加返回正确结果。

        验证浮点运算的精度和格式化。
        """
        result = fresh_registry.execute_tool(
            "math.add", "react_agent", {"a": 1.5, "b": 2.5}
        )
        assert result == "4"

    def test_add_negative_numbers(self, fresh_registry: ToolRegistry) -> None:
        """
        负数相加返回正确结果。
        """
        result = fresh_registry.execute_tool(
            "math.add", "react_agent", {"a": -5, "b": 3}
        )
        assert result == "-2"

    def test_add_all_callers_allowed(self, fresh_registry: ToolRegistry) -> None:
        """
        math.add 的 allowed_callers={"all"}，任意 caller 都有权限。
        """
        result = fresh_registry.execute_tool(
            "math.add", "unknown_caller", {"a": 1, "b": 1}
        )
        assert result == "2"


# ---- docs.read 测试 ----


class TestDocsRead:
    """文档读取工具测试。"""

    def test_read_existing_file(
        self,
        fresh_registry: ToolRegistry,
        docs_base_dir: Path,
    ) -> None:
        """
        读取存在的文件返回正确内容。

        使用临时 docs 目录，patch _DOCS_BASE_DIR。
        """
        with patch("app.tools.docs_tools._DOCS_BASE_DIR", docs_base_dir):
            result = fresh_registry.execute_tool(
                "docs.read", "react_agent", {"file_path": "intro.md"}
            )
        assert "这是测试文档内容" in result
        assert "# 简介" in result

    def test_read_nested_file(
        self,
        fresh_registry: ToolRegistry,
        docs_base_dir: Path,
    ) -> None:
        """
        读取子目录中的文件。
        """
        with patch("app.tools.docs_tools._DOCS_BASE_DIR", docs_base_dir):
            result = fresh_registry.execute_tool(
                "docs.read", "react_agent", {"file_path": "sub/nested.md"}
            )
        assert result == "嵌套文档"

    def test_read_nonexistent_file(
        self,
        fresh_registry: ToolRegistry,
        docs_base_dir: Path,
    ) -> None:
        """
        读取不存在的文件返回 INTERNAL_ERROR（FileNotFoundError 被捕获）。
        """
        with patch("app.tools.docs_tools._DOCS_BASE_DIR", docs_base_dir):
            result = fresh_registry.execute_tool(
                "docs.read", "react_agent", {"file_path": "nonexistent.md"}
            )
        assert isinstance(result, ToolError)
        assert result.error_code == "INTERNAL_ERROR"
        assert result.tool_name == "docs.read"
        assert "不存在" in result.message

    def test_path_traversal_rejected(
        self,
        fresh_registry: ToolRegistry,
        docs_base_dir: Path,
    ) -> None:
        """
        包含 ".." 的路径被拒绝，返回 INTERNAL_ERROR（ValueError 被捕获）。
        """
        with patch("app.tools.docs_tools._DOCS_BASE_DIR", docs_base_dir):
            result = fresh_registry.execute_tool(
                "docs.read", "react_agent", {"file_path": "../../../etc/passwd"}
            )
        assert isinstance(result, ToolError)
        assert result.error_code == "INTERNAL_ERROR"
        assert result.tool_name == "docs.read"
        assert ".." in result.message

    def test_unauthorized_caller_denied(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        未授权的 caller 被拒绝。
        """
        result = fresh_registry.execute_tool(
            "docs.read", "unknown_agent", {"file_path": "intro.md"}
        )
        assert isinstance(result, ToolError)
        assert result.error_code == "PERMISSION_DENIED"


# ---- trace.write_event 测试 ----


class TestTraceWriteEvent:
    """追踪事件写入工具测试。"""

    def test_write_event_returns_confirmation(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        写入事件返回确认字符串 "event written"。
        """
        result = fresh_registry.execute_tool(
            "trace.write_event", "system", {"event_type": "test", "data": {}}
        )
        assert result == "event written"

    def test_write_event_with_data(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        带附加数据写入事件仍返回确认。
        """
        result = fresh_registry.execute_tool(
            "trace.write_event",
            "react_agent",
            {"event_type": "decision", "data": {"step": 1}},
        )
        assert result == "event written"

    def test_unauthorized_caller_denied(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        未授权的 caller 被拒绝。
        """
        result = fresh_registry.execute_tool(
            "trace.write_event", "research", {"event_type": "test", "data": {}}
        )
        assert isinstance(result, ToolError)
        assert result.error_code == "PERMISSION_DENIED"

    def test_missing_required_field(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        缺少必填字段 event_type 返回校验错误。
        """
        result = fresh_registry.execute_tool(
            "trace.write_event", "system", {"data": {}}
        )
        assert isinstance(result, ToolError)
        assert result.error_code == "TOOL_VALIDATION_ERROR"


# ---- memory.search 测试 ----


class TestMemorySearchStub:
    """记忆搜索工具测试（mock embedding 和检索服务）。"""

    def test_search_returns_results(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        搜索返回 JSON 格式的记忆结果。
        """
        # 构建模拟的检索结果（MemorySearchResult 结构）
        mock_memory_item = MagicMock()
        mock_memory_item.content = "用户偏好中文注释"
        mock_memory_item.memory_type.value = "user_preference"
        mock_memory_item.importance = 8
        mock_result = MagicMock()
        mock_result.memory_item = mock_memory_item
        mock_result.similarity = 0.88

        mock_session = MagicMock()

        with patch("app.memory.embedding.embedding_service") as mock_emb, \
             patch("app.memory.retrieval.memory_retrieval_service") as mock_ret, \
             patch("app.tools.sandbox_tools._current_session") as mock_ctx:
            mock_emb.embed_text.return_value = [0.1] * 1536
            mock_ret.search.return_value = [mock_result]
            mock_ctx.get.return_value = mock_session

            result = fresh_registry.execute_tool(
                "memory.search", "react_agent", {"query": "test"}
            )
            parsed = json.loads(result)
            assert len(parsed) == 1
            assert "中文注释" in parsed[0]["content"]

    def test_search_no_session_returns_empty(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        无 DB session 时返回空结果。
        """
        with patch("app.tools.sandbox_tools._current_session") as mock_ctx:
            mock_ctx.get.return_value = None

            result = fresh_registry.execute_tool(
                "memory.search", "research", {"query": "LangGraph 教程"}
            )
            parsed = json.loads(result)
            assert parsed == []

    def test_search_embedding_failure_returns_empty(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        Embedding 服务失败时返回空结果（best-effort）。
        """
        with patch("app.memory.embedding.embedding_service") as mock_emb, \
             patch("app.tools.sandbox_tools._current_session") as mock_ctx:
            mock_emb.embed_text.side_effect = RuntimeError("API error")
            mock_ctx.get.return_value = MagicMock()

            result = fresh_registry.execute_tool(
                "memory.search", "supervisor", {"query": "test", "top_k": 5}
            )
            parsed = json.loads(result)
            assert parsed == []

    def test_unauthorized_caller_denied(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        未授权的 caller 被拒绝。
        """
        result = fresh_registry.execute_tool(
            "memory.search", "planner", {"query": "test"}
        )
        assert isinstance(result, ToolError)
        assert result.error_code == "PERMISSION_DENIED"


# ---- 集成测试：注册表完整性 ----


class TestRegistryIntegration:
    """工具注册表集成验证。"""

    def test_all_tools_registered_in_global_registry(self) -> None:
        """
        全局 registry 中应包含全部 6 个工具。

        验证模块导入时自动注册机制工作正常。
        """
        # 全局 registry 在 __init__.py 导入时已完成注册
        assert registry.get("math.add") is not None
        assert registry.get("docs.read") is not None
        assert registry.get("trace.write_event") is not None
        assert registry.get("memory.search") is not None
        assert registry.get("sandbox.write_file") is not None
        assert registry.get("sandbox.execute_command") is not None

    def test_tool_definitions_have_correct_metadata(self) -> None:
        """
        验证每个工具的元数据（allowed_callers、timeout_ms）正确。
        """
        math_tool = registry.get("math.add")
        assert "all" in math_tool.allowed_callers
        assert math_tool.timeout_ms == 5000

        docs_tool = registry.get("docs.read")
        assert "react_agent" in docs_tool.allowed_callers
        assert docs_tool.timeout_ms == 10000

        trace_tool = registry.get("trace.write_event")
        assert trace_tool.allowed_callers == {"system", "react_agent"}
        assert trace_tool.timeout_ms == 5000

        memory_tool = registry.get("memory.search")
        assert {"supervisor", "research", "react_agent"}.issubset(memory_tool.allowed_callers)
        assert memory_tool.timeout_ms == 10000

    def test_langchain_tools_conversion(self) -> None:
        """
        全局 registry 的 all_langchain_tools() 返回包含所有已注册工具的 StructuredTool。
        """
        lc_tools = registry.all_langchain_tools()
        tool_names = [t.name for t in lc_tools]
        assert "math.add" in tool_names
        assert "docs.read" in tool_names
        assert "trace.write_event" in tool_names
        assert "memory.search" in tool_names
        assert "memory.write_proposal" in tool_names
        assert "sandbox.write_file" in tool_names
        assert "sandbox.execute_command" in tool_names


# ---- sandbox.write_file 和 sandbox.execute_command 测试 ----


class TestSandboxWriteFile:
    """Builder 写文件工具测试。"""

    def test_write_file_returns_success_message(
        self, fresh_registry: ToolRegistry, tmp_path
    ) -> None:
        """
        写文件返回包含路径的成功消息。
        """
        from app.tools.sandbox_tools import set_run_id, _current_run_id
        import uuid as _uuid

        test_id = str(_uuid.uuid4())
        set_run_id(test_id)

        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = fresh_registry.execute_tool(
                "sandbox.write_file",
                "builder",
                {"file_path": "test.py", "content": "print('hi')"},
            )
        _current_run_id.set("")
        assert "file written: test.py" in result

    def test_write_file_with_different_path(
        self, fresh_registry: ToolRegistry, tmp_path
    ) -> None:
        """
        不同文件路径返回对应的消息。
        """
        from app.tools.sandbox_tools import set_run_id, _current_run_id
        import uuid as _uuid

        test_id = str(_uuid.uuid4())
        set_run_id(test_id)

        mock_executor = MagicMock()
        mock_executor.get_workspace_path.return_value = tmp_path

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = fresh_registry.execute_tool(
                "sandbox.write_file",
                "builder",
                {"file_path": "src/main.py", "content": "def main(): pass"},
            )
        _current_run_id.set("")
        assert "file written: src/main.py" in result

    def test_unauthorized_caller_denied(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        非 builder caller 被拒绝。
        """
        result = fresh_registry.execute_tool(
            "sandbox.write_file",
            "research",
            {"file_path": "test.py", "content": "test"},
        )
        assert isinstance(result, ToolError)
        assert result.error_code == "PERMISSION_DENIED"


class TestSandboxExecuteCommand:
    """Builder 命令执行工具测试。"""

    def test_execute_command_returns_success(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        执行命令返回成功结果，包含退出码。
        """
        from app.tools.sandbox_tools import set_run_id, _current_run_id
        import uuid as _uuid

        test_id = str(_uuid.uuid4())
        set_run_id(test_id)

        mock_executor = MagicMock()
        mock_result = MagicMock()
        mock_result.exit_code = 0
        mock_result.stdout = "ok\n"
        mock_result.stderr = ""
        mock_executor.execute.return_value = mock_result

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = fresh_registry.execute_tool(
                "sandbox.execute_command",
                "builder",
                {"program": "python", "args": ["-m", "pytest"]},
            )
        _current_run_id.set("")
        assert "exit_code: 0" in result

    def test_execute_command_no_args(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        无参数执行返回程序名。
        """
        from app.tools.sandbox_tools import set_run_id, _current_run_id
        import uuid as _uuid

        test_id = str(_uuid.uuid4())
        set_run_id(test_id)

        mock_executor = MagicMock()
        mock_result = MagicMock()
        mock_result.exit_code = 0
        mock_result.stdout = "[sandbox stub] executed: ls\n"
        mock_result.stderr = ""
        mock_executor.execute.return_value = mock_result

        with patch("app.tools.sandbox_tools._get_executor", return_value=mock_executor):
            result = fresh_registry.execute_tool(
                "sandbox.execute_command",
                "builder",
                {"program": "ls"},
            )
        _current_run_id.set("")
        assert "exit_code: 0" in result

    def test_unauthorized_caller_denied(
        self, fresh_registry: ToolRegistry
    ) -> None:
        """
        非 builder caller 被拒绝。
        """
        result = fresh_registry.execute_tool(
            "sandbox.execute_command",
            "react_agent",
            {"program": "python", "args": ["test.py"]},
        )
        assert isinstance(result, ToolError)
        assert result.error_code == "PERMISSION_DENIED"

    def test_sandbox_tools_registered_in_global_registry(self) -> None:
        """
        全局 registry 包含 sandbox 工具。
        """
        assert registry.get("sandbox.write_file") is not None
        assert registry.get("sandbox.execute_command") is not None
        assert registry.get("sandbox.write_file").allowed_callers == {"builder"}
        assert registry.get("sandbox.execute_command").allowed_callers == {"builder"}
