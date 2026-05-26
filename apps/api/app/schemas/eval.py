"""
Eval API 请求/响应 DTO。

定义评估用例和评估结果相关的 Pydantic schema，
包括创建请求、响应、列表响应、统计聚合和触发评估请求等。
"""

import datetime
import uuid

from pydantic import BaseModel, Field


class EvalCaseCreate(BaseModel):
    """
    创建评估用例的请求体。

    属性：
        name: 用例名称，必填，最长 255 字符。
        description: 任务描述，必填。
        difficulty: 难度级别，可选值为 easy/medium/hard。
        expected_tools: 预期调用的工具列表。
        assertions: 断言规则字典。
        is_active: 是否启用，默认 True。
    """

    name: str = Field(..., min_length=1, max_length=255, description="用例名称")
    description: str = Field(..., min_length=1, description="任务描述")
    difficulty: str | None = Field(None, description="难度：easy/medium/hard")
    expected_tools: list[str] | None = Field(None, description="预期调用的工具列表")
    assertions: dict | None = Field(None, description="断言规则")
    is_active: bool = Field(True, description="是否启用")


class EvalCaseResponse(BaseModel):
    """
    单个评估用例的响应体。

    属性：
        id: 用例 UUID 主键。
        name: 用例名称。
        description: 任务描述。
        difficulty: 难度级别。
        expected_tools: 预期调用的工具列表。
        assertions: 断言规则。
        is_active: 是否启用。
        created_at: 创建时间。
        updated_at: 更新时间。
    """

    id: uuid.UUID
    name: str
    description: str
    difficulty: str | None = None
    expected_tools: list[str] | None = None
    assertions: dict | None = None
    is_active: bool
    created_at: datetime.datetime
    updated_at: datetime.datetime

    model_config = {"from_attributes": True}


class EvalCaseListResponse(BaseModel):
    """
    评估用例列表的响应体。

    属性：
        items: 评估用例响应列表。
        total: 符合条件的用例总数。
    """

    items: list[EvalCaseResponse]
    total: int


class EvalResultResponse(BaseModel):
    """
    单个评估结果的响应体。

    属性：
        id: 结果 UUID 主键。
        eval_case_id: 关联的评估用例 UUID。
        run_id: 关联的 Agent Run UUID。
        task_success: 任务是否成功完成。
        security_violation: 是否存在安全违规。
        tool_correctness: 工具使用正确性评分（0-1）。
        loop_efficiency: 完成步骤数。
        cost_usd: 运行成本（美元）。
        token_count: 消耗的 token 数。
        report_quality_score: LLM judge 打分（0-10）。
        error_details: 错误详情。
        created_at: 创建时间。
    """

    id: uuid.UUID
    eval_case_id: uuid.UUID
    run_id: uuid.UUID | None = None
    task_success: bool | None = None
    security_violation: bool | None = None
    tool_correctness: float | None = None
    loop_efficiency: int | None = None
    cost_usd: float | None = None
    token_count: int | None = None
    report_quality_score: float | None = None
    error_details: dict | None = None
    created_at: datetime.datetime

    model_config = {"from_attributes": True}


class EvalResultListResponse(BaseModel):
    """
    评估结果列表的响应体。

    属性：
        items: 评估结果响应列表。
        total: 符合条件的结果总数。
    """

    items: list[EvalResultResponse]
    total: int


class TrendDataPoint(BaseModel):
    """
    趋势数据点。

    属性：
        date: 日期（YYYY-MM-DD 格式）。
        task_success_rate: 当日任务成功率。
        avg_tool_correctness: 当日平均工具正确性。
        avg_cost_usd: 当日平均运行成本。
        count: 当日结果数量。
    """

    date: str = Field(description="日期，YYYY-MM-DD 格式")
    task_success_rate: float = Field(description="当日任务成功率")
    avg_tool_correctness: float = Field(description="当日平均工具正确性")
    avg_cost_usd: float = Field(description="当日平均运行成本")
    count: int = Field(description="当日结果数量")


class EvalStatsResponse(BaseModel):
    """
    评估统计聚合响应体。

    包含各维度平均值和按日期分组的趋势数据。
    无数据时返回零值，不抛出异常。

    属性：
        total_runs: 总评估运行次数。
        task_success_rate: 任务成功率。
        security_violation_rate: 安全违规率。
        avg_tool_correctness: 平均工具使用正确性（0-1）。
        avg_loop_efficiency: 平均完成步骤数。
        avg_cost_usd: 平均运行成本（美元）。
        avg_report_quality_score: 平均 LLM judge 打分（0-10）。
        trend: 按日期分组的趋势数据列表。
    """

    total_runs: int = Field(description="总评估运行次数")
    task_success_rate: float = Field(description="任务成功率")
    security_violation_rate: float = Field(description="安全违规率")
    avg_tool_correctness: float = Field(description="平均工具使用正确性（0-1）")
    avg_loop_efficiency: float = Field(description="平均完成步骤数")
    avg_cost_usd: float = Field(description="平均运行成本（美元）")
    avg_report_quality_score: float = Field(description="平均 LLM judge 打分（0-10）")
    trend: list[TrendDataPoint] = Field(description="按日期分组的趋势数据")


class EvalRunRequest(BaseModel):
    """
    触发评估执行的请求体。

    支持指定 case_ids 列表或使用 "all" 运行全部用例。
    Unit 9 阶段实现实际 Celery task，此处作为请求 schema 预定义。

    属性：
        case_ids: 要运行的评估用例 ID 列表。
        run_all: 是否运行全部用例，默认 False。
    """

    case_ids: list[uuid.UUID] | None = Field(
        None, description="要运行的评估用例 ID 列表"
    )
    run_all: bool = Field(False, description="是否运行全部用例")
