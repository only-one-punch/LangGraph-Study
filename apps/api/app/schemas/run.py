"""
Run API 请求/响应 DTO。

定义 AgentRun 相关的 Pydantic schema，
分为请求模型（RunCreate）和响应模型（RunResponse / RunListResponse）。
"""

import datetime
import uuid

from pydantic import BaseModel, Field

from app.models.agent_run import RunStatus


class RunCreate(BaseModel):
    """
    创建 Run 的请求体。

    属性：
        goal: 用户输入的运行目标，必填。
    """

    goal: str = Field(..., min_length=1, max_length=5000, description="用户输入的运行目标")


class RunResponse(BaseModel):
    """
    单个 Run 的响应体。

    属性：
        id: Run 的 UUID 主键。
        goal: 用户输入的运行目标。
        status: 当前运行状态。
        state_summary: 业务状态摘要。
        error_message: 错误信息（如有）。
        started_at: 开始时间。
        completed_at: 完成时间。
        created_at: 创建时间。
        updated_at: 更新时间。
    """

    id: uuid.UUID
    goal: str
    status: RunStatus
    state_summary: dict | None = None
    error_message: str | None = None
    started_at: datetime.datetime | None = None
    completed_at: datetime.datetime | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime

    model_config = {"from_attributes": True}


class RunListResponse(BaseModel):
    """
    Run 列表的响应体。

    属性：
        items: Run 响应列表。
        total: 符合条件的 Run 总数。
    """

    items: list[RunResponse]
    total: int
