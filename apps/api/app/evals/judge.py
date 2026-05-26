"""
LLM-as-a-Judge 评判模块。

使用 LLM 对 Agent Run 的最终输出进行质量评分，
从完整性、准确性、结构化三个维度打分（0-10）。
当 LLM 调用失败时返回默认值 5.0，确保评估流程不中断。
"""

import logging
import uuid

from sqlalchemy.orm import Session

from app.models.agent_event import AgentEvent

logger = logging.getLogger(__name__)

# Judge 评分默认值，LLM 调用失败时使用
DEFAULT_QUALITY_SCORE = 5.0

# Judge 评分系统提示，要求从三个维度打分
JUDGE_SYSTEM_PROMPT = """你是一个专业的 AI Agent 输出质量评估专家。
你需要对 Agent 的最终输出进行质量评分。

请从以下三个维度进行评估：
1. 完整性（0-10）：输出是否完整回答了用户的问题，是否遗漏关键信息。
2. 准确性（0-10）：输出的内容是否准确，是否存在事实错误或逻辑问题。
3. 结构化（0-10）：输出是否结构清晰、格式规范，是否易于理解。

请先分析每个维度的得分，然后给出总分（三个维度的平均值）。

你必须严格按以下 JSON 格式返回，不要包含任何其他内容：
{"completeness": <分数>, "accuracy": <分数>, "structure": <分数>, "total": <总分>}"""

JUDGE_USER_PROMPT_TEMPLATE = """请评估以下 Agent 输出的质量：

---
{output_content}
---

请按 JSON 格式返回评分。"""


def judge_report_quality(db: Session, run_id: uuid.UUID) -> float:
    """
    使用 LLM 评估 Agent Run 最终输出的质量。

    从 agent_events 中查找最后一个 supervisor 事件的内容作为评估对象，
    调用 LLM 进行三维度打分（完整性、准确性、结构化），
    返回 0-10 的综合评分。

    如果 LLM 调用失败或找不到输出内容，返回默认值 5.0，
    确保评估流程不因评判环节异常而中断。

    参数：
        db: 数据库会话。
        run_id: Agent Run 的 UUID。

    返回：
        float: 质量评分，范围 0-10，失败时返回 5.0。
    """
    # 获取 Agent Run 的最终输出内容
    output_content = _get_final_output(db, run_id)

    if not output_content:
        logger.warning("未找到 run_id=%s 的最终输出，使用默认评分", run_id)
        return DEFAULT_QUALITY_SCORE

    # 调用 LLM 进行评分
    try:
        score = _call_llm_judge(output_content)
        return score
    except Exception as e:
        logger.error(
            "LLM Judge 调用失败，run_id=%s，使用默认评分: %s", run_id, e
        )
        return DEFAULT_QUALITY_SCORE


def _get_final_output(db: Session, run_id: uuid.UUID) -> str | None:
    """
    从 agent_events 中提取 Agent Run 的最终输出内容。

    查找最后一个 agent_name 为 supervisor 或包含 supervisor 关键词的事件，
    从其 data 字段中提取内容。支持多种 data 结构：
    - data.content
    - data.final_answer
    - data.message
    - data 本身为字符串

    参数：
        db: 数据库会话。
        run_id: Agent Run 的 UUID。

    返回：
        str | None: 最终输出内容，未找到则返回 None。
    """
    # 查找最后一个 supervisor 相关事件
    last_event = (
        db.query(AgentEvent)
        .filter(
            AgentEvent.run_id == run_id,
            AgentEvent.agent_name.ilike("%supervisor%"),
        )
        .order_by(AgentEvent.sequence.desc())
        .first()
    )

    if last_event is None:
        # 回退：查找最后一个事件的数据
        last_event = (
            db.query(AgentEvent)
            .filter(AgentEvent.run_id == run_id)
            .order_by(AgentEvent.sequence.desc())
            .first()
        )

    if last_event is None or last_event.data is None:
        return None

    # 从事件 data 中提取文本内容
    data = last_event.data
    if isinstance(data, str):
        return data

    # 尝试从 data 的各个字段中提取内容
    for key in ("content", "final_answer", "message", "text", "output"):
        value = data.get(key)
        if value and isinstance(value, str):
            return value

    # 如果 data 中没有明确的文本字段，将整个 data 转为字符串
    return str(data)


def _call_llm_judge(output_content: str) -> float:
    """
    调用 LLM 进行质量评分。

    使用项目配置的 LLM（DashScope/OpenAI 兼容接口），
    发送评分 prompt 并解析返回的 JSON 格式评分。

    参数：
        output_content: 要评估的 Agent 输出文本。

    返回：
        float: 质量评分，范围 0-10。

    异常：
        LLM 调用或解析失败时向上传播异常，由调用方处理。
    """
    import json

    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI

    from app.core.config import settings

    # 构建 LLM 实例，复用项目现有的配置模式
    llm_kwargs: dict = {
        "model": settings.openai_model,
        "api_key": settings.openai_api_key,
        "temperature": 0.1,  # 评分需要低温度保证稳定性
    }
    if settings.openai_base_url:
        llm_kwargs["base_url"] = settings.openai_base_url

    llm = ChatOpenAI(**llm_kwargs)

    # 构建评分消息
    messages = [
        SystemMessage(content=JUDGE_SYSTEM_PROMPT),
        HumanMessage(
            content=JUDGE_USER_PROMPT_TEMPLATE.format(
                output_content=output_content[:4000]  # 限制长度避免超出 token 限制
            )
        ),
    ]

    # 调用 LLM 并解析返回
    response = llm.invoke(messages)
    response_text = response.content.strip()

    # 尝试从响应中提取 JSON（兼容 markdown code block 包裹）
    json_str = _extract_json_from_response(response_text)
    result = json.loads(json_str)

    total_score = float(result.get("total", DEFAULT_QUALITY_SCORE))
    # 确保评分在 0-10 范围内
    return max(0.0, min(10.0, total_score))


def _extract_json_from_response(text: str) -> str:
    """
    从 LLM 响应中提取 JSON 字符串。

    LLM 可能返回纯 JSON 或被 markdown code block 包裹的 JSON，
    此函数处理两种情况。

    参数：
        text: LLM 的原始响应文本。

    返回：
        str: 提取的 JSON 字符串。
    """
    import re

    # 尝试提取 markdown code block 中的 JSON
    pattern = r"```(?:json)?\s*\n?(.*?)\n?\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()

    # 尝试提取花括号包裹的 JSON
    pattern = r"\{[^{}]*\}"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(0).strip()

    # 直接返回原文
    return text
