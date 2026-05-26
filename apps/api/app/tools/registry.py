"""
声明式工具注册表。

提供工具的注册、查询、ACL 权限校验、Pydantic schema 验证、
超时执行和结构化错误返回等核心能力。
"""

import contextvars
import logging
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Any

from langchain_core.tools import StructuredTool

from app.tools.base import ToolDefinition, ToolError

logger = logging.getLogger(__name__)


class ToolRegistry:
    """
    工具注册表。

    维护工具名到 ToolDefinition 的映射，提供注册、查询、
    ACL 权限检查、Pydantic schema 校验和带超时的执行包装。
    设计为单例使用（通过模块级 registry 实例导出）。
    """

    def __init__(self) -> None:
        """
        初始化工具注册表。

        创建空的工具字典和线程池执行器（用于超时控制）。
        """
        # 使用有序字典保证 all_langchain_tools 的返回顺序与注册顺序一致
        self._tools: dict[str, ToolDefinition] = {}
        # 线程池用于工具超时执行，复用线程避免频繁创建销毁
        self._executor = ThreadPoolExecutor(max_workers=4)

    def register(self, tool_def: ToolDefinition) -> None:
        """
        注册工具到注册表。

        如果同名工具已存在，发出警告并覆盖注册（支持热更新场景）。

        参数：
            tool_def: 工具定义对象。

        异常：
            TypeError: tool_def 类型不正确时。

        示例：
            >>> registry.register(ToolDefinition(
            ...     name="math.add",
            ...     description="两数相加",
            ...     input_schema=MathAddInput,
            ...     tool_fn=add_fn,
            ...     allowed_callers={"all"},
            ...     timeout_ms=5000,
            ... ))
        """
        if not isinstance(tool_def, ToolDefinition):
            raise TypeError(
                f"tool_def 必须是 ToolDefinition 类型，收到 {type(tool_def).__name__}"
            )

        if tool_def.name in self._tools:
            logger.warning(
                "工具 %s 已注册，将覆盖原有定义", tool_def.name
            )

        self._tools[tool_def.name] = tool_def
        logger.info("工具已注册: %s (allowed_callers=%s, timeout=%dms)",
                     tool_def.name, tool_def.allowed_callers, tool_def.timeout_ms)

    def get(self, name: str) -> ToolDefinition:
        """
        根据名称获取工具定义。

        参数：
            name: 工具唯一标识。

        返回：
            ToolDefinition: 对应的工具定义对象。

        异常：
            KeyError: 工具未注册时抛出。

        示例：
            >>> tool_def = registry.get("math.add")
            >>> tool_def.name
            'math.add'
        """
        if name not in self._tools:
            raise KeyError(f"工具未注册: {name}")
        return self._tools[name]

    def check_permission(self, tool_name: str, caller: str) -> bool:
        """
        检查调用方是否有权限使用指定工具。

        ACL 规则：
        - 如果工具的 allowed_callers 包含 "all"，则任何 caller 都有权限。
        - 否则 caller 必须在 allowed_callers 集合中。

        参数：
            tool_name: 工具唯一标识。
            caller: 调用方标识，如 "react_agent"、"research"。

        返回：
            bool: True 表示有权限，False 表示无权限或工具不存在。

        示例：
            >>> registry.check_permission("math.add", "react_agent")
            True
            >>> registry.check_permission("trace.write_event", "research")
            False
        """
        try:
            tool_def = self._tools[tool_name]
        except KeyError:
            # 工具不存在视为无权限，避免泄露工具是否存在的信息
            return False

        # "all" 是通配符，允许所有调用方
        if "all" in tool_def.allowed_callers:
            return True

        return caller in tool_def.allowed_callers

    def all_langchain_tools(self) -> list[StructuredTool]:
        """
        获取所有已注册工具的 LangChain StructuredTool 列表。

        将 ToolDefinition 转换为 LangChain StructuredTool，
        用于 bind_tools() 绑定到 LLM。

        返回：
            list[StructuredTool]: LangChain 结构化工具列表。

        示例：
            >>> tools = registry.all_langchain_tools()
            >>> llm.bind_tools(tools)
        """
        result: list[StructuredTool] = []
        for tool_def in self._tools.values():
            # 从 ToolDefinition 构建 StructuredTool，复用已有的 schema 和函数
            lc_tool = StructuredTool.from_function(
                func=tool_def.tool_fn,
                name=tool_def.name,
                description=tool_def.description,
                args_schema=tool_def.input_schema,
            )
            result.append(lc_tool)
        return result

    def get_tools_for_caller(self, caller: str) -> list[StructuredTool]:
        """
        按 ACL 权限过滤并返回指定调用方可用的工具列表。

        遍历所有注册工具，返回 allowed_callers 包含 caller 或 "all"
        的 StructuredTool 列表，用于 bind_tools() 时限制子 Agent 可见工具。

        参数：
            caller: 调用方标识，如 "research"、"builder"、"supervisor"。

        返回：
            list[StructuredTool]: 该调用方有权限使用的 LangChain 工具列表。

        示例：
            >>> tools = registry.get_tools_for_caller("research")
            >>> [t.name for t in tools]
            ['docs.read', 'memory.search_stub', 'math.add']
        """
        result: list[StructuredTool] = []
        for tool_def in self._tools.values():
            # 匹配 ACL：caller 在 allowed_callers 中，或 allowed_callers 包含 "all"
            if caller in tool_def.allowed_callers or "all" in tool_def.allowed_callers:
                lc_tool = StructuredTool.from_function(
                    func=tool_def.tool_fn,
                    name=tool_def.name,
                    description=tool_def.description,
                    args_schema=tool_def.input_schema,
                )
                result.append(lc_tool)
        return result

    def execute_tool(
        self,
        tool_name: str,
        caller: str,
        input_dict: dict[str, Any],
    ) -> Any:
        """
        执行工具调用，包含完整的 ACL、校验、超时和错误处理流程。

        执行顺序：
        1. ACL 权限检查 —— 未授权返回 PERMISSION_DENIED
        2. Pydantic schema 校验 —— 校验失败返回 TOOL_VALIDATION_ERROR
        3. 带超时的工具执行 —— 超时返回 TIMEOUT
        4. 异常捕获 —— 任何内部错误返回 INTERNAL_ERROR
        5. 正常返回工具函数的结果

        参数：
            tool_name: 工具唯一标识。
            caller: 调用方标识。
            input_dict: 工具输入参数字典。

        返回：
            Any: 工具执行结果（成功时）或 ToolError（失败时）。

        示例：
            >>> result = registry.execute_tool("math.add", "react_agent", {"a": 1, "b": 2})
            >>> print(result)
            '3'
        """
        # 第一步：ACL 权限检查
        if not self.check_permission(tool_name, caller):
            logger.warning(
                "工具调用权限拒绝: tool=%s, caller=%s", tool_name, caller
            )
            return ToolError(
                error_code="PERMISSION_DENIED",
                message=f"调用方 '{caller}' 无权使用工具 '{tool_name}'",
                tool_name=tool_name,
            )

        # 获取工具定义（check_permission 已确认工具存在）
        tool_def = self._tools[tool_name]

        # 第二步：Pydantic schema 校验
        try:
            validated = tool_def.input_schema(**input_dict)
        except Exception as exc:
            # 捕获 ValidationError 及其他构造异常，统一返回校验错误
            logger.warning(
                "工具输入校验失败: tool=%s, error=%s", tool_name, exc
            )
            return ToolError(
                error_code="TOOL_VALIDATION_ERROR",
                message=f"工具 '{tool_name}' 输入参数校验失败: {exc}",
                tool_name=tool_name,
            )

        # 第三步：带超时的工具执行
        try:
            # 将校验后的参数传递给工具函数
            # Python 3.11 的 ThreadPoolExecutor 不自动传播 contextvars，
            # 需要手动 copy_context().run 确保 ContextVar 可见
            ctx = contextvars.copy_context()
            future = self._executor.submit(
                ctx.run, tool_def.tool_fn, **validated.model_dump()
            )
            timeout_seconds = tool_def.timeout_ms / 1000.0
            result = future.result(timeout=timeout_seconds)
            return result
        except FuturesTimeoutError:
            logger.error(
                "工具执行超时: tool=%s, timeout=%dms",
                tool_name, tool_def.timeout_ms,
            )
            return ToolError(
                error_code="TIMEOUT",
                message=f"工具 '{tool_name}' 执行超时 ({tool_def.timeout_ms}ms)",
                tool_name=tool_name,
            )
        except Exception as exc:
            # 捕获工具内部异常，返回结构化错误，不向上传播
            logger.error(
                "工具内部异常: tool=%s, error=%s", tool_name, exc, exc_info=True
            )
            return ToolError(
                error_code="INTERNAL_ERROR",
                message=f"工具 '{tool_name}' 执行内部错误: {exc}",
                tool_name=tool_name,
            )


# 全局单例，供工具模块注册和图节点查询
registry = ToolRegistry()
