"""
核心业务模型的集成测试。

验证 users、agent_runs、agent_tasks、agent_messages 四张表的
CRUD 操作、外键约束和 JSONB 字段。
"""

import uuid

import pytest
from sqlalchemy import select

from app.models.agent_message import AgentMessage, MessageRole
from app.models.agent_run import AgentRun, RunStatus
from app.models.agent_task import AgentTask, TaskStatus
from app.models.user import User


class TestUserModel:
    """用户模型测试。"""

    def test_create_user(self, db_session):
        """
        验证创建 User 实例并写入数据库，查询返回正确。

        测试用户的基本字段（username、email）能正确持久化和读取。
        """
        user = User(username="test_user", email="test@example.com")
        db_session.add(user)
        db_session.flush()

        result = db_session.execute(
            select(User).where(User.username == "test_user")
        ).scalar_one()
        assert result.username == "test_user"
        assert result.email == "test@example.com"
        assert isinstance(result.id, uuid.UUID)
        assert result.created_at is not None


class TestAgentRunModel:
    """Agent 运行模型测试。"""

    def _create_user(self, db_session) -> User:
        """创建测试用户并返回。"""
        user = User(username="run_test_user")
        db_session.add(user)
        db_session.flush()
        return user

    def test_create_run_with_status(self, db_session):
        """
        验证创建 AgentRun 并关联 User，状态枚举正确映射。

        确保外键关联和枚举类型在数据库层正确工作。
        """
        user = self._create_user(db_session)
        run = AgentRun(
            user_id=user.id,
            goal="测试 Agent 运行",
            status=RunStatus.created,
        )
        db_session.add(run)
        db_session.flush()

        result = db_session.execute(
            select(AgentRun).where(AgentRun.goal == "测试 Agent 运行")
        ).scalar_one()
        assert result.status == RunStatus.created
        assert result.user_id == user.id

    def test_state_summary_jsonb(self, db_session):
        """
        验证 AgentRun 的 state_summary 可存储嵌套 JSONB 结构。

        JSONB 字段需要正确处理嵌套字典和列表。
        """
        user = self._create_user(db_session)
        nested_data = {
            "phase": "running",
            "tasks": {"total": 5, "done": 2},
            "references": ["file1.py", "file2.py"],
        }
        run = AgentRun(
            user_id=user.id,
            goal="JSONB 测试",
            state_summary=nested_data,
        )
        db_session.add(run)
        db_session.flush()

        result = db_session.execute(
            select(AgentRun).where(AgentRun.goal == "JSONB 测试")
        ).scalar_one()
        assert result.state_summary["tasks"]["total"] == 5
        assert len(result.state_summary["references"]) == 2


class TestAgentTaskModel:
    """Agent 任务模型测试。"""

    def _create_run(self, db_session) -> AgentRun:
        """创建测试运行并返回。"""
        user = User(username="task_test_user")
        db_session.add(user)
        db_session.flush()
        run = AgentRun(user_id=user.id, goal="任务测试")
        db_session.add(run)
        db_session.flush()
        return run

    def test_foreign_key_constraint(self, db_session):
        """
        验证 AgentTask 的 run_id 外键约束正确。

        插入不存在的 run_id 应该失败。
        """
        from sqlalchemy.exc import IntegrityError

        task = AgentTask(
            run_id=uuid.uuid4(),  # 不存在的 run_id
            agent_name="supervisor",
            description="测试外键",
            order_index=0,
        )
        db_session.add(task)

        with pytest.raises(IntegrityError):
            db_session.flush()
        db_session.rollback()


class TestAgentMessageModel:
    """Agent 消息模型测试。"""

    def _create_run(self, db_session) -> AgentRun:
        """创建测试运行并返回。"""
        user = User(username="msg_test_user")
        db_session.add(user)
        db_session.flush()
        run = AgentRun(user_id=user.id, goal="消息测试")
        db_session.add(run)
        db_session.flush()
        return run

    def test_create_message_with_foreign_keys(self, db_session):
        """
        验证 AgentMessage 的 run_id 和 task_id 外键约束正确。
        """
        run = self._create_run(db_session)
        task = AgentTask(
            run_id=run.id,
            agent_name="supervisor",
            description="消息关联任务",
            order_index=0,
        )
        db_session.add(task)
        db_session.flush()

        message = AgentMessage(
            run_id=run.id,
            task_id=task.id,
            role=MessageRole.ai,
            content="任务已完成",
            agent_name="supervisor",
        )
        db_session.add(message)
        db_session.flush()

        result = db_session.execute(
            select(AgentMessage).where(AgentMessage.content == "任务已完成")
        ).scalar_one()
        assert result.role == MessageRole.ai
        assert result.run_id == run.id
        assert result.task_id == task.id
