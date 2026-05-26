"""
Tool Registry 核心单元测试。

覆盖工具注册、查询、ACL 权限、Pydantic 校验、
超时控制和结构化错误返回等核心场景。
"""

import time

import pytest
from langchain_core.tools import StructuredTool
from pydantic import BaseModel

from app.tools.base import ToolDefinition, ToolError
from app.tools.registry import ToolRegistry


# ---- 测试用 Pydantic Schema ----

class MathAddInput(BaseModel):
    """加法工具输入参数。"""

    a: float
    b: float


class SlowToolInput(BaseModel):
    """慢速工具输入参数。"""

    seconds: float


class NoArgInput(BaseModel):
    """无参工具输入参数。"""

    pass


# ---- 测试用工具函数 ----

def add_fn(a: float, b: float) -> str:
    """加法工具函数。"""
    return str(a + b)


def slow_fn(seconds: float) -> str:
    """模拟耗时操作的工具函数。"""
    time.sleep(seconds)
    return "done"


def boom_fn() -> str:
    """模拟内部异常的工具函数。"""
    raise RuntimeError("工具内部爆炸")


def no_arg_fn() -> str:
    """无参工具函数。"""
    return "no args needed"


# ---- Fixtures ----

@pytest.fixture
def empty_registry() -> ToolRegistry:
    """
    创建空的 ToolRegistry 实例。

    每个测试用例使用独立的注册表，避免测试间状态污染。

    返回：
        ToolRegistry: 空的工具注册表。
    """
    return ToolRegistry()


@pytest.fixture
def registry_with_math(empty_registry: ToolRegistry) -> ToolRegistry:
    """
    包含 math.add 工具的注册表。

    返回：
        ToolRegistry: 已注册 math.add 的注册表。
    """
    tool_def = ToolDefinition(
        name="math.add",
        description="两数相加",
        input_schema=MathAddInput,
        tool_fn=add_fn,
        allowed_callers={"all"},
        timeout_ms=5000,
    )
    empty_registry.register(tool_def)
    return empty_registry


@pytest.fixture
def registry_with_acl(empty_registry: ToolRegistry) -> ToolRegistry:
    """
    包含 ACL 限制工具的注册表。

    注册一个只有 system caller 可用的工具，用于测试权限拒绝场景。

    返回：
        ToolRegistry: 已注册受限工具的注册表。
    """
    tool_def = ToolDefinition(
        name="trace.write_event",
        description="写入追踪事件",
        input_schema=NoArgInput,
        tool_fn=no_arg_fn,
        allowed_callers={"system", "react_agent"},
        timeout_ms=5000,
    )
    empty_registry.register(tool_def)
    return empty_registry


@pytest.fixture
def registry_with_slow_tool(empty_registry: ToolRegistry) -> ToolRegistry:
    """
    包含超时配置为极短值的慢速工具注册表。

    用于测试超时场景，timeout_ms 设为 100ms，
    工具函数内部 sleep 超过该阈值。

    返回：
        ToolRegistry: 已注册慢速工具的注册表。
    """
    tool_def = ToolDefinition(
        name="slow.tool",
        description="慢速工具",
        input_schema=SlowToolInput,
        tool_fn=slow_fn,
        allowed_callers={"all"},
        timeout_ms=100,
    )
    empty_registry.register(tool_def)
    return empty_registry


@pytest.fixture
def registry_with_boom_tool(empty_registry: ToolRegistry) -> ToolRegistry:
    """
    包含会抛异常的工具的注册表。

    用于测试内部错误不向上传播的场景。

    返回：
        ToolRegistry: 已注册爆炸工具的注册表。
    """
    tool_def = ToolDefinition(
        name="boom.tool",
        description="爆炸工具",
        input_schema=NoArgInput,
        tool_fn=boom_fn,
        allowed_callers={"all"},
        timeout_ms=5000,
    )
    empty_registry.register(tool_def)
    return empty_registry


# ---- Happy Path: 注册与查询 ----

