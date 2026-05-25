"""
Run 路由。

提供 AgentRun 的创建、列表查询、详情查询、SSE 事件流端点。
Cancel 端点在 Unit 4 中补接。
"""

import asyncio
import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse

from app.core.constants import DEMO_USER_ID
from app.core.event_bus import event_bus
from app.db.session import get_db
from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun, RunStatus
from app.schemas.run import RunCreate, RunListResponse, RunResponse

logger = logging.getLogger(__name__)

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


@router.get("/runs/{run_id}/events")
async def stream_run_events(
    run_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """
    通过 SSE 实时推送 Run 事件流。

    先查询数据库历史事件补发，再订阅 Redis 频道推送实时事件。
    客户端断开时清理连接。

    参数：
        run_id: Run 的 UUID 主键。
        request: FastAPI Request 对象，用于检测客户端断开。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        StreamingResponse: SSE 事件流。
    """
    # 验证 run 存在
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    # 获取 Last-Event-ID 用于重连去重
    last_event_id = request.headers.get("Last-Event-ID")
    last_sequence = int(last_event_id) if last_event_id else 0

    async def event_generator():
        """SSE 事件生成器。"""
        # 1. 先订阅 Redis 频道（开始缓冲实时消息）
        subscriber = event_bus.subscribe(run_id)
        sub_iter = subscriber.__aiter__()

        try:
            # 2. 查询数据库历史事件（通过 run_in_executor 包装同步查询）
            loop = asyncio.get_event_loop()
            history_events = await loop.run_in_executor(
                None,
                _query_history_events,
                db,
                run_id,
                last_sequence,
            )

            # 3. 发送历史事件
            for evt in history_events:
                sse_data = json.dumps(evt, default=str)
                yield f"id: {evt['sequence']}\ndata: {sse_data}\n\n"

            # 4. 消费 Redis 实时事件
            run_finished = run.status in (
                RunStatus.completed,
                RunStatus.failed,
                RunStatus.cancelled,
            )

            if not run_finished:
                async for event_data in sub_iter:
                    if await request.is_disconnected():
                        break
                    sequence = event_data.get("sequence", 0)
                    sse_data = json.dumps(event_data, default=str)
                    yield f"id: {sequence}\ndata: {sse_data}\n\n"

                    # 检测终态事件
                    if event_data.get("event_type") in (
                        "run.completed",
                        "run.failed",
                        "run.cancelled",
                    ):
                        break

        finally:
            # 清理 async generator
            try:
                await sub_iter.aclose()
            except Exception:
                pass

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _query_history_events(
    db: Session,
    run_id: uuid.UUID,
    last_sequence: int,
) -> list[dict]:
    """
    查询数据库中已有的历史事件。

    参数：
        db: 数据库会话。
        run_id: Run 的 UUID。
        last_sequence: 上次接收到的最后 sequence，仅返回后续事件。

    返回：
        list[dict]: 事件字典列表。
    """
    query = (
        db.query(AgentEvent)
        .filter(AgentEvent.run_id == run_id)
        .order_by(AgentEvent.sequence)
    )
    if last_sequence > 0:
        query = query.filter(AgentEvent.sequence > last_sequence)

    events = query.all()
    return [
        {
            "id": str(evt.id),
            "run_id": str(evt.run_id),
            "event_type": evt.event_type,
            "agent_name": evt.agent_name,
            "data": evt.data,
            "sequence": evt.sequence,
            "created_at": evt.created_at.isoformat() if evt.created_at else None,
        }
        for evt in events
    ]
