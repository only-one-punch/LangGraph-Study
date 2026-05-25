"""
EventBus 和历史事件查询测试。

验证 Redis pub/sub 的 publish/subscribe 和历史事件查询函数。
"""

import json
import uuid

import pytest

from app.core.constants import DEMO_USER_ID
from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun, RunStatus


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

        pubsub = r.pubsub()
        pubsub.subscribe(channel)

        test_data = {"event_type": "test", "sequence": 1}
        r.publish(channel, json.dumps(test_data))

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

    def test_query_history_events_returns_events(self, db_session):
        """
        验证 _query_history_events 返回按 sequence 排序的事件。
        """
        from app.api.runs import _query_history_events

        run = AgentRun(
            user_id=DEMO_USER_ID,
            goal="历史事件测试",
            status=RunStatus.completed,
        )
        db_session.add(run)
        db_session.flush()

        for i in range(1, 4):
            db_session.add(AgentEvent(
                id=uuid.uuid4(),
                run_id=run.id,
                event_type=f"test.step_{i}",
                agent_name="tester",
                data={"step": i},
                sequence=i,
            ))
        db_session.commit()

        events = _query_history_events(db_session, run.id, 0)
        assert len(events) == 3
        assert events[0]["sequence"] == 1
        assert events[2]["sequence"] == 3

    def test_query_history_respects_last_sequence(self, db_session):
        """
        验证 last_sequence 参数过滤已发送事件。
        """
        from app.api.runs import _query_history_events

        run = AgentRun(
            user_id=DEMO_USER_ID,
            goal="去重测试",
            status=RunStatus.running,
        )
        db_session.add(run)
        db_session.flush()

        for i in range(1, 4):
            db_session.add(AgentEvent(
                id=uuid.uuid4(),
                run_id=run.id,
                event_type=f"step.{i}",
                agent_name="tester",
                data={"step": i},
                sequence=i,
            ))
        db_session.commit()

        events = _query_history_events(db_session, run.id, 1)
        assert len(events) == 2
        assert events[0]["sequence"] == 2
