"""
全局共享常量。

提取 scripts/seed.py 中的固定 UUID 等常量，
供 FastAPI 路由和 Celery Worker 共同导入，
避免跨 scripts/ 和 app/ 的导入耦合。
"""

import uuid

# Demo 用户 UUID，与 seed.py 保持一致
DEMO_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
