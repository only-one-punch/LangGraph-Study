"""
MessagePersistenceService 单元与集成测试。

验证消息持久化服务的核心功能：
- AIMessage 写入 agent_messages，role="ai"
- ToolMessage 写入 agent_messages，role="tool"
- SystemMessage + HumanMessage 在 execute_task 中写入
- 空消息列表不触发写入
- DB 写入失败仅记录警告，不抛异常
- 完整 ReAct 循环后产生 human → ai → tool → ai 四条记录
"""

import uuid
from unittest.mock import MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models.agent_message import AgentMessage, MessageRole
from app.models.agent_run import AgentRun
from app.memory.message_persistence import MessagePersistenceService, message_persistence
from app.core.constants import DEMO_USER_ID


@pytest.fixture
def integration_db(engine, tables):
    """
    创建集成测试数据库会话。

    复用 conftest.py 的 session-scoped engine 和 tables fixture，
    确保 DEMO_USER_ID 存在且表结构完整。使用 autocommit=False
    让被测代码的 session.commit() 正常工作。

    返回：
        Generator[Session]: 测试数据库会话。
    """
    from app.models.user import User

    import app.models  # noqa: F401

    IntegrationSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = IntegrationSession()

    # 确保 demo user 存在（AgentRun 有 FK 约束）
    existing = session.query(User).filter(User.id == DEMO_USER_ID).first()
    if existing is None:
        session.add(User(id=DEMO_USER_ID, username="demo_user", email="demo@example.com"))
        session.commit()

    yield session

    # 清理测试数据：按外键依赖顺序删除
    try:
        session.query(AgentMessage).delete(synchronize_session=False)
        session.query(AgentRun).filter(
            AgentRun.user_id == DEMO_USER_ID
        ).delete(synchronize_session=False)
        session.commit()
    except Exception:
        session.rollback()
    finally:
        session.close()


@pytest.fixture
def svc() -> MessagePersistenceService:
    """
    提供消息持久化服务实例。

    返回：
        MessagePersistenceService: 服务实例。
    """
    return MessagePersistenceService()


def _make_run_id() -> str:
    """生成测试用的 run_id 字符串。"""
    return str(uuid.uuid4())


def _make_task_id() -> str:
    """生成测试用的 task_id 字符串。"""
    return str(uuid.uuid4())


class TestPersistAIMessage:
    """AIMessage 持久化测试。"""

    def test_ai_message_calls_session_add_with_correct_record(self, svc):
        """
        验证 AIMessage 调用 session.add 时传入正确的 AgentMessage 记录。

        纯文本 AIMessage 应创建 role=ai、content 正确的 AgentMessage，
        且 metadata_json 为 None。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()
        ai_msg = AIMessage(content="这是 AI 回复")

        svc.persist_messages(
            mock_session, [ai_msg], run_id, agent_name="react_agent",
        )

        # 验证 add 被调用
        mock_session.add.assert_called_once()
        # 验证 add 的参数是 AgentMessage 实例
        added_record = mock_session.add.call_args[0][0]
        assert isinstance(added_record, AgentMessage)
        assert added_record.role == MessageRole.ai
        assert added_record.content == "这是 AI 回复"
        assert added_record.agent_name == "react_agent"
        assert added_record.metadata_json is None

    def test_ai_message_with_tool_calls_stores_metadata(self, svc):
        """
        验证带 tool_calls 的 AIMessage 将 tool_calls 存入 metadata_json。

        当 AIMessage 包含 tool_calls 时，metadata_json 应包含
        tool_calls 列表。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()
        ai_msg = AIMessage(
            content="",
            tool_calls=[
                {"name": "docs.read", "args": {"path": "/test"}, "id": "tc_001"},
            ],
        )

        svc.persist_messages(
            mock_session, [ai_msg], run_id, agent_name="builder",
        )

        added_record = mock_session.add.call_args[0][0]
        assert added_record.metadata_json is not None
        assert "tool_calls" in added_record.metadata_json
        assert added_record.metadata_json["tool_calls"][0]["name"] == "docs.read"

    def test_ai_message_without_tool_calls_has_no_metadata(self, svc):
        """
        验证纯文本 AIMessage 的 metadata_json 为 None。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()
        ai_msg = AIMessage(content="纯文本回复")

        svc.persist_messages(
            mock_session, [ai_msg], run_id, agent_name="react_agent",
        )

        added_record = mock_session.add.call_args[0][0]
        assert added_record.metadata_json is None


class TestPersistToolMessage:
    """ToolMessage 持久化测试。"""

    def test_tool_message_persisted_with_correct_role(self, svc):
        """
        验证 ToolMessage 写入后 role 为 tool。

        ToolMessage 的 content、tool_call_id 应正确持久化到 metadata_json。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()
        tool_msg = ToolMessage(
            content="工具执行结果",
            tool_call_id="tc_001",
            name="docs.read",
        )

        svc.persist_messages(
            mock_session, [tool_msg], run_id, agent_name="react_agent",
        )

        added_record = mock_session.add.call_args[0][0]
        assert isinstance(added_record, AgentMessage)
        assert added_record.role == MessageRole.tool
        assert added_record.content == "工具执行结果"

    def test_tool_message_metadata_contains_tool_call_id(self, svc):
        """
        验证 ToolMessage 的 metadata_json 包含 tool_call_id 和 tool_name。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()
        tool_msg = ToolMessage(
            content="结果",
            tool_call_id="tc_002",
            name="sandbox.exec",
        )

        svc.persist_messages(
            mock_session, [tool_msg], run_id, agent_name="builder",
        )

        added_record = mock_session.add.call_args[0][0]
        assert added_record.metadata_json is not None
        assert added_record.metadata_json["tool_call_id"] == "tc_002"
        assert added_record.metadata_json["tool_name"] == "sandbox.exec"

    def test_tool_message_without_name_has_no_tool_name_metadata(self, svc):
        """
        验证无 name 属性的 ToolMessage 不包含 tool_name 元数据。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()
        tool_msg = ToolMessage(
            content="结果",
            tool_call_id="tc_003",
        )

        svc.persist_messages(
            mock_session, [tool_msg], run_id, agent_name="react_agent",
        )

        added_record = mock_session.add.call_args[0][0]
        assert "tool_call_id" in added_record.metadata_json
        assert "tool_name" not in added_record.metadata_json