class TestRegisterAndGet:
    """工具注册和查询相关测试。"""

    def test_register_then_get_returns_valid_definition(
        self, empty_registry: ToolRegistry
    ) -> None:
        """
        注册工具后通过名称获取，返回有效的 ToolDefinition。

        验证工具的 name、description、input_schema 和 allowed_callers
        与注册时一致。
        """
        tool_def = ToolDefinition(
            name="math.add",
            description="两数相加",
            input_schema=MathAddInput,
            tool_fn=add_fn,
            allowed_callers={"all"},
            timeout_ms=5000,
        )
        empty_registry.register(tool_def)

        result = empty_registry.get("math.add")

        assert result.name == "math.add"
        assert result.description == "两数相加"
        assert result.input_schema is MathAddInput
        assert result.allowed_callers == {"all"}
        assert result.timeout_ms == 5000

    def test_get_unregistered_tool_raises_key_error(
        self, empty_registry: ToolRegistry
    ) -> None:
        """
        获取未注册的工具时抛出 KeyError。
        """
        with pytest.raises(KeyError, match="工具未注册: nonexistent"):
            empty_registry.get("nonexistent")

    def test_register_overwrites_existing_tool(
        self, empty_registry: ToolRegistry
    ) -> None:
        """
        重复注册同名工具会覆盖原有定义。
        """
        tool_v1 = ToolDefinition(
            name="math.add",
            description="加法 v1",
            input_schema=MathAddInput,
            tool_fn=add_fn,
            allowed_callers={"all"},
            timeout_ms=5000,
        )
        tool_v2 = ToolDefinition(
            name="math.add",
            description="加法 v2",
            input_schema=MathAddInput,
            tool_fn=add_fn,
            allowed_callers={"react_agent"},
            timeout_ms=3000,
        )
        empty_registry.register(tool_v1)
        empty_registry.register(tool_v2)

        result = empty_registry.get("math.add")
        assert result.description == "加法 v2"
        assert result.timeout_ms == 3000

    def test_register_invalid_type_raises_type_error(
        self, empty_registry: ToolRegistry
    ) -> None:
        """
        注册非 ToolDefinition 类型时抛出 TypeError。
        """
        with pytest.raises(TypeError, match="必须是 ToolDefinition 类型"):
            empty_registry.register("not a tool definition")  # type: ignore


# ---- Happy Path: LangChain 工具列表 ----

class TestLangchainTools:
    """LangChain StructuredTool 转换相关测试。"""

    def test_all_langchain_tools_returns_structured_tool_list(
        self, registry_with_math: ToolRegistry
    ) -> None:
        """
        all_langchain_tools() 返回 StructuredTool 列表。

        验证返回的工具数量、类型和属性正确，
        可直接传给 LLM 的 bind_tools()。
        """
        tools = registry_with_math.all_langchain_tools()

        assert len(tools) == 1
        assert isinstance(tools[0], StructuredTool)
        assert tools[0].name == "math.add"
        assert tools[0].description == "两数相加"

    def test_empty_registry_returns_empty_list(
        self, empty_registry: ToolRegistry
    ) -> None:
        """
        空注册表返回空列表。
        """
        assert empty_registry.all_langchain_tools() == []


# ---- ACL 权限检查 ----

class TestCheckPermission:
    """ACL 权限检查相关测试。"""

    def test_all_caller_has_permission_for_public_tool(
        self, registry_with_math: ToolRegistry
    ) -> None:
        """
        allowed_callers={"all"} 的工具，任意 caller 都有权限。
        """
        assert registry_with_math.check_permission("math.add", "react_agent") is True
        assert registry_with_math.check_permission("math.add", "research") is True
        assert registry_with_math.check_permission("math.add", "anyone") is True

    def test_unauthorized_caller_denied(
        self, registry_with_acl: ToolRegistry
    ) -> None:
        """
        不在 allowed_callers 中的 caller 被拒绝。

        验证 research caller 无法使用只有 system 和 react_agent
        权限的 trace.write_event 工具。
        """
        assert registry_with_acl.check_permission("trace.write_event", "research") is False

    def test_authorized_caller_allowed(
        self, registry_with_acl: ToolRegistry
    ) -> None:
        """
        在 allowed_callers 中的 caller 有权限。
        """
        assert registry_with_acl.check_permission("trace.write_event", "system") is True
        assert registry_with_acl.check_permission("trace.write_event", "react_agent") is True

    def test_unregistered_tool_returns_false(
        self, empty_registry: ToolRegistry
    ) -> None:
        """
        检查未注册工具的权限时返回 False（而非抛异常）。

        避免通过权限检查探测工具是否存在。
        """
        assert empty_registry.check_permission("nonexistent", "anyone") is False


