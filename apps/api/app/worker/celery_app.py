"""
Celery 应用配置。

使用 Redis 作为 broker 和 backend，
配置 JSON 序列化和任务超时。
Worker 启动时通过 -A app.worker 指向此模块。
"""

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "agent_harness",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_soft_time_limit=300,
    task_time_limit=360,
    worker_prefetch_multiplier=1,
)
