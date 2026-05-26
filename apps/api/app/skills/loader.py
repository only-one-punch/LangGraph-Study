"""
Skill 加载器。

负责扫描 skills 目录并解析 SKILL.md 元数据（frontmatter）。
采用渐进式加载策略：启动时仅加载元数据，匹配时才加载完整内容，
避免将所有 Skill 内容一次性加载到内存中。

Skills 目录为只读，Agent 无法通过工具修改 SKILL.md。
"""

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)


@dataclass
class SkillMetadata:
    """
    Skill 元数据，从 SKILL.md frontmatter 解析而来。

    属性：
        name: Skill 唯一标识名称。
        description: Skill 功能描述。
        keywords: 用于粗筛的关键词列表。
        target_agents: 适用的 Agent 角色列表。
        version: Skill 版本号。
        file_path: SKILL.md 文件的绝对路径。

    示例：
        >>> meta = SkillMetadata(
        ...     name="langgraph-project",
        ...     description="LangGraph 项目标准模板",
        ...     keywords=["langgraph", "agent"],
        ...     target_agents=["builder"],
        ...     version="1.0",
        ...     file_path="/path/to/SKILL.md",
        ... )
        >>> meta.name
        'langgraph-project'
    """

    name: str
    description: str
    keywords: list[str] = field(default_factory=list)
    target_agents: list[str] = field(default_factory=list)
    version: str = "1.0"
    file_path: str = ""


def _parse_frontmatter(content: str) -> tuple[dict, str]:
    """
    手动解析 YAML frontmatter，不依赖 python-frontmatter 库。

    从 Markdown 内容中提取 --- 之间的 YAML 元数据和正文。
    仅解析第一组 --- 包裹的区域作为 frontmatter。

    参数：
        content: SKILL.md 文件的完整文本内容。

    返回：
        tuple[dict, str]: (frontmatter 字典, body 正文文本)。
            解析失败时 frontmatter 为空字典，body 为原始内容。

    示例：
        >>> fm, body = _parse_frontmatter("---\\nname: test\\n---\\n# Body")
        >>> fm["name"]
        'test'
    """
    # frontmatter 必须以 --- 开头
    if not content.startswith("---"):
        return {}, content

    # 查找闭合的 --- 标记（跳过开头的 ---）
    rest = content[3:]
    close_index = rest.find("\n---")
    if close_index == -1:
        # 没有闭合标记，无法解析
        return {}, content

    yaml_part = rest[:close_index]
    body_part = rest[close_index + 4:]  # 跳过 \n---

    # 去掉 body 开头的空行
    body = body_part.lstrip("\n")

    try:
        metadata = yaml.safe_load(yaml_part)
        if not isinstance(metadata, dict):
            return {}, content
        return metadata, body
    except yaml.YAMLError:
        return {}, content


