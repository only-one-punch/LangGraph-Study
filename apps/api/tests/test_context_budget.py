"""
Context Budget 与 Summarizer 单元测试。

验证 P7 上下文预算管理的核心功能：
- estimate_tokens 对空列表返回 0
- check_budget 在阈值以下返回 False，阈值以上返回 True
- should_summarize 综合判断是否需要压缩
- SummarizerService 消息分割和压缩
"""

from unittest.mock import MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app.memory.context_budget import (
    BUDGET_THRESHOLD,
    check_budget,
    estimate_tokens,
    should_summarize,
)
from app.memory.summarizer import SummarizerService


class TestEstimateTokens:
    """estimate_tokens token 估算测试。"""

    def test_empty_messages_returns_zero(self):
        """
        验证空消息列表返回 0 token。
        """
        assert estimate_tokens([]) == 0

    def test_empty_messages_with_llm_returns_zero(self):
        """
        验证有 LLM 时空消息列表仍返回 0。
        """
        mock_llm = MagicMock()
        assert estimate_tokens([], llm=mock_llm) == 0

    def test_messages_returns_positive(self):
        """
        验证有消息时返回正数 token 估算。
        """
        messages = [HumanMessage(content="Hello world")]
        result = estimate_tokens(messages)
        assert result > 0

    def test_llm_tokenizer_used_when_available(self):
        """
        验证 LLM 自带 tokenizer 优先使用。
        """
        mock_llm = MagicMock()
        mock_llm.get_num_tokens_from_messages.return_value = 42

        messages = [HumanMessage(content="test")]
        result = estimate_tokens(messages, llm=mock_llm)

        assert result == 42
        mock_llm.get_num_tokens_from_messages.assert_called_once_with(messages)

    def test_fallback_when_llm_raises(self):
        """
        验证 LLM tokenizer 失败时回退到字符估算。
        """
        mock_llm = MagicMock()
        mock_llm.get_num_tokens_from_messages.side_effect = RuntimeError("fail")

        messages = [HumanMessage(content="Hello world!")]
        result = estimate_tokens(messages, llm=mock_llm)
        assert result > 0

    def test_long_content_more_tokens(self):
        """
        验证长内容比短内容估算出更多 token。
        """
        short = [HumanMessage(content="Hi")]
        long = [HumanMessage(content="A" * 1000)]
        assert estimate_tokens(long) > estimate_tokens(short)


class TestCheckBudget:
    """check_budget 预算检查测试。"""

    def test_below_threshold_returns_false(self):
        """
        验证 token 数 < 80% 预算时返回 False。
        """
        # 空消息列表，token 数为 0，不超过任何正预算
        assert check_budget([], budget=1000) is False

    def test_above_threshold_returns_true(self):
        """
        验证 token 数 >= 80% 预算时返回 True。
        """
        # 使用 mock LLM 返回固定 token 数
        mock_llm = MagicMock()
        mock_llm.get_num_tokens_from_messages.return_value = 850

        messages = [HumanMessage(content="test")]
        # budget=1000, 80% = 800, tokens=850 >= 800 → True
        assert check_budget(messages, budget=1000, llm=mock_llm) is True

    def test_exactly_at_threshold_returns_true(self):
        """
        验证刚好到达阈值时返回 True。
        """
        mock_llm = MagicMock()
        mock_llm.get_num_tokens_from_messages.return_value = 800

        messages = [HumanMessage(content="test")]
        assert check_budget(messages, budget=1000, llm=mock_llm) is True

    def test_zero_budget_returns_false(self):
        """
        验证预算为 0 时始终返回 False（表示不限制）。
        """
        assert check_budget([HumanMessage(content="x" * 10000)], budget=0) is False


