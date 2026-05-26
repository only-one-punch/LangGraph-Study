"""
消息摘要压缩模块。

当子 Agent 的消息超过上下文预算 80% 时，
调用 LLM 将旧消息压缩为摘要，替换原始消息列表，
保留最近 2 轮消息以确保推理连续性。
"""

import logging
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from app.memory.context_budget import KEEP_RECENT_ROUNDS

logger = logging.getLogger(__name__)

# Summarizer 的系统提示词
SUMMARIZER_SYSTEM_PROMPT = (
    "你是一个消息摘要助手。请将以下对话历史压缩为一段简洁的摘要，"
    "保留关键信息、决策和结论。摘要应包含：\n"
    "1. 用户的核心需求\n"
    "2. 已完成的关键步骤和结果\n"
    "3. 未完成的事项（如有）\n"
    "4. 重要的中间结论和发现\n\n"
    "用中文输出，控制在 300 字以内。"
)


class SummarizerService:
    """
    功能：
        消息摘要压缩服务。

    调用 LLM 将旧消息列表压缩为摘要文本，
    用于替换超出上下文预算的旧消息，保持推理连续性。
    """

    def summarize(
        self,
        messages: list[BaseMessage],
        llm: Any,
    ) -> str:
        """
        功能：
            将消息列表压缩为摘要文本。

        调用 LLM 对所有输入消息进行摘要提取，
        失败时返回最后一条消息的内容作为 fallback。

        参数：
            messages: 需要压缩的旧消息列表。
            llm: ChatOpenAI 实例，用于生成摘要。

        返回：
            str: 压缩后的摘要文本。LLM 调用失败时返回 fallback 摘要。
        """
        if not messages:
            return ""

        # 构建摘要请求消息
        conversation_text = self._format_messages(messages)
        summary_messages = [
            SystemMessage(content=SUMMARIZER_SYSTEM_PROMPT),
            HumanMessage(content=f"请压缩以下对话历史：\n\n{conversation_text}"),
        ]

        try:
            response = llm.invoke(summary_messages)
            summary = response.content if response.content else ""
            if summary:
                logger.info(
                    "消息摘要生成成功：原始 %d 条消息 → %d 字符摘要",
                    len(messages), len(summary),
                )
                return summary
            logger.warning("LLM 返回空摘要，使用 fallback")
        except Exception:
            logger.warning("摘要生成失败，使用 fallback", exc_info=True)

        # Fallback：取最后一条有内容的消息作为摘要
        return self._fallback_summary(messages)

    def split_messages(
        self,
        messages: list[BaseMessage],
    ) -> tuple[list[BaseMessage], list[BaseMessage]]:
        """
        功能：
            将消息列表分为旧消息（待压缩）和最近消息（保留）。

        保留最近 KEEP_RECENT_ROUNDS 轮消息（每轮 = human + ai），
        其余作为旧消息返回给 summarizer 压缩。

        参数：
            messages: 完整消息列表。

        返回：
            tuple[list[BaseMessage], list[BaseMessage]]:
                (旧消息列表, 最近消息列表)。
        """
        # 保留最近 KEEP_RECENT_ROUNDS 轮（每轮约 2 条消息）
        keep_count = KEEP_RECENT_ROUNDS * 2
        if len(messages) <= keep_count:
            return [], messages

        split_index = len(messages) - keep_count
        return messages[:split_index], messages[split_index:]

    def build_compressed_messages(
        self,
        summary: str,
        recent_messages: list[BaseMessage],
    ) -> list[BaseMessage]:
        """
        功能：
            用摘要替换旧消息，与最近消息合并为新消息列表。

        参数：
            summary: 压缩后的摘要文本。
            recent_messages: 需保留的最近消息列表。

        返回：
            list[BaseMessage]: 压缩后的完整消息列表。
        """
        compressed = []

        # 摘要作为 SystemMessage 插入开头
        if summary:
            compressed.append(
                SystemMessage(content=f"[对话历史摘要]\n{summary}")
            )

        # 追加最近的消息
        compressed.extend(recent_messages)
        return compressed

    def _format_messages(self, messages: list[BaseMessage]) -> str:
        """
        功能：
            将消息列表格式化为可读文本，供 LLM 生成摘要。

        参数：
            messages: 消息列表。

        返回：
            str: 格式化后的对话文本。
        """
        lines = []
        for msg in messages:
            role = "未知"
            if isinstance(msg, SystemMessage):
                role = "系统"
            elif isinstance(msg, HumanMessage):
                role = "用户"
            elif isinstance(msg, AIMessage):
                role = "助手"
            else:
                role = "工具"

            content = msg.content[:500] if msg.content else ""
            if content:
                lines.append(f"[{role}] {content}")

        return "\n".join(lines)

    def _fallback_summary(self, messages: list[BaseMessage]) -> str:
        """
        功能：
            LLM 摘要失败时的 fallback 方案。

        取最后 3 条有内容的消息拼接作为简易摘要。

        参数：
            messages: 原始消息列表。

        返回：
            str: fallback 摘要文本。
        """
        parts = []
        for msg in reversed(messages):
            if msg.content and len(parts) < 3:
                parts.insert(0, msg.content[:200])
        return " | ".join(parts) if parts else ""


# 模块级单例
summarizer_service = SummarizerService()
