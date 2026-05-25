"""
工具注册基础类型定义。

定义 ToolDefinition（工具声明）和 ToolError（结构化错误返回），
作为 Tool Registry 的核心数据结构。
"""

from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import BaseModel


@dataclass
class ToolDefinition:
    """
    声明式工具定义。

    封装 LangChain StructuredTool 和自定义元数据（ACL 权限、超时控制），
    供 ToolRegistry 注册和管理。

    属性：
        name: 工具唯一标识，如 "math.add"、"docs.read"。
        description: 工具功能描述，传递给 LLM 用于工具选择。
        input_schema: Pydantic BaseModel 子类，定义工具输入参数的结构和校验规则。
        tool_fn: 实际执行的工具函数，接收 input_schema 定义的参数。
        allowed_callers: 允许调用此工具的 caller 集合。
            使用 {"all"} 表示所有 caller 均可调用。
        timeout_ms: 工具执行超时时间（毫秒），超时返回 TIMEOUT 错误。
    """

    name: str
    description: str
    input_schema: type[BaseModel]
    tool_fn: Callable[..., Any]
    allowed_callers: set[str] = field(default_factory=lambda: {"all"})
    timeout_ms: int = 5000


@dataclass
class ToolError:
    """
    工具执行结构化错误返回。

    统一工具执行过程中的错误格式，包含错误码、描述信息和工具标识，
    使调用方能够根据 error_code 进行程序化处理。

    属性：
        error_code: 错误分类码，取值范围：
            - PERMISSION_DENIED: 调用方无权限
            - TOOL_VALIDATION_ERROR: 输入参数校验失败
            - TIMEOUT: 执行超时
            - INTERNAL_ERROR: 工具内部异常
        message: 人类可读的错误描述。
        tool_name: 出错工具的唯一标识。
    """

    error_code: str
    message: str
    tool_name: str
