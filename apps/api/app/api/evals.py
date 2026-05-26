"""
Eval 路由。

提供评估用例的 CRUD 管理、评估结果的查询、统计聚合和评估触发端点。
"""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Integer as SaInteger, func
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.eval_case import EvalCase
from app.models.eval_result import EvalResult
from app.schemas.eval import (
    EvalCaseCreate,
    EvalCaseListResponse,
    EvalCaseResponse,
    EvalResultListResponse,
    EvalResultResponse,
    EvalRunRequest,
    EvalStatsResponse,
    TrendDataPoint,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["evals"])


# ---------------------------------------------------------------------------
# EvalCase CRUD
# ---------------------------------------------------------------------------


@router.get("/evals/cases", response_model=EvalCaseListResponse)
def list_eval_cases(
    is_active: bool | None = Query(None, description="按启用状态筛选"),
    limit: int = Query(50, ge=1, le=200, description="每页数量"),
    offset: int = Query(0, ge=0, description="偏移量"),
    db: Session = Depends(get_db),
) -> dict:
    """
    查询所有评估用例。

    按创建时间倒序排列，支持 is_active 筛选和分页。

    参数：
        is_active: 可选的启用状态筛选参数。
        limit: 每页数量，默认 50。
        offset: 偏移量，默认 0。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        dict: 包含 items 列表和 total 总数的字典。
    """
    query = db.query(EvalCase)

    if is_active is not None:
        query = query.filter(EvalCase.is_active == is_active)

    total = query.count()
    cases = (
        query.order_by(EvalCase.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {"items": cases, "total": total}


@router.post("/evals/cases", response_model=EvalCaseResponse, status_code=201)
def create_eval_case(
    body: EvalCaseCreate,
    db: Session = Depends(get_db),
) -> EvalCase:
    """
    创建新的评估用例。

    参数：
        body: 创建请求体，包含 name、description 等字段。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        EvalCase: 新创建的评估用例记录。
    """
    eval_case = EvalCase(
        name=body.name,
        description=body.description,
        difficulty=body.difficulty,
        expected_tools=body.expected_tools,
        assertions=body.assertions,
        is_active=body.is_active,
    )
    db.add(eval_case)
    db.commit()
    db.refresh(eval_case)

    return eval_case


@router.get("/evals/cases/{case_id}", response_model=EvalCaseResponse)
def get_eval_case(
    case_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> EvalCase:
    """
    查询单个评估用例详情。

    参数：
        case_id: 评估用例的 UUID 主键。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        EvalCase: 评估用例记录。

    异常：
        HTTPException: 404 当评估用例不存在时。
    """
    eval_case = db.query(EvalCase).filter(EvalCase.id == case_id).first()
    if eval_case is None:
        raise HTTPException(status_code=404, detail="EvalCase not found")
    return eval_case


# ---------------------------------------------------------------------------
# EvalResult 查询
# ---------------------------------------------------------------------------


@router.get("/evals/results", response_model=EvalResultListResponse)
def list_eval_results(
    case_id: uuid.UUID | None = Query(None, description="按评估用例 ID 筛选"),
    limit: int = Query(50, ge=1, le=200, description="每页数量"),
    offset: int = Query(0, ge=0, description="偏移量"),
    db: Session = Depends(get_db),
) -> dict:
    """
    查询评估结果列表。

    支持按 case_id 筛选，按创建时间倒序排列。

    参数：
        case_id: 可选的评估用例 ID 筛选参数。
        limit: 每页数量，默认 50。
        offset: 偏移量，默认 0。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        dict: 包含 items 列表和 total 总数的字典。
    """
    query = db.query(EvalResult)

    if case_id is not None:
        query = query.filter(EvalResult.eval_case_id == case_id)

    total = query.count()
    results = (
        query.order_by(EvalResult.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {"items": results, "total": total}


# ---------------------------------------------------------------------------
# 统计聚合
# ---------------------------------------------------------------------------


@router.get("/evals/stats", response_model=EvalStatsResponse)
def get_eval_stats(
    db: Session = Depends(get_db),
) -> dict:
    """
    获取评估统计聚合数据。

    返回各维度平均值和按 created_at 日期分组的 task_success_rate 趋势。
    无 eval_results 时返回零值，不抛出异常。

    参数：
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        dict: 统计聚合数据，包含总体指标和趋势数据。
    """
    # 查询总数
    total_runs = db.query(func.count(EvalResult.id)).scalar() or 0

    # 无数据时直接返回零值，避免不必要的聚合查询
    if total_runs == 0:
        return {
            "total_runs": 0,
            "task_success_rate": 0.0,
            "security_violation_rate": 0.0,
            "avg_tool_correctness": 0.0,
            "avg_loop_efficiency": 0.0,
            "avg_cost_usd": 0.0,
            "avg_report_quality_score": 0.0,
            "trend": [],
        }

    # 成功率：task_success=True 的数量 / 非空总数
    success_count = (
        db.query(func.count(EvalResult.id))
        .filter(EvalResult.task_success.is_(True))
        .scalar()
    ) or 0
    non_null_success_total = (
        db.query(func.count(EvalResult.id))
        .filter(EvalResult.task_success.isnot(None))
        .scalar()
    ) or 0
    task_success_rate = (
        success_count / non_null_success_total if non_null_success_total > 0 else 0.0
    )

    # 安全违规率：security_violation=True 的数量 / 非空总数
    violation_count = (
        db.query(func.count(EvalResult.id))
        .filter(EvalResult.security_violation.is_(True))
        .scalar()
    ) or 0
    non_null_violation_total = (
        db.query(func.count(EvalResult.id))
        .filter(EvalResult.security_violation.isnot(None))
        .scalar()
    ) or 0
    security_violation_rate = (
        violation_count / non_null_violation_total
        if non_null_violation_total > 0
        else 0.0
    )

    # 平均工具正确性
    avg_tool_correctness = (
        db.query(func.avg(EvalResult.tool_correctness))
        .filter(EvalResult.tool_correctness.isnot(None))
        .scalar()
    ) or 0.0

    # 平均步骤数
    avg_loop_efficiency = (
        db.query(func.avg(EvalResult.loop_efficiency))
        .filter(EvalResult.loop_efficiency.isnot(None))
        .scalar()
    ) or 0.0

    # 平均成本
    avg_cost_usd = (
        db.query(func.avg(EvalResult.cost_usd))
        .filter(EvalResult.cost_usd.isnot(None))
        .scalar()
    ) or 0.0

    # 平均 judge 打分
    avg_report_quality_score = (
        db.query(func.avg(EvalResult.report_quality_score))
        .filter(EvalResult.report_quality_score.isnot(None))
        .scalar()
    ) or 0.0

    # 趋势数据：按 created_at 日期分组
    # 使用 func.date 提取日期部分，按日期聚合
    date_col = func.date(EvalResult.created_at)
    trend_rows = (
        db.query(
            date_col.label("date"),
            func.count(EvalResult.id).label("count"),
            func.avg(
                func.cast(EvalResult.task_success, SaInteger)
            ).label("daily_success_rate"),
            func.avg(EvalResult.tool_correctness).label("daily_avg_tool_correctness"),
            func.avg(EvalResult.cost_usd).label("daily_avg_cost_usd"),
        )
        .group_by(date_col)
        .order_by(date_col.asc())
        .all()
    )

    trend: list[TrendDataPoint] = []
    for row in trend_rows:
        trend.append(
            TrendDataPoint(
                date=str(row.date),
                task_success_rate=round(row.daily_success_rate or 0.0, 4),
                avg_tool_correctness=round(row.daily_avg_tool_correctness or 0.0, 4),
                avg_cost_usd=round(row.daily_avg_cost_usd or 0.0, 4),
                count=row.count,
            )
        )

    return {
        "total_runs": total_runs,
        "task_success_rate": round(task_success_rate, 4),
        "security_violation_rate": round(security_violation_rate, 4),
        "avg_tool_correctness": round(float(avg_tool_correctness), 4),
        "avg_loop_efficiency": round(float(avg_loop_efficiency), 2),
        "avg_cost_usd": round(float(avg_cost_usd), 4),
        "avg_report_quality_score": round(float(avg_report_quality_score), 2),
        "trend": trend,
    }


# ---------------------------------------------------------------------------
# 触发评估执行
# ---------------------------------------------------------------------------


@router.post("/evals/run", status_code=202)
def trigger_eval_run(
    body: EvalRunRequest,
    db: Session = Depends(get_db),
) -> dict:
    """
    触发评估执行。

    接收评估运行请求，创建 Celery 异步任务执行评估套件，
    返回 202 + task_id 用于追踪执行状态。

    参数：
        body: 触发请求体，包含 case_ids 或 run_all 标志。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        dict: 包含 task_id 和 message 的响应。

    异常：
        HTTPException: 400 当 case_ids 和 run_all 都未提供时。
        HTTPException: 404 当指定的 case_ids 部分不存在时。
    """
    # 验证请求参数：必须提供 case_ids 或 run_all
    if not body.run_all and (not body.case_ids or len(body.case_ids) == 0):
        raise HTTPException(
            status_code=400,
            detail="必须提供 case_ids 列表或设置 run_all=True",
        )

    # 如果指定了 case_ids，验证它们存在
    if body.case_ids and not body.run_all:
        existing_count = (
            db.query(func.count(EvalCase.id))
            .filter(EvalCase.id.in_(body.case_ids))
            .scalar()
        ) or 0
        if existing_count != len(body.case_ids):
            raise HTTPException(
                status_code=404,
                detail="部分评估用例不存在",
            )

    # 构建传递给 Celery task 的参数
    case_ids_param = [str(cid) for cid in body.case_ids] if body.case_ids else None

    # 触发 Celery 异步任务
    from app.worker.tasks import run_eval_suite_task

    celery_result = run_eval_suite_task.delay(
        case_ids=case_ids_param,
        run_all=body.run_all,
    )
    task_id = celery_result.id

    logger.info(
        "评估执行已提交: task_id=%s, run_all=%s, case_count=%s",
        task_id,
        body.run_all,
        len(body.case_ids) if body.case_ids else "all",
    )

    return {
        "task_id": task_id,
        "message": "评估执行已提交",
    }
