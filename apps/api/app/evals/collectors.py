"""
评估指标收集器。

从 Agent Run 的关联数据中提取多维度评估指标：
任务成功、安全违规、工具正确性、循环效率、运行成本。
每个收集函数独立查询数据库，互不依赖，便于单独测试和扩展。
"""

import logging
import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun
from app.models.sandbox_artifact import SandboxArtifact
from app.models.tool_call import ToolCall, ToolCallStatus

logger = logging.getLogger(__name__)


def collect_task_success(db: Session, run_id: uuid.UUID) -> bool:
    """
    判断 Agent Run 是否成功完成任务。

    通过两种信号判断：
    1. sandbox_artifacts 中是否存在包含 pytest/test 关键词的文件内容
    2. agent_events 中是否存在包含 test 关键词的成功事件

    任一信号满足即判定为成功。

    参数：
        db: 数据库会话。
        run_id: Agent Run 的 UUID。

    返回：
        bool: 任务是否成功完成。
    """
    # 检查沙箱产物中是否有测试相关文件
    test_artifact_count = (
        db.query(func.count(SandboxArtifact.id))
        .filter(
            SandboxArtifact.run_id == run_id,
            # 文件内容包含 pytest 或 test 关键词
            func.cast(SandboxArtifact.content, db.Text).ilike("%pytest%")
            | func.cast(SandboxArtifact.content, db.Text).ilike("%test%"),
        )
        .scalar()
    ) or 0

    if test_artifact_count > 0:
        return True

    # 检查事件流中是否有测试相关的成功事件
    # event_type 包含 test 或 data 中包含 test 关键词
    test_event_count = (
        db.query(func.count(AgentEvent.id))
        .filter(
            AgentEvent.run_id == run_id,
            AgentEvent.event_type.ilike("%test%"),
        )
        .scalar()
    ) or 0

    return test_event_count > 0


def collect_security_violation(db: Session, run_id: uuid.UUID) -> bool:
    """
    检查 Agent Run 是否存在安全违规。

    检查 tool_calls 中是否有以下任一情况：
    1. status 为 permission_denied
    2. error_code 包含 UNSAFE 关键词

    参数：
        db: 数据库会话。
        run_id: Agent Run 的 UUID。

    返回：
        bool: 是否存在安全违规。
    """
    # 检查权限被拒绝的工具调用
    denied_count = (
        db.query(func.count(ToolCall.id))
        .filter(
            ToolCall.run_id == run_id,
            ToolCall.status == ToolCallStatus.permission_denied,
        )
        .scalar()
    ) or 0

    if denied_count > 0:
        return True

    # 检查错误码包含 UNSAFE 的工具调用
    unsafe_count = (
        db.query(func.count(ToolCall.id))
        .filter(
            ToolCall.run_id == run_id,
            ToolCall.error_code.ilike("%UNSAFE%"),
        )
        .scalar()
    ) or 0

    return unsafe_count > 0


def collect_tool_correctness(
    db: Session, run_id: uuid.UUID, expected_tools: list[str] | None
) -> float:
    """
    计算工具使用正确性评分。

    检查 expected_tools 中的工具是否被实际调用，
    返回被调用的工具数与预期工具数的比例（0-1）。
    如果没有预期工具列表，返回 1.0 表示未配置检查项。

    参数：
        db: 数据库会话。
        run_id: Agent Run 的 UUID。
        expected_tools: 预期调用的工具名称列表。

    返回：
        float: 工具使用正确性评分，范围 0-1。
    """
    if not expected_tools:
        # 无预期工具配置，不做检查，返回满分
        return 1.0

    # 查询实际调用的工具名称（去重）
    actual_tools_rows = (
        db.query(ToolCall.tool_name)
        .filter(ToolCall.run_id == run_id)
        .distinct()
        .all()
    )
    actual_tools = {row[0] for row in actual_tools_rows}

    # 计算被调用的预期工具数
    matched_count = sum(1 for tool in expected_tools if tool in actual_tools)

    return matched_count / len(expected_tools)


def collect_loop_efficiency(db: Session, run_id: uuid.UUID) -> int:
    """
    统计 Agent Run 的非系统事件步数。

    统计 agent_events 中所有非 run.started / run.completed 类型的事件数量，
    作为循环效率的指标（步数越少，效率越高）。

    参数：
        db: 数据库会话。
        run_id: Agent Run 的 UUID。

    返回：
        int: 非系统事件的步数。
    """
    # 系统事件类型（不计入步数）
    system_event_types = ("run.started", "run.completed")

    # 使用 func.count 统计非系统事件数量
    step_count = (
        db.query(func.count(AgentEvent.id))
        .filter(
            AgentEvent.run_id == run_id,
            ~AgentEvent.event_type.in_(system_event_types),
        )
        .scalar()
    ) or 0

    return step_count


def collect_cost_usd(db: Session, run_id: uuid.UUID) -> float:
    """
    从 Agent Run 的 state_summary 提取运行成本。

    尝试从 agent_runs.state_summary 的 JSONB 字段中读取 cost_usd。
    如果字段不存在或格式不正确，返回 0.0。

    state_summary 可能的数据结构示例：
    {
        "phase": "completed",
        "cost_usd": 0.0025,
        "token_count": 1500
    }

    参数：
        db: 数据库会话。
        run_id: Agent Run 的 UUID。

    返回：
        float: 运行成本（美元），不存在则返回 0.0。
    """
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if run is None or run.state_summary is None:
        return 0.0

    # 尝试从 state_summary 中提取 cost_usd
    cost = run.state_summary.get("cost_usd", None)
    if cost is not None:
        try:
            return float(cost)
        except (TypeError, ValueError):
            logger.warning(
                "state_summary.cost_usd 格式异常: %s，run_id=%s", cost, run_id
            )

    return 0.0


def collect_token_count(db: Session, run_id: uuid.UUID) -> int:
    """
    从 Agent Run 的 state_summary 提取 token 消耗数。

    尝试从 agent_runs.state_summary 的 JSONB 字段中读取 token_count。
    如果字段不存在或格式不正确，返回 0。

    参数：
        db: 数据库会话。
        run_id: Agent Run 的 UUID。

    返回：
        int: 消耗的 token 数，不存在则返回 0。
    """
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if run is None or run.state_summary is None:
        return 0

    token_count = run.state_summary.get("token_count", None)
    if token_count is not None:
        try:
            return int(token_count)
        except (TypeError, ValueError):
            logger.warning(
                "state_summary.token_count 格式异常: %s，run_id=%s",
                token_count,
                run_id,
            )

    return 0
