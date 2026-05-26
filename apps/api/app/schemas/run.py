"""
Run API 请求/响应 DTO。

定义 AgentRun 相关的 Pydantic schema，
分为请求模型（RunCreate）和响应模型（RunResponse / RunListResponse），
以及工具调用查询的响应模型（ToolCallResponse / ToolCallListResponse）。
"""

import datetime
import uuid

from pydantic import BaseModel, Field

from app.models.agent_run import RunStatus
from app.models.tool_call import ToolCallStatus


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


class ToolCallResponse(BaseModel):
    """
    工具调用记录的响应体。

    属性：
        id: 工具调用记录的 UUID 主键。
        run_id: 关联的 Run 的 UUID。
        task_id: 关联的 Task 的 UUID（P3 阶段始终为 None）。
        caller: 调用方 Agent 名称。
        tool_name: 工具标识。
        input_json: 工具输入参数。
        output_json: 工具返回结果。
        status: 工具调用状态。
        duration_ms: 执行耗时（毫秒）。
        error_code: 错误分类（如有）。
        created_at: 创建时间。
    """

    id: uuid.UUID
    run_id: uuid.UUID
    task_id: uuid.UUID | None = None
    caller: str
    tool_name: str
    input_json: dict | None = None
    output_json: dict | None = None
    status: ToolCallStatus
    duration_ms: int | None = None
    error_code: str | None = None
    created_at: datetime.datetime

    model_config = {"from_attributes": True}


class ToolCallListResponse(BaseModel):
    """
    工具调用列表的响应体。

    属性：
        items: 工具调用响应列表。
        total: 符合条件的工具调用总数。
    """

    items: list[ToolCallResponse]
    total: int


class TaskResponse(BaseModel):
    """
    子任务记录的响应体。

    属性：
        id: 任务 UUID 主键。
        agent_name: 执行此任务的 Agent 名称。
        description: 任务描述。
        status: 任务状态（pending/running/completed/failed/skipped）。
        output_summary: 子 Agent 返回的摘要。
        order_index: 任务在计划中的执行顺序。
        created_at: 创建时间。
        updated_at: 更新时间。
    """

    id: uuid.UUID
    agent_name: str
    description: str
    status: str
    output_summary: str | None = None
    order_index: int
    created_at: datetime.datetime
    updated_at: datetime.datetime

    model_config = {"from_attributes": True}


class TaskListResponse(BaseModel):
    """
    子任务列表的响应体。

    属性：
        items: 任务响应列表。
        total: 符合条件的任务总数。
    """

    items: list[TaskResponse]
    total: int
