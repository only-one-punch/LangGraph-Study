"""
Tool Registry 路由。

提供已注册工具列表和 Agent 权限矩阵的查询端点，
供前端 Tools 页面展示工具详情和权限分配情况。
"""

import logging

from fastapi import APIRouter

from app.agents.definitions import AGENT_REGISTRY
from app.schemas.tool import ToolInfoResponse, ToolsListResponse
from app.tools.registry import registry

logger = logging.getLogger(__name__)

router = APIRouter(tags=["tools"])


@router.get("/tools", response_model=ToolsListResponse)
def list_tools() -> dict:
    """
    查询所有已注册工具和 Agent 权限矩阵。

    从 ToolRegistry 获取全部工具定义，从 AGENT_REGISTRY 获取各 Agent
    的 allowed_tools 配置，构建每个工具被哪些 Agent 允许使用的映射关系。

    返回：
        dict: 包含 tools 列表和 agents 列表的字典，
              前端可据此构建 Agent x Tool 权限矩阵表格。
    """
    # 从全局注册表获取所有工具定义（registry._tools 是有序字典）
    all_tools = list(registry._tools.values())

    # 构建每个工具的参数摘要（从 input_schema 的字段定义提取）
    tool_infos: list[ToolInfoResponse] = []
    for tool_def in all_tools:
        # 从 Pydantic input_schema 提取参数名称和类型
        schema_fields = tool_def.input_schema.model_fields
        param_parts: list[str] = []
        for field_name, field_info in schema_fields.items():
            # 获取字段类型注解的简短名称
            annotation = field_info.annotation
            type_name = getattr(annotation, "__name__", str(annotation))
            param_parts.append(f"{field_name}: {type_name}")
        parameters_summary = ", ".join(param_parts)

        # 从 AGENT_REGISTRY 反向查找哪些 Agent 有权使用该工具
        allowed_agents: list[str] = []
        for agent_name, agent_config in AGENT_REGISTRY.items():
            if tool_def.name in agent_config.allowed_tools:
                allowed_agents.append(agent_name)
            # "all" 通配符：所有 Agent 均有权限
            elif "all" in tool_def.allowed_callers:
                allowed_agents.append(agent_name)

        tool_infos.append(
            ToolInfoResponse(
                name=tool_def.name,
                description=tool_def.description,
                allowed_agents=sorted(allowed_agents),
                parameters_summary=parameters_summary,
            )
        )

    # 按 tool name 排序，确保展示顺序稳定
    tool_infos.sort(key=lambda t: t.name)

    # 提取所有 Agent 名称列表（排除 supervisor，它不直接调用工具）
    agents = sorted(
        name for name in AGENT_REGISTRY.keys() if name != "supervisor"
    )

    return {
        "tools": tool_infos,
        "agents": agents,
    }
