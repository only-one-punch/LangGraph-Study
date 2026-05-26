"""
工具注册模块。

导出全局 registry 单例和核心类型，供工具模块注册、
图节点查询和外部模块使用。
"""

from app.tools.base import ToolDefinition, ToolError
from app.tools.registry import ToolRegistry, registry

# 导入工具模块触发注册
# 每个工具模块在导入时调用 registry.register() 完成自注册
import app.tools.math_tools  # noqa: F401
import app.tools.docs_tools  # noqa: F401
import app.tools.trace_tools  # noqa: F401
import app.tools.memory_tools  # noqa: F401
import app.tools.sandbox_tools  # noqa: F401

__all__ = [
    "ToolDefinition",
    "ToolError",
    "ToolRegistry",
    "registry",
]
