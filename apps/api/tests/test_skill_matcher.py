"""
SkillMatcher 单元测试。

验证 Skill 意图匹配的粗筛和精筛功能。
"""

from unittest.mock import MagicMock

import pytest

from app.skills.loader import SkillMetadata
from app.skills.matcher import SkillMatcher


def _make_registry() -> dict[str, SkillMetadata]:
    """
    构建测试用的 Skill 元数据注册表。

    返回：
        dict[str, SkillMetadata]: 包含 3 个测试 Skill 的注册表。
    """
    return {
        "langgraph-project": SkillMetadata(
            name="langgraph-project",
            description="LangGraph 项目标准模板，用于指导 Agent 生成规范的 LangGraph 项目结构",
            keywords=["langgraph", "agent", "state-graph", "react", "supervisor", "workflow"],
            target_agents=["builder", "planner"],
            version="1.0",
            file_path="/fake/skills/langgraph-project/SKILL.md",
        ),
        "code-review": SkillMetadata(
            name="code-review",
            description="代码审查规范，用于指导 Agent 执行专业的代码审查",
            keywords=["code-review", "review", "quality", "bug", "security"],
            target_agents=["reviewer"],
            version="1.0",
            file_path="/fake/skills/code-review/SKILL.md",
        ),
        "memory-consolidation": SkillMetadata(
            name="memory-consolidation",
            description="记忆提炼规范，用于指导 Memory Agent 从对话中提炼高质量长期记忆",
            keywords=["memory", "consolidation", "learning", "experience", "preference"],
            target_agents=["memory"],
            version="1.0",
            file_path="/fake/skills/memory-consolidation/SKILL.md",
        ),
    }


class TestCoarseMatch:
    """SkillMatcher.coarse_match() 测试。"""

    def test_coarse_match_finds_langgraph_project(self) -> None:
        """
        功能：目标包含 langgraph 关键词时匹配到 langgraph-project。

        验证关键词交集匹配能正确识别相关 Skill。
        """
        matcher = SkillMatcher()
        registry = _make_registry()

        result = matcher.coarse_match(
            "帮我生成一个 LangGraph Agent 项目", registry
        )

        assert "langgraph-project" in result

    def test_coarse_match_finds_code_review(self) -> None:
        """
        功能：目标包含英文 review/quality 关键词时匹配到 code-review。

        验证代码审查相关目标能匹配到对应 Skill。
        """
        matcher = SkillMatcher()
        registry = _make_registry()

        # 使用包含英文关键词的目标文本
        result = matcher.coarse_match(
            "请 review 这段代码的 quality 和 security", registry
        )

        assert "code-review" in result

    def test_coarse_match_finds_memory_consolidation(self) -> None:
        """
        功能：目标包含 memory 关键词时匹配到 memory-consolidation。

        验证记忆相关目标能匹配到对应 Skill。
        """
        matcher = SkillMatcher()
        registry = _make_registry()

        # 使用包含英文关键词的目标文本
        result = matcher.coarse_match(
            "帮我整理 memory 和 learning 经验", registry
        )

        assert "memory-consolidation" in result

    def test_coarse_match_returns_empty_for_unrelated_goal(self) -> None:
        """
        功能：与所有 Skill 关键词无关的目标返回空列表。

        验证不相关的目标不会产生误匹配。
        """
        matcher = SkillMatcher()
        registry = _make_registry()

        result = matcher.coarse_match(
            "今天天气怎么样", registry
        )

        assert result == []

    def test_coarse_match_empty_goal(self) -> None:
        """
        功能：空目标返回空列表。

        验证空字符串不会产生匹配。
        """
        matcher = SkillMatcher()
        registry = _make_registry()

        result = matcher.coarse_match("", registry)

        assert result == []

    def test_coarse_match_empty_registry(self) -> None:
        """
        功能：空注册表返回空列表。

        验证无 Skill 可匹配时的安全处理。
        """
        matcher = SkillMatcher()

        result = matcher.coarse_match("帮我生成一个项目", {})

        assert result == []

    def test_coarse_match_chinese_substring(self) -> None:
        """
        功能：中文目标通过子串匹配识别 Skill。

        验证中文文本中的关键词子串匹配。
        """
        matcher = SkillMatcher()
        registry = _make_registry()

        # "审查" 不在 keywords 中，但 "review" 也不在目标中
        # 但 "code-review" 关键词中的 "quality" 可能通过字符匹配
        result = matcher.coarse_match(
            "做一个代码的 quality 检查", registry
        )

        assert "code-review" in result

    def test_coarse_match_results_are_sorted(self) -> None:
        """
        功能：匹配结果按名称排序。

        验证多个匹配结果返回时是排序的，保证可预测性。
        """
        matcher = SkillMatcher()
        registry = _make_registry()

        result = matcher.coarse_match(
            "langgraph agent review memory 项目", registry
        )

        assert result == sorted(result)


