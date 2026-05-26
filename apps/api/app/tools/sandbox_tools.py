"""
Builder Agent 模拟 Sandbox 工具。

提供 sandbox.write_file 和 sandbox.execute_command 两个 stub 工具，
返回模拟成功结果。真实 Docker Sandbox 执行属于 P5，P4 只需接口签名一致。
"""

from pydantic import BaseModel, Field

from app.tools.base import ToolDefinition
from app.tools.registry import registry


class SandboxWriteFileInput(BaseModel):
    """
    写文件工具输入参数。

    属性：
        file_path: 目标文件路径。
        content: 要写入的文件内容。
    """

    file_path: str = Field(..., description="目标文件路径")
    content: str = Field(..., description="要写入的文件内容")


class SandboxExecuteCommandInput(BaseModel):
    """
    执行命令工具输入参数。

    属性：
        program: 要执行的程序名称。
        args: 命令行参数列表。
    """

    program: str = Field(..., description="要执行的程序名称")
    args: list[str] = Field(default_factory=list, description="命令行参数列表")


def sandbox_write_file(file_path: str, content: str) -> str:
    """
    功能：
        模拟写文件操作（P4 stub）。

    参数：
        file_path (str): 目标文件路径。
        content (str): 要写入的文件内容。

    返回：
        str: 模拟成功消息。

    示例：
        >>> sandbox_write_file("test.py", "print('hi')")
        "file written: test.py"
    """
    return f"file written: {file_path}"


def sandbox_execute_command(program: str, args: list[str]) -> str:
    """
    功能：
        模拟命令执行（P4 stub）。

    参数：
        program (str): 要执行的程序名称。
        args (list[str]): 命令行参数列表。

    返回：
        str: 模拟执行结果，包含命令和退出码。

    示例：
        >>> sandbox_execute_command("python", ["-m", "pytest"])
        "executed: python -m pytest\\nexit_code: 0"
    """
    args_str = " ".join(args) if args else ""
    cmd = f"{program} {args_str}".strip()
    return f"executed: {cmd}\nexit_code: 0"


# 注册到 Registry：仅 builder 可调用
registry.register(
    ToolDefinition(
        name="sandbox.write_file",
        description="将内容写入指定文件路径（模拟操作，P4 stub）。",
        input_schema=SandboxWriteFileInput,
        tool_fn=sandbox_write_file,
        allowed_callers={"builder"},
        timeout_ms=5000,
    )
)

registry.register(
    ToolDefinition(
        name="sandbox.execute_command",
        description="执行指定程序及参数（模拟操作，P4 stub）。",
        input_schema=SandboxExecuteCommandInput,
        tool_fn=sandbox_execute_command,
        allowed_callers={"builder"},
        timeout_ms=5000,
    )
)
