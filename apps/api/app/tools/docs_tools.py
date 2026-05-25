"""
工具模块：文档读取工具。

提供读取项目 docs/ 目录下文件内容的能力。
Agent 可通过此工具获取项目文档、设计方案等知识，
辅助完成任务决策和推理。

路径安全策略：
    使用 os.path.realpath() 解析为绝对路径，
    验证最终路径必须在 docs 基准目录内，
    拒绝任何包含 ".." 的路径，防止目录遍历攻击。
"""

import os
from pathlib import Path

from pydantic import BaseModel, Field

from app.tools.base import ToolDefinition
from app.tools.registry import registry


# docs 基准目录：从本文件向上 3 级到达项目根目录，再拼接 docs/
# docs_tools.py 位于 apps/api/app/tools/，parents[3] = 项目根目录
_DOCS_BASE_DIR: Path = Path(__file__).resolve().parents[3] / "docs"


class DocsReadInput(BaseModel):
    """
    文档读取工具输入参数。

    属性：
        file_path: 相对于 docs/ 目录的文件路径。
    """

    file_path: str = Field(..., description="相对于 docs/ 目录的文件路径")


def docs_read(file_path: str) -> str:
    """
    功能：
        读取项目 docs/ 目录下指定文件的内容。

    参数：
        file_path (str): 相对于 docs/ 目录的文件路径。

    返回：
        str: 文件的完整文本内容。

    异常：
        ValueError: 路径包含 ".." 或解析后的路径超出 docs 目录范围。
        FileNotFoundError: 指定文件不存在。

    示例：
        >>> docs_read("intro.md")
        '文档内容...'
    """
    # 安全校验：拒绝路径遍历攻击
    if ".." in file_path:
        raise ValueError(
            f"路径不允许包含 '..'：{file_path}"
        )

    # 拼接目标文件的完整路径
    target_path = _DOCS_BASE_DIR / file_path

    # 使用 realpath 解析符号链接和标准化路径
    resolved_path = Path(os.path.realpath(target_path))
    resolved_base = Path(os.path.realpath(_DOCS_BASE_DIR))

    # 验证解析后的路径仍在 docs 基准目录内
    # 使用 is_relative_to 检查，防止通过符号链接逃逸
    if not resolved_path.is_relative_to(resolved_base):
        raise ValueError(
            f"路径越界，不允许读取 docs 目录外的文件：{file_path}"
        )

    # 检查文件是否存在
    if not resolved_path.exists():
        raise FileNotFoundError(
            f"文件不存在：{file_path}"
        )

    # 检查目标是文件而非目录
    if not resolved_path.is_file():
        raise ValueError(
            f"目标路径不是文件：{file_path}"
        )

    return resolved_path.read_text(encoding="utf-8")


# 注册到 Registry：仅允许 research/planner/reviewer/react_agent 调用
registry.register(
    ToolDefinition(
        name="docs.read",
        description="读取项目 docs/ 目录下指定文件的内容。输入相对于 docs/ 的文件路径。",
        input_schema=DocsReadInput,
        tool_fn=docs_read,
        allowed_callers={"research", "planner", "reviewer", "react_agent"},
        timeout_ms=10000,
    )
)
