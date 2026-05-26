"""
Builder Agent Sandbox 工具。

提供 sandbox.write_file、sandbox.execute_command、sandbox.read_file、
sandbox.list_files 四个工具。write_file 和 execute_command 仅 builder 可用，
read_file 和 list_files 对 builder 和 reviewer 开放。
"""

import contextvars
import logging
import os
import uuid
from pathlib import Path

from pydantic import BaseModel, Field

from app.tools.base import ToolDefinition
from app.tools.registry import registry

logger = logging.getLogger(__name__)

# 通过 contextvars 获取当前 run_id 和 session
# 在 supervisor_nodes.py execute_task 入口处设置
_current_run_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "sandbox_run_id", default=""
)
# P8: 记忆工具需要从 contextvars 获取数据库会话
_current_session: contextvars.ContextVar[object | None] = contextvars.ContextVar(
    "current_session", default=None
)


def set_run_id(run_id: str) -> None:
    """
    设置当前沙箱上下文的 run_id。

    由 supervisor_nodes.py execute_task 在进入子 Agent 循环前调用。

    参数：
        run_id (str): Run UUID 字符串。
    """
    _current_run_id.set(run_id)


def set_session(session: object) -> None:
    """
    功能：
        设置当前上下文的数据库会话。

    供记忆工具（memory.search, memory.write_proposal）获取数据库会话。

    参数：
        session: SQLAlchemy Session 实例。
    """
    _current_session.set(session)


def get_session():
    """
    功能：
        获取当前上下文的数据库会话。

    返回：
        Session | None: 数据库会话，未设置时返回 None。
    """
    return _current_session.get()


def get_run_id() -> str:
    """
    功能：
        获取当前上下文的 run_id。

    返回：
        str: Run UUID 字符串。
    """
    return _current_run_id.get()


def _get_run_id() -> str:
    """
    获取当前沙箱上下文的 run_id。

    返回：
        str: Run UUID 字符串，未设置时返回空字符串。
    """
    return _current_run_id.get()


def _get_executor():
    """
    延迟获取 SandboxExecutor 单例，避免模块级导入 Docker SDK。

    返回：
        SandboxExecutor: 全局执行器实例。
    """
    from app.sandbox.executor import get_executor

    return get_executor()


def _resolve_workspace() -> Path:
    """
    根据 contextvars 中的 run_id 解析 workspace 路径。

    返回：
        Path: workspace 目录的绝对路径。

    异常：
        ValueError: run_id 未设置时抛出。
    """
    run_id_str = _get_run_id()
    if not run_id_str:
        raise ValueError("sandbox run_id 未设置")
    executor = _get_executor()
    return executor.get_workspace_path(uuid.UUID(run_id_str))


