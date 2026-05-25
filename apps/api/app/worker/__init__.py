"""
Worker 包。

导出 Celery 应用实例，供 Makefile worker 目标使用：
celery -A app.worker worker --loglevel=info
"""

from app.worker.celery_app import celery_app

__all__ = ["celery_app"]
