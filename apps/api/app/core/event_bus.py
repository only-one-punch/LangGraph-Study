"""
Redis Pub/Sub 事件总线。

提供 Worker 端的同步 publish 和 SSE 端点的 async subscribe。
Worker 使用 redis-py 同步客户端，SSE 使用 redis.asyncio 客户端。
"""

import json
import logging
import uuid

import redis
import redis.asyncio as aioredis

from app.core.config import settings

logger = logging.getLogger(__name__)


class EventBus:
    """
    Redis Pub/Sub 事件总线。

    封装 publish/subscribe 操作，Worker 发布事件到 run 频道，
    SSE 端点订阅频道并转发给前端客户端。
    """

    def __init__(self) -> None:
        """初始化同步和异步 Redis 客户端。"""
        self._sync_redis = redis.from_url(settings.redis_url)
        self._async_redis = aioredis.from_url(settings.redis_url)

    @staticmethod
    def _channel_name(run_id: uuid.UUID) -> str:
        """
        获取 run 的 Redis 频道名称。

        参数：
            run_id: Run 的 UUID。

        返回：
            str: 频道名称，格式为 run:{run_id}:events。
        """
        return f"run:{run_id}:events"

    def publish(self, run_id: uuid.UUID, event_data: dict) -> None:
        """
        发布事件到 Redis 频道（同步，供 Worker 使用）。

        将事件数据序列化为 JSON 后 PUBLISH 到对应频道。

        参数：
            run_id: Run 的 UUID。
            event_data: 事件数据字典。
        """
        channel = self._channel_name(run_id)
        message = json.dumps(event_data, default=str)
        self._sync_redis.publish(channel, message)

    async def subscribe(self, run_id: uuid.UUID):
        """
        订阅 run 的 Redis 频道并 yield 事件（async，供 SSE 使用）。

        返回异步生成器，在 async for 中消费。

        参数：
            run_id: Run 的 UUID。

        返回：
            AsyncGenerator: 产生 dict 格式的事件数据。
        """
        channel = self._channel_name(run_id)
        pubsub = self._async_redis.pubsub()
        await pubsub.subscribe(channel)

        try:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    data = json.loads(message["data"])
                    yield data
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()

    async def close(self) -> None:
        """关闭 Redis 连接。"""
        self._sync_redis.close()
        await self._async_redis.aclose()


# 全局单例
event_bus = EventBus()