class SandboxWriteFileInput(BaseModel):
    """
    写文件工具输入参数。

    属性：
        file_path: 目标文件路径（相对于 workspace）。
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


class SandboxReadFileInput(BaseModel):
    """
    读文件工具输入参数。

    属性：
        file_path: 目标文件路径（相对于 workspace）。
    """

    file_path: str = Field(..., description="目标文件路径")


class SandboxListFilesInput(BaseModel):
    """列出文件工具输入参数（无参数）。"""

    pass


def sandbox_write_file(file_path: str, content: str) -> str:
    """
    将内容写入 workspace 中的文件。

    写入前校验路径安全性（防止越界），写入后返回确认消息。
    SandboxArtifact 由 call_tools 节点在检测到此工具调用后写入。

    参数：
        file_path (str): 目标文件路径（相对于 workspace）。
        content (str): 要写入的文件内容。

    返回：
        str: 写入确认消息。

    示例：
        >>> sandbox_write_file("test.py", "print('hello')")
        "file written: test.py"
    """
    from app.sandbox.validators import validate_path

    workspace = _resolve_workspace()
    resolved = validate_path(file_path, workspace)

    # 确保父目录存在
    resolved.parent.mkdir(parents=True, exist_ok=True)

    resolved.write_text(content, encoding="utf-8")
    return f"file written: {file_path}"


def sandbox_execute_command(program: str, args: list[str]) -> str:
    """
    在 Docker 容器中执行命令。

    执行前校验命令安全性。Docker 不可用时回退到 stub 模式，
    返回值带 "[sandbox stub]" 前缀以区分。

    参数：
        program (str): 要执行的程序名称。
        args (list[str]): 命令行参数列表。

    返回：
        str: 执行结果，包含 exit_code、stdout、stderr。

    示例：
        >>> sandbox_execute_command("python", ["-m", "pytest"])
        "exit_code: 0\\n1 passed"
    """
    run_id_str = _get_run_id()
    if not run_id_str:
        return "error: sandbox run_id 未设置"

    executor = _get_executor()
    result = executor.execute(program, args, uuid.UUID(run_id_str))

    output_parts = [f"exit_code: {result.exit_code}"]
    if result.stdout:
        output_parts.append(result.stdout.rstrip())
    if result.stderr:
        output_parts.append(f"stderr:\n{result.stderr.rstrip()}")

    return "\n".join(output_parts)


def sandbox_read_file(file_path: str) -> str:
    """
    读取 workspace 中的文件内容。

    只读操作，不依赖 Docker，始终走宿主机 I/O。

    参数：
        file_path (str): 目标文件路径（相对于 workspace）。

    返回：
        str: 文件内容字符串。

    示例：
        >>> sandbox_read_file("test.py")
        "print('hello')"
    """
    from app.sandbox.validators import validate_path

    workspace = _resolve_workspace()
    resolved = validate_path(file_path, workspace)

    if not resolved.exists():
        return f"error: 文件不存在: {file_path}"
    if not resolved.is_file():
        return f"error: 不是文件: {file_path}"

    return resolved.read_text(encoding="utf-8")


def sandbox_list_files() -> str:
    """
    列出 workspace 中的所有文件。

    递归列出文件树，每行一个文件路径（相对于 workspace）。
    只读操作，不依赖 Docker，始终走宿主机 I/O。

    返回：
        str: 文件列表字符串。

    示例：
        >>> sandbox_list_files()
        "main.py\\ntest_main.py\\nsrc/utils.py"
    """
    workspace = _resolve_workspace()

    if not workspace.exists():
        return "（workspace 为空）"

    files = []
    for path in sorted(workspace.rglob("*")):
        if path.is_file():
            files.append(str(path.relative_to(workspace)))

    if not files:
        return "（workspace 为空）"

    return "\n".join(files)


# 注册到 Registry
registry.register(
    ToolDefinition(
        name="sandbox.write_file",
        description="将内容写入 workspace 中的指定文件路径。路径安全校验，写入后可通过 sandbox.read_file 读取。",
        input_schema=SandboxWriteFileInput,
        tool_fn=sandbox_write_file,
        allowed_callers={"builder"},
        timeout_ms=35000,
    )
)

registry.register(
    ToolDefinition(
        name="sandbox.execute_command",
        description="在 Docker 沙箱容器中执行指定程序及参数。命令安全校验，超时 30s。Docker 不可用时回退到模拟执行。",
        input_schema=SandboxExecuteCommandInput,
        tool_fn=sandbox_execute_command,
        allowed_callers={"builder"},
        timeout_ms=35000,
    )
)

registry.register(
    ToolDefinition(
        name="sandbox.read_file",
        description="读取 workspace 中的文件内容。Reviewer 和 Builder 均可使用。",
        input_schema=SandboxReadFileInput,
        tool_fn=sandbox_read_file,
        allowed_callers={"builder", "reviewer"},
        timeout_ms=10000,
    )
)

registry.register(
    ToolDefinition(
        name="sandbox.list_files",
        description="列出 workspace 中所有文件的路径。Reviewer 和 Builder 均可使用。",
        input_schema=SandboxListFilesInput,
        tool_fn=sandbox_list_files,
        allowed_callers={"builder", "reviewer"},
        timeout_ms=10000,
    )
)
