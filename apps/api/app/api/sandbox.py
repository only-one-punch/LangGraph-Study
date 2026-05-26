"""
Sandbox Artifact 路由。

提供沙箱产物的列表查询和文件内容获取端点，
支持按 run_id 筛选 Builder Agent 在 Docker 沙箱中生成的文件。
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.agent_run import AgentRun
from app.models.sandbox_artifact import SandboxArtifact
from app.schemas.sandbox import (
    ArtifactContentResponse,
    ArtifactListResponse,
    ArtifactResponse,
)

router = APIRouter(tags=["sandbox"])


@router.get("/runs/{run_id}/artifacts", response_model=ArtifactListResponse)
def list_artifacts(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    查询指定 Run 的所有沙箱产物。

    按 file_path 升序排列，返回文件路径、名称、语言标识和安全等级。

    参数：
        run_id: Run 的 UUID 主键。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        dict: 包含 items 列表和 total 总数的字典。

    异常：
        HTTPException: 404 当 run 不存在时。
    """
    # 先验证 run 存在
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    query = db.query(SandboxArtifact).filter(SandboxArtifact.run_id == run_id)

    total = query.count()
    items = query.order_by(SandboxArtifact.file_path.asc()).all()

    return {"items": items, "total": total}


@router.get(
    "/runs/{run_id}/artifacts/{artifact_id}/content",
    response_model=ArtifactContentResponse,
)
def get_artifact_content(
    run_id: uuid.UUID,
    artifact_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> SandboxArtifact:
    """
    获取指定沙箱产物的文件内容。

    返回文件的完整内容、语言标识和文件名，供前端 Monaco Editor 渲染。

    参数：
        run_id: Run 的 UUID 主键。
        artifact_id: SandboxArtifact 的 UUID 主键。
        db: 数据库会话（FastAPI 依赖注入）。

    返回：
        SandboxArtifact: 包含 content 字段的沙箱产物记录。

    异常：
        HTTPException: 404 当 run 或 artifact 不存在时。
    """
    # 先验证 run 存在
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    artifact = (
        db.query(SandboxArtifact)
        .filter(
            SandboxArtifact.id == artifact_id,
            SandboxArtifact.run_id == run_id,
        )
        .first()
    )
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")

    return artifact