class TestFineMatch:
    """SkillMatcher.fine_match() 测试。"""

    def test_fine_match_with_mock_llm(self) -> None:
        """
        功能：Mock LLM 返回 JSON 数组时正确解析。

        验证精筛能正确解析 LLM 返回的 Skill 名称列表。
        """
        # 模拟 LLM 返回 langgraph-project
        mock_response = MagicMock()
        mock_response.content = '["langgraph-project"]'

        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_response

        matcher = SkillMatcher()
        registry = _make_registry()

        result = matcher.fine_match(
            "帮我生成一个 LangGraph Agent 项目",
            ["langgraph-project", "code-review"],
            mock_llm,
            metadata_registry=registry,
        )

        assert "langgraph-project" in result

    def test_fine_match_llm_returns_empty(self) -> None:
        """
        功能：LLM 返回空数组时正确处理。

        验证 LLM 判断不需要任何 Skill 时返回空列表。
        """
        mock_response = MagicMock()
        mock_response.content = "[]"

        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_response

        matcher = SkillMatcher()
        registry = _make_registry()

        result = matcher.fine_match(
            "今天天气怎么样",
            ["langgraph-project"],
            mock_llm,
            metadata_registry=registry,
        )

        assert result == []

    def test_fine_match_llm_returns_code_block(self) -> None:
        """
        功能：LLM 返回 ```json 包裹的内容时正确提取。

        验证 markdown 代码块格式的响应能被正确解析。
        """
        mock_response = MagicMock()
        mock_response.content = '```json\n["langgraph-project", "code-review"]\n```'

        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_response

        matcher = SkillMatcher()
        registry = _make_registry()

        result = matcher.fine_match(
            "帮我生成并审查 LangGraph 项目",
            ["langgraph-project", "code-review"],
            mock_llm,
            metadata_registry=registry,
        )

        assert "langgraph-project" in result
        assert "code-review" in result

    def test_fine_match_llm_failure_fallback(self) -> None:
        """
        功能：LLM 调用失败时降级返回全部候选。

        验证精筛异常不影响主流程，返回全部候选作为 fallback。
        """
        mock_llm = MagicMock()
        mock_llm.invoke.side_effect = Exception("LLM 服务不可用")

        matcher = SkillMatcher()

        result = matcher.fine_match(
            "帮我生成项目",
            ["langgraph-project", "code-review"],
            mock_llm,
        )

        # 降级返回全部候选
        assert result == ["langgraph-project", "code-review"]

    def test_fine_match_invalid_json_fallback(self) -> None:
        """
        功能：LLM 返回无效 JSON 时降级返回全部候选。

        验证 JSON 解析失败的容错处理。
        """
        mock_response = MagicMock()
        mock_response.content = "这不是一个 JSON 数组"

        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_response

        matcher = SkillMatcher()

        result = matcher.fine_match(
            "帮我生成项目",
            ["langgraph-project"],
            mock_llm,
        )

        # 降级返回全部候选
        assert result == ["langgraph-project"]

    def test_fine_match_empty_candidates(self) -> None:
        """
        功能：空候选列表直接返回空列表。

        验证粗筛无结果时不调用 LLM。
        """
        matcher = SkillMatcher()
        mock_llm = MagicMock()

        result = matcher.fine_match("目标", [], mock_llm)

        assert result == []
        mock_llm.invoke.assert_not_called()

    def test_fine_match_filters_hallucinated_names(self) -> None:
        """
        功能：过滤掉 LLM 幻觉产生的非候选名称。

        验证精筛结果中的名称必须来自候选列表。
        """
        mock_response = MagicMock()
        mock_response.content = '["langgraph-project", "fake-skill"]'

        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_response

        matcher = SkillMatcher()
        registry = _make_registry()

        result = matcher.fine_match(
            "帮我生成项目",
            ["langgraph-project"],
            mock_llm,
            metadata_registry=registry,
        )

        # fake-skill 不在候选列表中，被过滤
        assert result == ["langgraph-project"]
