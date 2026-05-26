"""
消息持久化服务。

将 LangGraph 消息流（ReAct 和 Supervisor 图）持久化到 agent_messages 表，
为 P7 summarizer 和 P8 Memory Agent 提供完整的消息历史数据。
采用 best-effort 写入模式，DB 失败不阻断推理。
"""

import logging
import uuid

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from sqlalchemy.orm import Session

from app.models.agent_message import AgentMessage, MessageRole

logger = logging.getLogger(__name__)

# 消息类型到 MessageRole 的映射表
_MESSAGE_ROLE_MAP: dict[type[BaseMessage], MessageRole] = {
    HumanMessage: MessageRole.human,
    AIMessage: MessageRole.ai,
    SystemMessage: MessageRole.system,
    ToolMessage: MessageRole.tool,
}


class MessagePersistenceService:
    """
    功能：
        将 LangGraph 消息流持久化到 agent_messages 表。

    为 P7 summarizer 和 P8 Memory Agent 提供完整的消息历史数据。
    采用 best-effort 写入模式，DB 失败不阻断推理。

    示例：
        >>> svc = MessagePersistenceService()
        >>> svc.persist_messages(
        ...     session, [AIMessage(content="hello")],
        ...     run_id="abc-123", agent_name="builder",
        ... )
    """

    def persist_messages(
        self,
        session: Session,
        messages: list[BaseMessage],
        run_id: str,
        agent_name: str,
        task_id: str | None = None,
    ) -> None:
        """
        功能：
            批量将 LangChain 消息写入 agent_messages 表。

        参数：
            session: SQLAlchemy 数据库会话。
            messages: LangChain BaseMessage 列表。
            run_id: Run UUID 字符串。
            agent_name: 产生消息的 Agent 名称。
            task_id: 关联的子任务 UUID 字符串（可选）。

        异常：
            无。写入失败仅记录警告日志，不抛出异常。

        示例：
            >>> svc.persist_messages(
            ...     session,
            ...     [HumanMessage(content="你好"), AIMessage(content="你好！")],
            ...     run_id="550e8400-e29b-41d4-a716-446655440000",
            ...     agent_name="react_agent",
            ... )
        """
        # 空消息列表直接返回，不触发 DB 操作
        if not messages:
            return

        # 解析 UUID，格式无效时仅记录警告并返回
        try:
            run_uuid = uuid.UUID(run_id)
            task_uuid = uuid.UUID(task_id) if task_id else None
        except (ValueError, AttributeError, TypeError):
            logger.warning(
                "run_id 或 task_id 格式无效（不影响推理）: run_id=%s, task_id=%s",
                run_id, task_id,
            )
            return

        for message in messages:
            try:
                role = self._resolve_role(message)
                metadata_json = self._extract_metadata(message)

                record = AgentMessage(
                    run_id=run_uuid,
                    task_id=task_uuid,
                    role=role,
                    content=message.content,
                    agent_name=agent_name,
                    metadata_json=metadata_json,
                )
                session.add(record)
            except Exception:
                # 单条消息写入失败不影响其他消息，仅记录警告
                logger.warning(
                    "单条消息持久化失败（不影响其余消息）: role=%s, agent=%s",
                    type(message).__name__,
                    agent_name,
                    exc_info=True,
                )

        # 批量提交所有消息
        try:
            session.commit()
        except Exception:
            logger.warning(
                "消息批量提交失败（不影响推理）: agent=%s, count=%d",
                agent_name,
                len(messages),
                exc_info=True,
            )
            session.rollback()

    def _resolve_role(self, message: BaseMessage) -> MessageRole:
        """
        功能：
            根据消息类型映射为对应的 MessageRole 枚举值。

        参数：
            message: LangChain BaseMessage 实例。

        返回：
            MessageRole: 对应的消息角色枚举。

        异常：
            ValueError: 遇到不支持的消息类型时抛出。

        示例：
            >>> svc._resolve_role(AIMessage(content="hi"))
            <MessageRole.ai: 'ai'>
        """
        for msg_type, role in _MESSAGE_ROLE_MAP.items():
            if isinstance(message, msg_type):
                return role
        # 不支持的消息类型默认当作 ai 处理，避免中断写入
        logger.warning(
            "未识别的消息类型 %s，默认按 ai 角色写入",
            type(message).__name__,
        )
        return MessageRole.ai

    def _extract_metadata(self, message: BaseMessage) -> dict | None:
        """
        功能：
            从消息中提取需要存储的元数据。

        AIMessage 提取 tool_calls 信息，
        ToolMessage 提取 tool_call_id 和 tool_name。

        参数：
            message: LangChain BaseMessage 实例。

        返回：
            dict | None: 元数据字典，无额外信息时返回 None。

        示例：
            >>> svc._extract_metadata(AIMessage(content="", tool_calls=[...]))
            {'tool_calls': [...]}
            >>> svc._extract_metadata(ToolMessage(content="", tool_call_id="tc1"))
            {'tool_call_id': 'tc1'}
        """
        metadata: dict = {}

        if isinstance(message, AIMessage) and message.tool_calls:
            metadata["tool_calls"] = message.tool_calls

        if isinstance(message, ToolMessage):
            metadata["tool_call_id"] = message.tool_call_id
            # tool_name 存储在 name 属性中
            if message.name:
                metadata["tool_name"] = message.name

        return metadata if metadata else None


# 模块级单例，与 event_bus、registry 等已有模式一致
message_persistence = MessagePersistenceService()
