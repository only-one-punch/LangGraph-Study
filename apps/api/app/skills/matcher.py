"""
Skill 意图匹配器。

根据任务目标（goal）匹配合适的 Skill，采用两级匹配策略：
1. 粗筛（coarse_match）：基于关键词集合交集快速筛选候选
2. 精筛（fine_match）：由 LLM 判断最终需要的 Skill

粗筛用于减少 LLM 调用成本，精筛确保匹配准确性。
"""

import json
import logging
from typing import Any

from app.skills.loader import SkillMetadata

logger = logging.getLogger(__name__)


class SkillMatcher:
    """
    Skill 意图匹配器，根据任务目标匹配合适的 Skill。

    采用两级匹配策略：
    1. 粗筛（coarse_match）：基于关键词集合交集快速筛选候选
    2. 精筛（fine_match）：由 LLM 判断最终需要的 Skill

    粗筛避免将所有 Skill 元数据传给 LLM，降低 token 消耗；
    精筛利用 LLM 的语义理解能力，确保匹配质量。

    示例：
        >>> matcher = SkillMatcher()
        >>> registry = skill_loader.scan("skills/")
        >>> candidates = matcher.coarse_match("帮我生成一个 LangGraph 项目", registry)
        >>> "langgraph-project" in candidates
        True
    """

    def coarse_match(
        self,
        goal: str,
        metadata_registry: dict[str, SkillMetadata],
    ) -> list[str]:
        """
        基于关键词交集的粗筛匹配。

        将目标文本拆分为小写词元集合，与每个 Skill 的 keywords 集合
        取交集。交集非空的 Skill 进入候选列表。同时检查目标文本是否
        包含 Skill 描述中的关键信息（用于中文场景的子串匹配）。

        参数：
            goal: 用户目标文本。
            metadata_registry: Skill 元数据字典，key 为 Skill 名称。

        返回：
            list[str]: 匹配到的 Skill 名称列表（按名称排序，保证可预测性）。

        示例：
            >>> matcher = SkillMatcher()
            >>> registry = {"langgraph-project": SkillMetadata(
            ...     name="langgraph-project",
            ...     description="测试",
            ...     keywords=["langgraph", "agent"],
            ... )}
            >>> matcher.coarse_match("创建一个 langgraph 项目", registry)
            ['langgraph-project']
        """
        if not goal or not metadata_registry:
            return []

        goal_lower = goal.lower()
        # 将目标文本拆分为小写词元集合（英文空格分词）
        goal_tokens = set(goal_lower.split())

        # 收集目标文本中的所有字符（用于字符级匹配，支持中文）
        goal_chars = set()
        for char in goal_lower:
            if char.isalnum() or "一" <= char <= "鿿":
                goal_chars.add(char)

        candidates: list[str] = []

        for skill_name, meta in metadata_registry.items():
            # 检查关键词匹配
            keyword_match = self._check_keyword_match(
                meta, goal_lower, goal_tokens, goal_chars
            )

            # 检查描述中的关键词是否出现在目标文本中
            # 用于中文场景：如目标"审查代码"匹配到描述含"代码审查"的 Skill
            description_match = False
            if meta.description:
                desc_lower = meta.description.lower()
                # 从描述中提取关键片段（简单按标点和空格分割）
                desc_words = set(desc_lower.replace("，", " ").replace("。", " ").split())
                # 检查描述词与目标词元的交集
                if desc_words & goal_tokens:
                    description_match = True
                # 检查描述中是否有连续 2 个以上字符出现在目标中
                for i in range(len(desc_lower) - 1):
                    bigram = desc_lower[i:i + 2]
                    if bigram in goal_lower and any(
                        "一" <= c <= "鿿" for c in bigram
                    ):
                        description_match = True
                        break

            if keyword_match or description_match:
                candidates.append(skill_name)

        # 排序保证可预测性
        candidates.sort()
        return candidates

    @staticmethod
    def _check_keyword_match(
        meta: SkillMetadata,
        goal_lower: str,
        goal_tokens: set[str],
        goal_chars: set[str],
    ) -> bool:
        """
        检查 Skill 的关键词是否与目标文本匹配。

        匹配策略：
        1. 英文词元交集（空格分词后与 keywords 交集）
        2. 子串包含（关键词出现在目标文本中）
        3. 字符级交集（关键词中超过一半字符出现在目标中）

        参数：
            meta: Skill 元数据。
            goal_lower: 小写的目标文本。
            goal_tokens: 目标文本的词元集合。
            goal_chars: 目标文本的字符集合。

        返回：
            bool: 是否匹配。
        """
        if not meta.keywords:
            return False

        keyword_set = {kw.lower() for kw in meta.keywords}

        # 检查交集：目标词元与关键词的交集
        if goal_tokens & keyword_set:
            return True

        # 检查目标文本是否包含任何关键词的子串
        if any(kw.lower() in goal_lower for kw in meta.keywords):
            return True

        # 字符级交集：关键词中超过一半的字符出现在目标中
        for kw in meta.keywords:
            kw_chars = set(kw.lower())
            overlap = kw_chars & goal_chars
            if len(overlap) > len(kw_chars) / 2:
                return True

        return False

    def fine_match(
        self,
        goal: str,
        candidates: list[str],
        llm: Any,
        metadata_registry: dict[str, SkillMetadata] | None = None,
    ) -> list[str]:
        """
        使用 LLM 进行精确匹配。

        将候选 Skill 的名称和描述与用户目标一起传给 LLM，
        由 LLM 判断哪些 Skill 对完成目标有帮助。LLM 调用失败时
        降级返回全部候选列表，确保不影响主流程。

        参数：
            goal: 用户目标文本。
            candidates: 粗筛后的候选 Skill 名称列表。
            llm: LLM 实例，需支持 invoke 方法（如 ChatOpenAI）。
            metadata_registry: 可选的 Skill 元数据字典，为 None 时从
                skill_loader 全局单例获取。

        返回：
            list[str]: LLM 判断需要的 Skill 名称列表。
                LLM 调用失败时返回全部候选列表（降级策略）。

        示例：
            >>> matcher = SkillMatcher()
            >>> result = matcher.fine_match(
            ...     "帮我生成 LangGraph 项目",
            ...     ["langgraph-project", "code-review"],
            ...     llm,
            ...     metadata_registry=registry,
            ... )
        """
        if not candidates or not llm:
            return candidates

        try:
            # 构建候选 Skill 信息
            # 优先使用传入的 metadata_registry，否则从 skill_loader 全局单例获取
            reg = metadata_registry
            if reg is None:
                from app.skills.loader import skill_loader
                reg = skill_loader._registry

            skill_descriptions = []
            for name in candidates:
                meta = reg.get(name)
                if meta:
                    skill_descriptions.append(
                        f"- {name}: {meta.description}"
                    )
                else:
                    # 没有元数据也加入列表（仅名称）
                    skill_descriptions.append(f"- {name}")

            if not skill_descriptions:
                return candidates

            candidates_text = "\n".join(skill_descriptions)
            prompt = (
                f"用户目标: {goal}\n\n"
                f"可选的参考知识（Skills）:\n{candidates_text}\n\n"
                f"请判断哪些 Skill 对完成用户目标有帮助。"
                f"只返回需要的 Skill 名称列表，JSON 数组格式，例如: [\"skill-name\"]\n"
                f"如果都不需要，返回: []"
            )

            from langchain_core.messages import HumanMessage
            response = llm.invoke([HumanMessage(content=prompt)])

            # 解析 LLM 返回的 JSON 数组
            response_text = response.content.strip()

            # 尝试从返回文本中提取 JSON 数组
            # LLM 可能返回 ```json ... ``` 包裹的内容
            json_str = response_text
            if "```" in json_str:
                # 提取代码块中的内容
                parts = json_str.split("```")
                for part in parts:
                    part = part.strip()
                    if part.startswith("json"):
                        part = part[4:].strip()
                    if part.startswith("["):
                        json_str = part
                        break

            matched = json.loads(json_str)

            if not isinstance(matched, list):
                logger.warning("LLM 返回格式不正确（非数组），降级返回全部候选")
                return candidates

            # 过滤掉不在候选列表中的名称（防止 LLM 幻觉）
            valid_matched = [name for name in matched if name in candidates]

            logger.info(
                "Skill 精筛结果: candidates=%s → matched=%s",
                candidates, valid_matched,
            )
            return valid_matched

        except json.JSONDecodeError:
            # JSON 解析失败，降级返回全部候选
            logger.warning(
                "LLM 返回的 Skill 列表 JSON 解析失败，降级返回全部候选: %s",
                candidates,
            )
            return candidates
        except Exception as exc:
            # LLM 调用或其他异常，降级返回全部候选
            logger.warning(
                "Skill 精筛失败（降级返回全部候选）: %s", exc,
            )
            return candidates


# 模块级单例，供图节点直接导入使用
skill_matcher = SkillMatcher()