class SkillLoader:
    """
    Skill 加载器，负责扫描 skills 目录并解析 SKILL.md 元数据。

    采用渐进式加载策略：启动时仅加载元数据（frontmatter），
    匹配时才加载完整内容（frontmatter + body），避免将所有
    Skill 内容一次性加载到内存中。

    Skills 目录为只读，Agent 无法通过工具修改 SKILL.md。

    示例：
        >>> loader = SkillLoader()
        >>> registry = loader.scan("skills/")
        >>> list(registry.keys())
        ['langgraph-project', 'code-review', 'memory-consolidation']
    """

    def __init__(self) -> None:
        """
        初始化 Skill 加载器。

        创建空的内部注册表，用于缓存已扫描的 Skill 元数据。
        """
        self._registry: dict[str, SkillMetadata] = {}

    def scan(self, skills_dir: str) -> dict[str, SkillMetadata]:
        """
        扫描 skills 目录，解析每个子目录下的 SKILL.md frontmatter。

        遍历 skills_dir 下的所有子目录，查找 SKILL.md 文件并解析
        其 YAML frontmatter 元数据。格式错误或解析失败的文件仅记录
        警告并跳过，不阻断其他 Skill 的加载。

        参数：
            skills_dir: skills 目录路径（相对于项目根目录或绝对路径）。

        返回：
            dict[str, SkillMetadata]: 以 skill name 为键的元数据字典。
                目录不存在或格式错误时返回空字典。

        示例：
            >>> loader = SkillLoader()
            >>> registry = loader.scan("skills/")
            >>> "langgraph-project" in registry
            True
        """
        # 重置内部注册表，支持重复调用 scan
        self._registry = {}

        # 支持相对路径和绝对路径
        skills_path = Path(skills_dir)
        if not skills_path.is_absolute():
            # 相对于项目根目录解析（向上 4 级到达项目根目录）
            project_root = Path(__file__).parent.parent.parent.parent.parent
            skills_path = project_root / skills_dir

        if not skills_path.exists():
            logger.warning("Skills 目录不存在: %s", skills_path)
            return {}

        if not skills_path.is_dir():
            logger.warning("Skills 路径不是目录: %s", skills_path)
            return {}

        # 遍历子目录查找 SKILL.md
        for subdir in sorted(skills_path.iterdir()):
            if not subdir.is_dir():
                continue

            skill_file = subdir / "SKILL.md"
            if not skill_file.exists():
                logger.debug("子目录 %s 中没有 SKILL.md，跳过", subdir.name)
                continue

            try:
                content = skill_file.read_text(encoding="utf-8")
                metadata, _ = _parse_frontmatter(content)

                # 校验必要字段
                name = metadata.get("name")
                description = metadata.get("description")

                if not name or not description:
                    logger.warning(
                        "SKILL.md 缺少 name 或 description 字段: %s",
                        skill_file,
                    )
                    continue

                skill_meta = SkillMetadata(
                    name=str(name),
                    description=str(description),
                    keywords=[str(k) for k in metadata.get("keywords", [])],
                    target_agents=[str(a) for a in metadata.get("target_agents", [])],
                    version=str(metadata.get("version", "1.0")),
                    file_path=str(skill_file.resolve()),
                )

                self._registry[skill_meta.name] = skill_meta
                logger.info(
                    "加载 Skill 元数据: %s (keywords=%s)",
                    skill_meta.name,
                    skill_meta.keywords,
                )

            except Exception as exc:
                # 格式错误仅警告，跳过该 Skill
                logger.warning(
                    "解析 SKILL.md 失败（跳过）: %s, 错误: %s",
                    skill_file, exc,
                )
                continue

        logger.info("Skills 扫描完成，共加载 %d 个 Skill", len(self._registry))
        return dict(self._registry)

    def load_full(self, skill_name: str) -> str:
        """
        加载指定 Skill 的完整 SKILL.md 内容。

        从内部注册表中查找 Skill 的文件路径，然后读取完整的
        Markdown 内容（frontmatter + body）。用于将命中的 Skill
        内容注入到 Agent 的提示词中。

        参数：
            skill_name: Skill 名称，必须与 scan 时解析的 name 字段一致。

        返回：
            str: 完整的 Markdown 内容（frontmatter + body）。
                Skill 不存在时返回空字符串。

        示例：
            >>> loader = SkillLoader()
            >>> loader.scan("skills/")
            >>> content = loader.load_full("langgraph-project")
            >>> "# LangGraph 项目模板" in content
            True
        """
        meta = self._registry.get(skill_name)
        if meta is None:
            logger.warning("Skill %s 未在注册表中，无法加载全文", skill_name)
            return ""

        try:
            file_path = Path(meta.file_path)
            if not file_path.exists():
                logger.warning("Skill 文件不存在: %s", meta.file_path)
                return ""
            return file_path.read_text(encoding="utf-8")
        except Exception as exc:
            logger.warning("读取 Skill 全文失败: %s, 错误: %s", skill_name, exc)
            return ""

    def is_readonly(self) -> bool:
        """
        标记 Skills 目录为只读。

        Agent 无法通过工具修改 SKILL.md 文件，
        确保领域知识库的稳定性和一致性。

        返回：
            bool: 始终返回 True。
        """
        return True


# 模块级单例，供图节点和 Worker 直接导入使用
skill_loader = SkillLoader()
