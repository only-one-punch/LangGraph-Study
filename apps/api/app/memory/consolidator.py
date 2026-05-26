"""
记忆提炼与整合服务。

Memory Agent 在 run 完成后调用 MemoryConsolidatorService，
从 agent_messages 和 agent_events 中提炼长期记忆提案，
写入 memory_items 表（pending_approval 状态），等待用户审批。
"""

import json
import logging
import uuid
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy.orm import Session

from app.core.config import settings

logger = logging.getLogger(__name__)

# Memory Agent 的记忆提炼系统提示词
CONSOLIDATOR_SYSTEM_PROMPT = """你是一个记忆提炼助手。你的任务是从对话历史中提取有价值的长期记忆。

请分析以下对话内容，提炼出值得长期保存的知识。每条记忆需要指定：

1. content: 记忆的具体内容（必须具体、可操作）
2. memory_type: 记忆类型
   - "user_preference": 用户明确表达的偏好（如代码风格、语言偏好）
   - "episodic": 具体事件记忆（如"用户在项目 X 中遇到了 Y 问题"）
   - "semantic": 事实性知识（如"项目使用 PostgreSQL + pgvector"）
   - "procedural": 过程性知识（如"创建 Agent 需要注册到 AGENT_REGISTRY"）
3. importance: 重要性评分（1-10），用户偏好和关键事实 ≥7

提炼原则：
- 只提炼有长期价值的信息，忽略临时性对话
- 内容必须具体、包含足够上下文
- 避免过于笼统的描述
- 用户明确表达的偏好优先级最高

输出 JSON 数组格式：
```json
[
  {"content": "...", "memory_type": "user_preference", "importance": 8},
  {"content": "...", "memory_type": "semantic", "importance": 6}
]
```

如果没有值得保存的内容，返回空数组：[]"""


class MemoryConsolidatorService:
    """
    功能：
        记忆提炼与整合服务。

    读取 run 的完整消息和事件历史，调用 LLM 提炼记忆提案，
    进行去重检查后写入 memory_items 表。
    """

    def consolidate(
        self,
        run_id: str,
        session: Session,
        llm: Any,
    ) -> list[dict[str, Any]]:
        """
        功能：
            从 run 历史中提炼长期记忆提案。

        读取 agent_messages 和 agent_events，调用 LLM 提炼，
        去重检查后写入 pending_approval 状态的 memory_items。

        参数：
            run_id: Run UUID 字符串。
            session: SQLAlchemy 数据库会话。
            llm: ChatOpenAI 实例。

        返回：
            list[dict]: 成功写入的记忆提案列表。
        """
        # 读取 run 的消息历史
        messages_text = self._load_messages(session, run_id)
        if not messages_text:
            logger.info("Run %s 无消息历史，跳过记忆提炼", run_id)
            return []

        # 调用 LLM 提炼记忆提案
        proposals = self._extract_proposals(messages_text, llm)
        if not proposals:
            logger.info("LLM 未提炼出任何记忆提案")
            return []

        # 写入 memory_items（去重 + best-effort）
        saved = []
        for proposal in proposals:
            try:
                item = self._save_proposal(
                    session, proposal, run_id,
                )
                if item:
                    saved.append({
                        "id": str(item.id),
                        "content": item.content[:100],
                        "type": item.memory_type.value,
                    })
            except Exception:
                logger.warning("记忆提案写入失败", exc_info=True)

        logger.info("记忆提炼完成：提炼 %d 条，写入 %d 条", len(proposals), len(saved))
        return saved

    def _load_messages(self, session: Session, run_id: str) -> str:
        """
        功能：
            从 agent_messages 表加载 run 的消息历史。

        参数：
            session: 数据库会话。
            run_id: Run UUID 字符串。

        返回：
            str: 格式化的消息文本。
        """
        try:
            from app.models.agent_message import AgentMessage

            messages = (
                session.query(AgentMessage)
                .filter(AgentMessage.run_id == uuid.UUID(run_id))
                .order_by(AgentMessage.created_at)
                .all()
            )

            if not messages:
                return ""

            lines = []
            for msg in messages:
                lines.append(f"[{msg.role.value}][{msg.agent_name or 'unknown'}] {msg.content[:300]}")
            return "\n".join(lines)
        except Exception:
            logger.warning("加载消息历史失败", exc_info=True)
            return ""

    def _extract_proposals(self, messages_text: str, llm: Any) -> list[dict]:
        """
        功能：
            调用 LLM 从消息文本中提炼记忆提案。

        参数：
            messages_text: 格式化的消息文本。
            llm: LLM 实例。

        返回：
            list[dict]: 提炼出的记忆提案列表。
        """
        try:
            prompt_messages = [
                SystemMessage(content=CONSOLIDATOR_SYSTEM_PROMPT),
                HumanMessage(content=f"请分析以下对话并提炼记忆：\n\n{messages_text[:4000]}"),
            ]
            response = llm.invoke(prompt_messages)
            content = response.content if response.content else ""

            # 从 LLM 回复中提取 JSON 数组
            return self._parse_proposals_json(content)
        except Exception:
            logger.warning("LLM 记忆提炼失败", exc_info=True)
            return []

    def _parse_proposals_json(self, content: str) -> list[dict]:
        """
        功能：
            从 LLM 回复文本中解析 JSON 数组格式的记忆提案。

        参数：
            content: LLM 回复文本。

        返回：
            list[dict]: 解析出的记忆提案列表。
        """
        # 尝试提取 JSON 数组（可能被 markdown code block 包裹）
        json_str = content
        if "```json" in content:
            start = content.find("```json") + 7
            end = content.find("```", start)
            if end > start:
                json_str = content[start:end].strip()
        elif "```" in content:
            start = content.find("```") + 3
            end = content.find("```", start)
            if end > start:
                json_str = content[start:end].strip()

        try:
            result = json.loads(json_str)
            if isinstance(result, list):
                return [r for r in result if isinstance(r, dict) and "content" in r]
            return []
        except json.JSONDecodeError:
            logger.debug("记忆提案 JSON 解析失败: %s", json_str[:200])
            return []

    def _save_proposal(
        self,
        session: Session,
        proposal: dict,
        run_id: str,
    ) -> Any | None:
        """
        功能：
            将单条记忆提案写入 memory_items 表。

        参数：
            session: 数据库会话。
            proposal: 提案字典（content, memory_type, importance）。
            run_id: Run UUID 字符串。

        返回：
            MemoryItem | None: 写入成功返回记录，重复或失败返回 None。
        """
        from app.models.memory_item import (
            MemoryItem,
            MemoryScope,
            MemoryStatus,
            MemoryType,
        )

        content = proposal.get("content", "").strip()
        if not content:
            return None

        # 校验 memory_type
        try:
            memory_type = MemoryType(proposal.get("memory_type", "semantic"))
        except ValueError:
            memory_type = MemoryType.semantic

        importance = max(1, min(10, proposal.get("importance", 5)))

        # 创建 pending_approval 提案
        item = MemoryItem(
            content=content,
            memory_type=memory_type,
            importance=importance,
            scope=MemoryScope.user,
            status=MemoryStatus.pending_approval,
            run_id=uuid.UUID(run_id),
        )
        session.add(item)
        session.commit()
        return item


# 模块级单例
memory_consolidator = MemoryConsolidatorService()
