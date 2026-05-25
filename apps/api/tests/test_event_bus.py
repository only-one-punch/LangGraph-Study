"""
EventBus 和 SSE 端点测试。

验证 Redis pub/sub 的 publish/subscribe 和 SSE 端点的历史事件补发。
"""

import asyncio
import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event as sa_event
from sqlalchemy.orm import sessionmaker

from pgvector.psycopg import register_vector

from app.core.constants import DEMO_USER_ID
from app.db.base import Base
from app.db.session import get_db
from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun, RunStatus
from app.models.user import User
from tests.conftest import _get_test_database_url


@pytest.fixture
def test_engine():
    """创建测试数据库引擎。"""
    engine = create_engine(_get_test_database_url(), pool_pre_ping=True)

    @sa_event.listens_for(engine, "connect")
    def _register_pgvector(dbapi_connection, connection_record):
        register_vector(dbapi_connection)

    import app.models  # noqa: F401
    Base.metadata.create_all(engine)

    # 插入 demo user
    TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    with TestSession() as db:
        existing = db.query(User).filter(User.id == DEMO_USER_ID).first()
        if existing is None:
            db.add(User(id=DEMO_USER_ID, username="demo_user", email="demo@example.com"))
            db.commit()

    yield engine

    Base.metadata.drop_all(engine)
    engine.dispose()


class TestEventBus:
    """EventBus publish/subscribe 测试。"""

    def test_publish_and_subscribe(self):
        """
        验证 EventBus publish 后 subscribe 能收到事件。
        使用同步 redis 客户端验证消息传递。
        """
        import redis

        from app.core.config import settings

        r = redis.from_url(settings.redis_url)
        run_id = uuid.uuid4()
        channel = f"run:{run_id}:events"

        # 先订阅
        pubsub = r.pubsub()
        pubsub.subscribe(channel)

        # 发布消息
        test_data = {"event_type": "test", "sequence": 1}
        r.publish(channel, json.dumps(test_data))

        # 读取消息（跳过 subscribe 确认消息）
        msg = pubsub.get_message(timeout=2)  # subscribe 确认
        assert msg["type"] == "subscribe"

        msg = pubsub.get_message(timeout=2)  # 实际消息
        assert msg["type"] == "message"
        assert json.loads(msg["data"]) == test_data

        pubsub.unsubscribe(channel)
        pubsub.close()
        r.close()


class TestHistoryQuery:
    """历史事件查询测试。"""

    def test_query_history_events_returns_events(self, test_engine):
        """
        验证 _query_history_events 返回按 sequence 排序的事件。
        """
        from app.api.runs import _query_history_events

        TestSession = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)
        with TestSession() as db:
            run = AgentRun(
                user_id=DEMO_USER_ID,
                goal="历史事件测试",
                status=RunStatus.completed,
            )
            db.add(run)
            db.flush()

            for i in range(1, 4):
                db.add(AgentEvent(
                    id=uuid.uuid4(),
                    run_id=run.id,
                    event_type=f"test.step_{i}",
                    agent_name="tester",
                    data={"step": i},
                    sequence=i,
                ))
            db.commit()

            events = _query_history_events(db, run.id, 0)
            assert len(events) == 3
            assert events[0]["sequence"] == 1
            assert events[2]["sequence"] == 3

    def test_query_history_respects_last_sequence(self, test_engine):
        """
        验证 last_sequence 参数过滤已发送事件。
        """
        from app.api.runs import _query_history_events

        TestSession = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)
        with TestSession() as db:
            run = AgentRun(
                user_id=DEMO_USER_ID,
                goal="去重测试",
                status=RunStatus.running,
            )
            db.add(run)
            db.flush()

            for i in range(1, 4):
                db.add(AgentEvent(
                    id=uuid.uuid4(),
                    run_id=run.id,
                    event_type=f"step.{i}",
                    agent_name="tester",
                    data={"step": i},
                    sequence=i,
                ))
            db.commit()

            # 只返回 sequence > 1 的事件
            events = _query_history_events(db, run.id, 1)
            assert len(events) == 2
            assert events[0]["sequence"] == 2
