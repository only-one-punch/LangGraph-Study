"""
Tool API 请求/响应 DTO。

定义工具列表查询和权限矩阵相关的 Pydantic schema，
供 tools 路由使用。
"""

from pydantic import BaseModel, Field


class ToolInfoResponse(BaseModel):
    """
    单个工具信息的响应体。

    属性：
        name: 工具唯一标识，如 "math.add"、"docs.read"。
        description: 工具功能描述。
        allowed_agents: 允许使用该工具的 Agent 名称列表。
        parameters_summary: 工具输入参数的简要描述（从 input_schema 字段名和类型提取）。
    """

    name: str = Field(description="工具唯一标识")
    description: str = Field(description="工具功能描述")
    allowed_agents: list[str] = Field(
        default_factory=list, description="允许使用该工具的 Agent 名称列表"
    )
    parameters_summary: str = Field(
        default="", description="工具输入参数的简要描述"
    )


class ToolsListResponse(BaseModel):
    """
    工具列表与权限矩阵的响应体。

    包含所有已注册工具的信息列表和所有 Agent 名称列表，
    前端可据此构建 Agent x Tool 的权限矩阵表格。

    属性：
        tools: 所有已注册工具的信息列表。
        agents: 所有 Agent 角色名称列表。
    """

    tools: list[ToolInfoResponse] = Field(description="所有已注册工具的信息列表")
    agents: list[str] = Field(description="所有 Agent 角色名称列表")
