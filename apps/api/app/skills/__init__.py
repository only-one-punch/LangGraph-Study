"""
Skills 系统：Skill 加载与匹配。

导出 SkillLoader、SkillMetadata 和 SkillMatcher 三个核心组件，
供 Supervisor 图节点在 plan_tasks 时进行 Skill 意图匹配和内容注入。
"""

from app.skills.loader import SkillLoader, SkillMetadata, skill_loader
from app.skills.matcher import SkillMatcher, skill_matcher

__all__ = [
    "SkillLoader",
    "SkillMetadata",
    "skill_loader",
    "SkillMatcher",
    "skill_matcher",
]
