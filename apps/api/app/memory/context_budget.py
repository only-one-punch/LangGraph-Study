"""
上下文预算管理模块。

基于 token 估算实现 context budget 机制，
当消息总量超过预算 80% 时触发 summarizer 压缩旧消息，
防止子 Agent 的消息列表超出 LLM context window。
"""

import logging

from langchain_core.messages import BaseMessage

logger = logging.getLogger(__name__)

# 默认上下文预算（token 数），约为 GPT-4o 128K 的 3%
DEFAULT_CONTEXT_BUDGET: int = 4000

# 触发 summarize 的阈值比例（80%）
BUDGET_THRESHOLD: float = 0.8

# 压缩时保留最近的消息轮数（不参与压缩）
KEEP_RECENT_ROUNDS: int = 2


def estimate_tokens(messages: list[BaseMessage], llm=None) -> int:
    """
    功能：
        估算消息列表的总 token 数。

    优先使用 ChatOpenAI 实例自带的 tokenizer 估算，
    回退到基于字符数的粗略估算（每 4 字符约 1 token）。

    参数：
        messages: LangChain BaseMessage 列表。
        llm: ChatOpenAI 实例（可选），用于精确估算。

    返回：
        int: 估算的 token 总数。

    示例：
        >>> estimate_tokens([], llm=None)
        0
        >>> estimate_tokens([HumanMessage(content="Hello")], llm=None)
        2
    """
    if not messages:
        return 0

    # 尝试使用 LLM 自带的 tokenizer 精确估算
    if llm is not None:
        try:
            return llm.get_num_tokens_from_messages(messages)
        except Exception:
            logger.debug("LLM tokenizer 估算失败，回退到字符估算")

    # 回退方案：每 4 字符约 1 token
    total_chars = sum(len(msg.content) if msg.content else 0 for msg in messages)
    return max(1, total_chars // 4)


def check_budget(
    messages: list[BaseMessage],
    budget: int,
    llm=None,
) -> bool:
    """
    功能：
        检查消息是否超过上下文预算阈值。

    当估算 token 数 >= budget × 80% 时返回 True，
    表示需要触发 summarizer 压缩。

    参数：
        messages: 当前消息列表。
        budget: 该 Agent 的上下文预算（token 数）。
        llm: ChatOpenAI 实例（可选）。

    返回：
        bool: True 表示超预算需压缩，False 表示仍在预算内。

    示例：
        >>> check_budget([], budget=4000)
        False
        >>> check_budget(long_messages, budget=100)
        True
    """
    if budget <= 0:
        return False

    tokens = estimate_tokens(messages, llm=llm)
    threshold = int(budget * BUDGET_THRESHOLD)
    return tokens >= threshold


def should_summarize(
    messages: list[BaseMessage],
    budget: int,
    llm=None,
) -> bool:
    """
    功能：
        判断是否需要执行 summarizer。

    综合检查预算超限和消息数量：
    - 消息数少于 KEEP_RECENT_ROUNDS × 2 时无需压缩
    - 预算未超 80% 时无需压缩

    参数：
        messages: 当前消息列表。
        budget: 上下文预算（token 数）。
        llm: ChatOpenAI 实例（可选）。

    返回：
        bool: True 表示需要执行 summarizer。
    """
    # 消息太少时不压缩，避免信息丢失
    min_messages = KEEP_RECENT_ROUNDS * 2
    if len(messages) <= min_messages:
        return False

    return check_budget(messages, budget, llm=llm)