class TestShouldSummarize:
    """should_summarize 综合判断测试。"""

    def test_few_messages_returns_false(self):
        """
        验证消息数少于 4 条时不触发 summarize。
        """
        messages = [
            SystemMessage(content="system"),
            HumanMessage(content="hi"),
            AIMessage(content="hello"),
        ]
        assert should_summarize(messages, budget=10) is False

    def test_enough_messages_but_under_budget(self):
        """
        验证消息数够但预算未超时不触发 summarize。
        """
        messages = [
            HumanMessage(content=f"msg {i}")
            for i in range(10)
        ]
        # 预算很大，不会超限
        assert should_summarize(messages, budget=100000) is False

    def test_enough_messages_and_over_budget(self):
        """
        验证消息数够且超预算时触发 summarize。
        """
        mock_llm = MagicMock()
        mock_llm.get_num_tokens_from_messages.return_value = 900

        messages = [HumanMessage(content=f"msg {i}") for i in range(10)]
        # budget=1000, 80%=800, tokens=900 >= 800, messages > 4 → True
        assert should_summarize(messages, budget=1000, llm=mock_llm) is True


class TestSummarizerService:
    """SummarizerService 摘要服务测试。"""

    @pytest.fixture
    def svc(self) -> SummarizerService:
        return SummarizerService()

    def test_summarize_with_mock_llm(self, svc):
        """
        验证调用 LLM 生成摘要。
        """
        mock_llm = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "用户要求实现二分查找，已完成代码编写。"
        mock_llm.invoke.return_value = mock_response

        messages = [
            HumanMessage(content="帮我写一个 Python 二分查找"),
            AIMessage(content="好的，我来实现"),
            ToolMessage(content="文件已写入", tool_call_id="tc1"),
            AIMessage(content="完成"),
        ]
        result = svc.summarize(messages, mock_llm)
        assert "二分查找" in result
        mock_llm.invoke.assert_called_once()

    def test_summarize_returns_fallback_on_llm_failure(self, svc):
        """
        验证 LLM 失败时返回 fallback 摘要。
        """
        mock_llm = MagicMock()
        mock_llm.invoke.side_effect = RuntimeError("API error")

        messages = [
            HumanMessage(content="测试消息"),
            AIMessage(content="回复内容"),
        ]
        result = svc.summarize(messages, mock_llm)
        # fallback 应包含最后一条消息
        assert len(result) > 0

    def test_summarize_empty_messages(self, svc):
        """
        验证空消息列表返回空字符串。
        """
        mock_llm = MagicMock()
        result = svc.summarize([], mock_llm)
        assert result == ""

    def test_split_messages_preserves_recent(self, svc):
        """
        验证消息分割保留最近 2 轮（4 条）消息。
        """
        messages = [HumanMessage(content=f"msg {i}") for i in range(10)]
        old, recent = svc.split_messages(messages)

        assert len(recent) == 4  # 2 轮 × 2 条
        assert len(old) == 6
        # 最近消息应该是列表末尾的
        assert recent[0].content == "msg 6"

    def test_split_messages_few_messages(self, svc):
        """
        验证消息数少于保留数时全部分到 recent。
        """
        messages = [HumanMessage(content="msg 1"), AIMessage(content="msg 2")]
        old, recent = svc.split_messages(messages)
        assert len(old) == 0
        assert len(recent) == 2

    def test_build_compressed_messages(self, svc):
        """
        验证压缩后的消息列表包含摘要 + 最近消息。
        """
        summary = "用户要求实现二分查找"
        recent = [
            HumanMessage(content="测试"),
            AIMessage(content="通过"),
        ]
        result = svc.build_compressed_messages(summary, recent)

        # 第一条应为摘要的 SystemMessage
        assert isinstance(result[0], SystemMessage)
        assert "二分查找" in result[0].content
        assert len(result) == 3  # 1 摘要 + 2 最近

    def test_build_compressed_messages_empty_summary(self, svc):
        """
        验证空摘要时不插入摘要消息。
        """
        recent = [HumanMessage(content="test")]
        result = svc.build_compressed_messages("", recent)
        assert len(result) == 1
        assert isinstance(result[0], HumanMessage)
