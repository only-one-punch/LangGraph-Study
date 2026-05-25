"""
Run CRUD 路由。

提供 AgentRun 的创建、列表查询、详情查询三个端点。
创建成功后派发 Celery 异步任务执行 mock agent。
Cancel 端点和 SSE 端点分别在 Unit 4 和 Unit 3 中补接。
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.constants import DEMO_USER_ID
from app.db.session import get_db
from app.models.agent_run import AgentRun, RunStatus
from app.schemas.run import RunCreate, RunListResponse, RunResponse

router = APIRouter(tags=["runs"])


@router.post("/runs", response_model=RunResponse, status_code=201)
def create_run(
    body: RunCreate,
    db: Session = Depends(get_db),
) -> AgentRun:
    """
    创建新的 Agent Run 并派发 Celery 异步任务。

    使用 demo user UUID 关联，状态初始为 created。
    创建成功后派发 run_agent_task 异步执行 mock agent。

    参数：
        body: 创建请求体，包含 goal 字段。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        AgentRun: 新创建的运行记录。
    """
    run = AgentRun(
        user_id=DEMO_USER_ID,
        goal=body.goal,
        status=RunStatus.created,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # 派发 Celery 任务
    from app.worker.tasks import run_agent_task

    result = run_agent_task.delay(str(run.id))
    run.celery_task_id = result.id
    db.commit()
    db.refresh(run)

    return run


@router.get("/runs", response_model=RunListResponse)
def list_runs(
    status: RunStatus | None = Query(None, description="按状态筛选"),
    limit: int = Query(50, ge=1, le=200, description="每页数量"),
    offset: int = Query(0, ge=0, description="偏移量"),
    db: Session = Depends(get_db),
) -> dict:
    """
    查询 Run 列表。

    按创建时间倒序排列，支持状态筛选和分页。

    参数：
        status: 可选的状态筛选参数。
        limit: 每页数量，默认 50。
        offset: 偏移量，默认 0。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        dict: 包含 items 列表和 total 总数的字典。
    """
    query = db.query(AgentRun)

    if status is not None:
        query = query.filter(AgentRun.status == status)

    total = query.count()
    runs = (
        query.order_by(AgentRun.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {"items": runs, "total": total}


@router.get("/runs/{run_id}", response_model=RunResponse)
def get_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> AgentRun:
    """
    查询单个 Run 详情。

    参数：
        run_id: Run 的 UUID 主键。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        AgentRun: 运行记录。

    异常：
        HTTPException: 404 当 run 不存在时。
    """
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run
