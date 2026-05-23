"""
数据库 ORM 基类与通用类型别名。

提供所有模型共享的 DeclarativeBase 和可复用的 Annotated 类型别名，
减少模型定义中的重复代码。
"""

import datetime
import uuid
from typing import Annotated

from sqlalchemy import func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """所有 ORM 模型的声明式基类。"""
    pass


# UUID 主键：使用 PostgreSQL 原生 uuid 类型，服务端默认 gen_random_uuid()
uuid_pk = Annotated[
    uuid.UUID,
    mapped_column(
        primary_key=True,
        server_default=func.gen_random_uuid(),
    ),
]

# 创建时间戳：行插入时自动填充当前时间
timestamp_default = Annotated[
    datetime.datetime,
    mapped_column(
        server_default=func.now(),
    ),
]

# 更新时间戳：插入时填充，行更新时自动刷新
timestamp_updated = Annotated[
    datetime.datetime,
    mapped_column(
        server_default=func.now(),
        onupdate=func.now(),
    ),
]
