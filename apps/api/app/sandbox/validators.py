"""
沙箱命令与路径校验模块。

提供命令安全校验（allowlist + blocklist）和路径越界防护，
复用 docs_tools.py 的路径遍历防护模式。
"""

import os
from pathlib import Path

# program 允许列表——运营便利，非安全边界。真正的安全由 Docker 容器隔离保证
ALLOWED_PROGRAMS: frozenset[str] = frozenset({
    "python", "python3", "pip", "pip3",
    "node", "npm", "npx",
    "ls", "cat", "head", "tail",
    "pytest",
})

# args 黑名单模式（子串匹配）。同时检查 join 后的完整命令和每个单独参数
BLOCKED_ARGS_PATTERNS: frozenset[str] = frozenset({
    "rm -rf",
    "rm -r ",
    "curl",
    "wget",
    "sudo",
    "ssh",
    "/etc",
    "/var",
    # 路径遍历由 validate_path 独立处理，此处作为额外防线
    "..",
})


def validate_command(program: str, args: list[str]) -> str | None:
    """
    校验命令安全性。

    检查 program 是否在允许列表中，args 是否包含危险模式。
    allowlist 是运营便利而非安全边界——python/node 是图灵完备的，
    真正的安全由 Docker 容器隔离保证。

    参数：
        program (str): 要执行的程序名称。
        args (list[str]): 命令行参数列表。

    返回：
        str | None: 校验失败返回错误信息，通过返回 None。

    示例：
        >>> validate_command("python", ["-m", "pytest"])
        None
        >>> validate_command("rm", ["-rf", "/"])
        '不允许的程序: rm'
    """
    if program not in ALLOWED_PROGRAMS:
        return f"不允许的程序: {program}"

    # 逐元素检查：每个 arg 不能包含黑名单模式
    for arg in args:
        for pattern in BLOCKED_ARGS_PATTERNS:
            if pattern in arg:
                return f"参数包含危险模式 '{pattern}': {arg}"

    # join 后检查：组合命令也不能包含黑名单模式
    joined_args = " ".join(args)
    for pattern in BLOCKED_ARGS_PATTERNS:
        if pattern in joined_args:
            return f"命令包含危险模式 '{pattern}': {program} {joined_args}"

    return None


def validate_path(file_path: str, workspace: Path) -> Path:
    """
    校验文件路径安全性，防止路径遍历攻击。

    复用 docs_tools.py 的三步防护模式：
    1. 检查路径中是否包含 '..'
    2. 使用 realpath 解析符号链接
    3. 验证最终路径在 workspace 边界内

    参数：
        file_path (str): 用户提供的文件路径。
        workspace (Path): workspace 根目录的绝对路径。

    返回：
        Path: 校验后的绝对路径。

    异常：
        ValueError: 路径包含 '..' 或越界时抛出。

    示例：
        >>> validate_path("test.py", Path("/workspace"))
        PosixPath('/workspace/test.py')
        >>> validate_path("../../etc/passwd", Path("/workspace"))
        ValueError: 路径不允许包含 '..'
    """
    if ".." in file_path:
        raise ValueError(f"路径不允许包含 '..'：{file_path}")

    # 解析为绝对路径，处理符号链接
    resolved_path = Path(os.path.realpath(workspace / file_path))
    resolved_base = Path(os.path.realpath(workspace))

    if not resolved_path.is_relative_to(resolved_base):
        raise ValueError(
            f"路径越界：{file_path} 解析为 {resolved_path}，"
            f"不在 workspace {resolved_base} 内"
        )

    return resolved_path