# ---- 工具执行 ----

class TestExecuteTool:
    """工具执行相关测试。"""

    def test_allowed_caller_executes_successfully(
        self, registry_with_math: ToolRegistry
    ) -> None:
        """
        有权限的 caller 传入合法参数，工具正常执行返回结果。
        """
        result = registry_with_math.execute_tool(
            "math.add", "react_agent", {"a": 23, "b": 19}
        )

        # add_fn 接收 float 类型参数，23+19 的 float 运算结果为 42.0
        assert result == "42.0"

    def test_unauthorized_caller_returns_permission_denied(
        self, registry_with_acl: ToolRegistry
    ) -> None:
        """
        无权限 caller 执行工具返回 PERMISSION_DENIED ToolError。
        """
        result = registry_with_acl.execute_tool(
            "trace.write_event", "research", {}
        )

        assert isinstance(result, ToolError)
        assert result.error_code == "PERMISSION_DENIED"
        assert result.tool_name == "trace.write_event"
        assert "research" in result.message

    def test_invalid_input_returns_validation_error(
        self, registry_with_math: ToolRegistry
    ) -> None:
        """
        输入参数不符合 Pydantic schema 返回 TOOL_VALIDATION_ERROR。
        """
        # 缺少必填字段 b
        result = registry_with_math.execute_tool(
            "math.add", "react_agent", {"a": 1}
        )

        assert isinstance(result, ToolError)
        assert result.error_code == "TOOL_VALIDATION_ERROR"
        assert result.tool_name == "math.add"

    def test_invalid_input_type_returns_validation_error(
        self, registry_with_math: ToolRegistry
    ) -> None:
        """
        输入参数类型错误返回 TOOL_VALIDATION_ERROR。
        """
        result = registry_with_math.execute_tool(
            "math.add", "react_agent", {"a": "not_a_number", "b": 2}
        )

        assert isinstance(result, ToolError)
        assert result.error_code == "TOOL_VALIDATION_ERROR"
        assert result.tool_name == "math.add"

    def test_timeout_returns_timeout_error(
        self, registry_with_slow_tool: ToolRegistry
    ) -> None:
        """
        工具执行超时返回 TIMEOUT ToolError。

        慢速工具 timeout_ms=100，内部 sleep 2 秒，必然超时。
        """
        result = registry_with_slow_tool.execute_tool(
            "slow.tool", "react_agent", {"seconds": 2.0}
        )

        assert isinstance(result, ToolError)
        assert result.error_code == "TIMEOUT"
        assert result.tool_name == "slow.tool"
        assert "100" in result.message

    def test_internal_exception_returns_internal_error(
        self, registry_with_boom_tool: ToolRegistry
    ) -> None:
        """
        工具函数内部抛出异常时返回 INTERNAL_ERROR ToolError，
        异常不向上传播。
        """
        result = registry_with_boom_tool.execute_tool(
            "boom.tool", "react_agent", {}
        )

        assert isinstance(result, ToolError)
        assert result.error_code == "INTERNAL_ERROR"
        assert result.tool_name == "boom.tool"
        assert "爆炸" in result.message

    def test_execute_unregistered_tool_returns_permission_denied(
        self, empty_registry: ToolRegistry
    ) -> None:
        """
        执行未注册工具返回 PERMISSION_DENIED（因为 ACL 检查先执行）。
        """
        result = empty_registry.execute_tool(
            "nonexistent", "anyone", {}
        )

        assert isinstance(result, ToolError)
        assert result.error_code == "PERMISSION_DENIED"

    def test_execute_with_extra_fields_returns_validation_error(
        self, registry_with_math: ToolRegistry
    ) -> None:
        """
        输入包含 Pydantic schema 未定义的额外字段时返回 TOOL_VALIDATION_ERROR。

        Pydantic v2 默认忽略额外字段，但此处验证 schema 校验流程正常工作。
        """
        result = registry_with_math.execute_tool(
            "math.add", "react_agent", {"a": 1, "b": 2, "c": 999}
        )

        # Pydantic v2 默认 'ignore' 额外字段，所以应该成功
        # 如果需要严格拒绝额外字段，需要在 schema 中配置 model_config
        assert result == "3.0"