class TestPersistSystemAndHumanMessage:
    """SystemMessage 和 HumanMessage 持久化测试（execute_task 场景）。"""

    def test_system_message_persisted_with_correct_role(self, svc):
        """
        验证 SystemMessage 写入后 role 为 system。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()
        sys_msg = SystemMessage(content="你是一个代码生成 Agent")

        svc.persist_messages(
            mock_session, [sys_msg], run_id, agent_name="builder",
        )

        added_record = mock_session.add.call_args[0][0]
        assert added_record.role == MessageRole.system
        assert added_record.content == "你是一个代码生成 Agent"

    def test_human_message_persisted_with_correct_role(self, svc):
        """
        验证 HumanMessage 写入后 role 为 human。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()
        human_msg = HumanMessage(content="帮我写一个二分查找")

        svc.persist_messages(
            mock_session, [human_msg], run_id, agent_name="builder",
        )

        added_record = mock_session.add.call_args[0][0]
        assert added_record.role == MessageRole.human
        assert added_record.content == "帮我写一个二分查找"

    def test_system_and_human_batch_persisted(self, svc):
        """
        验证 SystemMessage + HumanMessage 批量写入，agent_name 正确。

        模拟 execute_task 中子 Agent 初始消息的持久化场景，
        应产生两条 add 调用，agent_name 一致，task_id 正确关联。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()
        task_id = _make_task_id()
        messages = [
            SystemMessage(content="你是一个 Research Agent"),
            HumanMessage(content="调研 LangGraph 的最新进展"),
        ]

        svc.persist_messages(
            mock_session, messages, run_id,
            agent_name="researcher", task_id=task_id,
        )

        # add 应被调用两次
        assert mock_session.add.call_count == 2

        # 验证两条记录
        first_record = mock_session.add.call_args_list[0][0][0]
        second_record = mock_session.add.call_args_list[1][0][0]

        assert first_record.role == MessageRole.system
        assert second_record.role == MessageRole.human
        # 所有记录的 agent_name 应一致
        assert first_record.agent_name == "researcher"
        assert second_record.agent_name == "researcher"
        # task_id 应正确关联
        assert str(first_record.task_id) == task_id
        assert str(second_record.task_id) == task_id


class TestEmptyMessageList:
    """空消息列表边界情况测试。"""

    def test_empty_list_no_write(self, svc):
        """
        验证空消息列表不触发任何数据库写入。

        传入空列表时不应调用 session.add 或 session.commit。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()

        svc.persist_messages(
            mock_session, [], run_id, agent_name="react_agent",
        )

        mock_session.add.assert_not_called()
        mock_session.commit.assert_not_called()


