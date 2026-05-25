"""
工具模块：数学运算工具。

提供基础的数学运算能力，当前包含加法工具。
作为 LLM 工具调用中最简单、最可靠的验证工具，
用于快速验证 Tool Registry 的注册、校验和执行链路。
"""

from pydantic import BaseModel, Field

from app.tools.base import ToolDefinition
from app.tools.registry import registry


class MathAddInput(BaseModel):
    """
    加法工具输入参数。

    属性：
        a: 第一个加数。
        b: 第二个加数。
    """

    a: float = Field(..., description="第一个加数")
    b: float = Field(..., description="第二个加数")


def math_add(a: float, b: float) -> str:
    """
    功能：
        计算两个浮点数之和，返回字符串形式的结果。

    参数：
        a (float): 第一个加数。
        b (float): 第二个加数。

    返回：
        str: 两数之和的字符串表示。

    示例：
        >>> math_add(23, 19)
        '42'
        >>> math_add(1.5, 2.5)
        '4.0'
    """
    # 转为 float 确保统一数值运算，再格式化去掉多余的 .0 后缀
    result = a + b
    if result == int(result):
        return str(int(result))
    return str(result)


# 注册到 Registry：允许所有调用方使用，超时 5 秒
registry.register(
    ToolDefinition(
        name="math.add",
        description="计算两个数字的和。输入两个浮点数 a 和 b，返回它们的和。",
        input_schema=MathAddInput,
        tool_fn=math_add,
        allowed_callers={"all"},
        timeout_ms=5000,
    )
)