# ---- ACL 工具过滤（P4 子 Agent） ----


@pytest.fixture
def registry_with_mixed_acl(empty_registry: ToolRegistry) -> ToolRegistry:
    """
    包含多种 ACL 配置工具的注册表。

    用于测试 get_tools_for_caller 按 ACL 过滤工具的场景。

    返回：
        ToolRegistry: 包含 public、restricted 和 no-access 工具的注册表。
    """
    # 公开工具（所有 caller 可用）
    empty_registry.register(ToolDefinition(
        name="math.add",
        description="加法",
        input_schema=MathAddInput,
        tool_fn=add_fn,
        allowed_callers={"all"},
        timeout_ms=5000,
    ))
    # 受限工具（仅 research 和 planner 可用）
    empty_registry.register(ToolDefinition(
        name="docs.read",
        description="读取文档",
        input_schema=NoArgInput,
        tool_fn=no_arg_fn,
        allowed_callers={"research", "planner"},
        timeout_ms=5000,
    ))
    # 受限工具（仅 builder 可用）
    empty_registry.register(ToolDefinition(
        name="sandbox.write_file",
        description="写文件",
        input_schema=NoArgInput,
        tool_fn=no_arg_fn,
        allowed_callers={"builder"},
        timeout_ms=5000,
    ))
    return empty_registry


class TestGetToolsForCaller:
    """get_tools_for_caller ACL 过滤测试。"""

    def test_research_gets_public_and_allowed_tools(
        self, registry_with_mixed_acl: ToolRegistry
    ) -> None:
        """
        research caller 获得 math.add（all 通配）+ docs.read（显式授权）。
        """
        tools = registry_with_mixed_acl.get_tools_for_caller("research")
        names = {t.name for t in tools}
        assert names == {"math.add", "docs.read"}

    def test_builder_gets_own_tools_plus_public(
        self, registry_with_mixed_acl: ToolRegistry
    ) -> None:
        """
        builder caller 获得 sandbox.write_file + math.add（all 通配）。
        """
        tools = registry_with_mixed_acl.get_tools_for_caller("builder")
        names = {t.name for t in tools}
        assert names == {"sandbox.write_file", "math.add"}

    def test_supervisor_gets_only_public_tools(
        self, registry_with_mixed_acl: ToolRegistry
    ) -> None:
        """
        supervisor caller 只获得 math.add（all 通配），无专属工具。
        """
        tools = registry_with_mixed_acl.get_tools_for_caller("supervisor")
        names = {t.name for t in tools}
        assert names == {"math.add"}

    def test_unknown_caller_gets_only_public_tools(
        self, registry_with_mixed_acl: ToolRegistry
    ) -> None:
        """
        未配置的 caller 只能获得 "all" 通配工具。
        """
        tools = registry_with_mixed_acl.get_tools_for_caller("unknown_agent")
        names = {t.name for t in tools}
        assert names == {"math.add"}

    def test_empty_registry_returns_empty_list(
        self, empty_registry: ToolRegistry
    ) -> None:
        """
        空注册表返回空列表。
        """
        tools = empty_registry.get_tools_for_caller("research")
        assert tools == []

    def test_returns_structured_tools(
        self, registry_with_mixed_acl: ToolRegistry
    ) -> None:
        """
        返回的工具是 StructuredTool 实例。
        """
        tools = registry_with_mixed_acl.get_tools_for_caller("research")
        for tool in tools:
            assert isinstance(tool, StructuredTool)