class TestDBWriteFailure:
    """数据库写入失败容错测试。"""

    def test_db_failure_only_warning_no_exception(self, svc):
        """
        验证 DB 写入失败时仅记录警告，不抛出异常。

        模拟 session.commit() 抛出异常的场景，
        服务应捕获异常并仅记录警告日志，同时调用 rollback。
        """
        mock_session = MagicMock(spec=Session)
        mock_session.commit.side_effect = Exception("DB 连接断开")

        run_id = _make_run_id()
        messages = [AIMessage(content="测试消息")]

        # 不应抛出异常
        svc.persist_messages(
            mock_session, messages, run_id, agent_name="react_agent",
        )

        # commit 被调用过（虽然失败）
        mock_session.commit.assert_called_once()
        # rollback 被调用以清理失败的事务
        mock_session.rollback.assert_called_once()

    def test_single_message_failure_does_not_block_others(self, svc):
        """
        验证单条消息 add() 异常不影响其他消息的写入尝试。

        当 add() 在某条消息上失败时，仍应继续处理剩余消息，
        最后统一 commit。
        """
        call_count = {"n": 0}

        def side_effect_add(record):
            call_count["n"] += 1
            # 第一条消息 add 时模拟异常
            if call_count["n"] == 1:
                raise Exception("写入失败")

        mock_session = MagicMock(spec=Session)
        mock_session.add.side_effect = side_effect_add

        run_id = _make_run_id()
        messages = [
            HumanMessage(content="第一条"),
            AIMessage(content="第二条"),
        ]

        # 不应抛出异常
        svc.persist_messages(
            mock_session, messages, run_id, agent_name="react_agent",
        )

        # add 被调用了两次（两条消息都尝试了）
        assert mock_session.add.call_count == 2

    def test_rollback_called_on_commit_failure(self, svc):
        """
        验证 commit 失败后调用 rollback 清理事务。
        """
        mock_session = MagicMock(spec=Session)
        mock_session.commit.side_effect = RuntimeError("连接超时")

        run_id = _make_run_id()

        svc.persist_messages(
            mock_session,
            [AIMessage(content="触发 rollback")],
            run_id, agent_name="react_agent",
        )

        mock_session.rollback.assert_called_once()


class TestInvalidRunId:
    """无效 run_id 处理测试。"""

    def test_invalid_run_id_raises_no_exception(self, svc):
        """
        验证无效的 run_id 格式不会导致服务向调用方抛出异常。

        当 run_id 不是合法 UUID 字符串时，uuid.UUID() 会抛出 ValueError，
        但服务应通过 try/except 捕获并仅记录警告。
        """
        mock_session = MagicMock(spec=Session)
        messages = [AIMessage(content="测试")]

        # 无效 UUID 格式，不应抛出未捕获异常
        svc.persist_messages(
            mock_session, messages, "not-a-uuid", agent_name="react_agent",
        )

        # 由于 run_id 解析异常，add 和 commit 不应被调用
        mock_session.add.assert_not_called()
        mock_session.commit.assert_not_called()

    def test_invalid_task_id_raises_no_exception(self, svc):
        """
        验证无效的 task_id 格式不会导致服务向调用方抛出异常。
        """
        mock_session = MagicMock(spec=Session)
        messages = [AIMessage(content="测试")]

        # 有效 run_id，无效 task_id
        svc.persist_messages(
            mock_session, messages, _make_run_id(),
            agent_name="react_agent", task_id="bad-task-id",
        )

        # task_id 解析异常应被捕获，不应抛出到调用方
        mock_session.add.assert_not_called()
        mock_session.commit.assert_not_called()


