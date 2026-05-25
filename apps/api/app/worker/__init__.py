"""
Worker 包。

导出 Celery 应用实例，供 Makefile worker 目标使用：
celery -A app.worker worker --loglevel=info
"""

from app.worker.celery_app import celery_app
import app.worker.tasks  # noqa: F401 — 注册任务供 Worker 发现

__all__ = ["celery_app"]