class TestIntegrationReActCycle:
    """完整 ReAct 循环集成测试（基于 PostgreSQL 测试数据库）。"""

    def test_full_react_cycle_produces_four_records(self, integration_db):
        """
        验证完整 ReAct 循环后 agent_messages 包含 4 条记录。

        使用 integration_db fixture（PostgreSQL 测试数据库），
        模拟一次完整的 ReAct 循环：
        1. HumanMessage（用户输入）
        2. AIMessage（LLM 回复，带 tool_calls）
        3. ToolMessage（工具执行结果）
        4. AIMessage（LLM 最终回复）

        应产生 human → ai → tool → ai 四条记录，按顺序排列。
        """
        run_id = str(uuid.uuid4())

        # 创建关联的 AgentRun 记录（agent_messages 有 FK 约束）
        agent_run = AgentRun(
            id=uuid.UUID(run_id),
            user_id=DEMO_USER_ID,
            goal="测试消息持久化",
        )
        integration_db.add(agent_run)
        integration_db.commit()

        # 不传 task_id（agent_messages.task_id 有 FK 到 agent_tasks，
        # 测试中不创建 AgentTask 所以传 None）
        # Step 1: 用户输入
        human_msg = HumanMessage(content="帮我写一个 Python 二分查找")
        message_persistence.persist_messages(
            integration_db, [human_msg], run_id,
            agent_name="react_agent",
        )

        # Step 2: LLM 回复（带工具调用）
        ai_msg_1 = AIMessage(
            content="",
            tool_calls=[
                {"name": "sandbox.write_file", "args": {"path": "/tmp/binary_search.py"}, "id": "tc_1"},
            ],
        )
        message_persistence.persist_messages(
            integration_db, [ai_msg_1], run_id,
            agent_name="react_agent",
        )

        # Step 3: 工具执行结果
        tool_msg = ToolMessage(
            content="文件已写入 /tmp/binary_search.py",
            tool_call_id="tc_1",
            name="sandbox.write_file",
        )
        message_persistence.persist_messages(
            integration_db, [tool_msg], run_id,
            agent_name="react_agent",
        )

        # Step 4: LLM 最终回复
        ai_msg_2 = AIMessage(content="已完成 Python 二分查找的编写，代码已保存到 /tmp/binary_search.py")
        message_persistence.persist_messages(
            integration_db, [ai_msg_2], run_id,
            agent_name="react_agent",
        )

        # 验证：共 4 条记录
        records = (
            integration_db.query(AgentMessage)
            .filter(AgentMessage.run_id == uuid.UUID(run_id))
            .order_by(AgentMessage.created_at)
            .all()
        )
        assert len(records) == 4

        # 验证角色序列：human → ai → tool → ai
        assert records[0].role == MessageRole.human
        assert records[1].role == MessageRole.ai
        assert records[2].role == MessageRole.tool
        assert records[3].role == MessageRole.ai

        # 验证所有记录的 run_id 和 agent_name 一致
        for record in records:
            assert str(record.run_id) == run_id
            assert record.agent_name == "react_agent"
            assert record.task_id is None

        # 验证 AI(带 tool_calls) 的 metadata
        assert records[1].metadata_json is not None
        assert "tool_calls" in records[1].metadata_json

        # 验证 ToolMessage 的 metadata
        assert records[2].metadata_json is not None
        assert records[2].metadata_json["tool_call_id"] == "tc_1"
        assert records[2].metadata_json["tool_name"] == "sandbox.write_file"

        # 验证最终 AI 回复的 metadata 为 None（纯文本）
        assert records[3].metadata_json is None


class TestMultipleAgents:
    """多 Agent 并发写入测试。"""

    def test_multiple_agents_same_run(self, integration_db):
        """
        验证同一 run 下不同 Agent 的消息可以正确区分。

        使用 integration_db fixture（PostgreSQL 测试数据库），
        Supervisor 模式下同一 run 可能有多个子 Agent 产生消息，
        通过 agent_name 区分。
        """
        run_id = str(uuid.uuid4())

        # 创建关联的 AgentRun 记录
        agent_run = AgentRun(
            id=uuid.UUID(run_id),
            user_id=DEMO_USER_ID,
            goal="多 Agent 测试",
        )
        integration_db.add(agent_run)
        integration_db.commit()

        # Researcher 产生的消息
        message_persistence.persist_messages(
            integration_db,
            [HumanMessage(content="调研 LangGraph")],
            run_id, agent_name="researcher",
        )

        # Builder 产生的消息
        message_persistence.persist_messages(
            integration_db,
            [AIMessage(content="代码生成完毕")],
            run_id, agent_name="builder",
        )

        records = (
            integration_db.query(AgentMessage)
            .filter(AgentMessage.run_id == uuid.UUID(run_id))
            .order_by(AgentMessage.created_at)
            .all()
        )
        assert len(records) == 2
        assert records[0].agent_name == "researcher"
        assert records[0].role == MessageRole.human
        assert records[1].agent_name == "builder"
        assert records[1].role == MessageRole.ai

    def test_task_id_optional(self, svc):
        """
        验证 task_id 为 None 时消息仍能正常写入。

        task_id 为 None 时 AgentMessage 的 task_id 字段应为 None。
        """
        mock_session = MagicMock(spec=Session)
        run_id = _make_run_id()
        messages = [AIMessage(content="无 task_id 的消息")]

        svc.persist_messages(
            mock_session, messages, run_id,
            agent_name="react_agent", task_id=None,
        )

        added_record = mock_session.add.call_args[0][0]
        assert added_record.task_id is None


class TestModuleSingleton:
    """模块级单例验证测试。"""

    def test_module_singleton_exists(self):
        """
        验证模块级单例 message_persistence 已正确创建。
        """
        from app.memory.message_persistence import message_persistence as singleton
        assert isinstance(singleton, MessagePersistenceService)
