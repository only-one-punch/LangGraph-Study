"""
记忆管理 API 路由。

提供记忆提案查询、审批/拒绝、记忆列表等端点，
供前端 Memory UI 调用。
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.memory_item import MemoryItem, MemoryScope, MemoryStatus, MemoryType

router = APIRouter(tags=["memory"])


class MemoryProposalResponse(BaseModel):
    """
    功能：
        记忆提案响应模型。

    属性：
        id: 记忆 ID。
        content: 记忆内容。
        memory_type: 记忆类型。
        importance: 重要性评分。
        status: 当前状态。
        created_at: 创建时间。
    """
    id: str
    content: str
    memory_type: str
    importance: int
    status: str
    created_at: str | None = None


class MemoryProposalListResponse(BaseModel):
    """
    功能：
        记忆提案列表响应。

    属性：
        items: 提案列表。
        total: 总数。
    """
    items: list[MemoryProposalResponse]
    total: int


class MemoryItemResponse(BaseModel):
    """
    功能：
        记忆详情响应模型。

    属性：
        id: 记忆 ID。
        content: 记忆内容。
        memory_type: 记忆类型。
        scope: 作用域。
        importance: 重要性。
        status: 状态。
        confidence: 置信度。
        source_summary: 来源摘要。
        created_at: 创建时间。
        updated_at: 更新时间。
        has_embedding: 是否已有向量。
    """
    id: str
    content: str
    memory_type: str
    scope: str
    importance: int
    status: str
    confidence: float | None = None
    source_summary: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    has_embedding: bool = False


class MemoryItemListResponse(BaseModel):
    """
    功能：
        记忆列表响应模型。

    属性：
        items: 记忆列表。
        total: 总数。
    """
    items: list[MemoryItemResponse]
    total: int


class ApprovalResponse(BaseModel):
    """
    功能：
        审批操作响应模型。

    属性：
        id: 记忆 ID。
        status: 更新后的状态。
        message: 操作结果消息。
    """
    id: str
    status: str
    message: str


@router.get("/memory/proposals", response_model=MemoryProposalListResponse)
def list_proposals(
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict:
    """
    功能：
        查询 pending_approval 状态的记忆提案。

    参数：
        limit: 返回数量上限。
        offset: 偏移量。
        db: 数据库会话。

    返回：
        dict: 包含 items 和 total 的提案列表。
    """
    query = db.query(MemoryItem).filter(
        MemoryItem.status == MemoryStatus.pending_approval,
    )
    total = query.count()
    items = query.order_by(MemoryItem.created_at.desc()).offset(offset).limit(limit).all()

    return {
        "items": [
            MemoryProposalResponse(
                id=str(item.id),
                content=item.content,
                memory_type=item.memory_type.value,
                importance=item.importance,
                status=item.status.value,
                created_at=item.created_at.isoformat() if item.created_at else None,
            )
            for item in items
        ],
        "total": total,
    }


@router.get("/memory/items", response_model=MemoryItemListResponse)
def list_memory_items(
    scope: str | None = None,
    memory_type: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict:
    """
    功能：
        查询记忆列表，支持按 scope、memory_type、status 过滤。

    参数：
        scope: 作用域过滤。
        memory_type: 记忆类型过滤。
        status: 状态过滤。
        limit: 返回数量上限。
        offset: 偏移量。
        db: 数据库会话。

    返回：
        dict: 包含 items 和 total 的记忆列表。
    """
    query = db.query(MemoryItem)

    if scope:
        try:
            query = query.filter(MemoryItem.scope == MemoryScope(scope))
        except ValueError:
            pass
    if memory_type:
        try:
            query = query.filter(MemoryItem.memory_type == MemoryType(memory_type))
        except ValueError:
            pass
    if status:
        try:
            query = query.filter(MemoryItem.status == MemoryStatus(status))
        except ValueError:
            pass

    total = query.count()
    items = query.order_by(MemoryItem.created_at.desc()).offset(offset).limit(limit).all()

    # 检查是否有 embedding
    from app.models.memory_embedding import MemoryEmbedding
    result_items = []
    for item in items:
        has_emb = db.query(MemoryEmbedding).filter(
            MemoryEmbedding.memory_item_id == item.id,
        ).first() is not None
        result_items.append(MemoryItemResponse(
            id=str(item.id),
            content=item.content,
            memory_type=item.memory_type.value,
            scope=item.scope.value,
            importance=item.importance,
            status=item.status.value,
            confidence=item.confidence,
            source_summary=item.source_summary,
            created_at=item.created_at.isoformat() if item.created_at else None,
            updated_at=item.updated_at.isoformat() if item.updated_at else None,
            has_embedding=has_emb,
        ))

    return {"items": result_items, "total": total}


@router.get("/memory/items/{item_id}", response_model=MemoryItemResponse)
def get_memory_item(
    item_id: str,
    db: Session = Depends(get_db),
) -> dict:
    """
    功能：
        查询单条记忆详情。

    参数：
        item_id: 记忆 UUID。
        db: 数据库会话。

    返回：
        dict: 记忆详情。

    异常：
        404: 记忆不存在。
    """
    try:
        item_uuid = uuid.UUID(item_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的 item_id 格式")

    item = db.query(MemoryItem).filter(MemoryItem.id == item_uuid).first()
    if not item:
        raise HTTPException(status_code=404, detail="记忆不存在")

    from app.models.memory_embedding import MemoryEmbedding
    has_emb = db.query(MemoryEmbedding).filter(
        MemoryEmbedding.memory_item_id == item.id,
    ).first() is not None

    return MemoryItemResponse(
        id=str(item.id),
        content=item.content,
        memory_type=item.memory_type.value,
        scope=item.scope.value,
        importance=item.importance,
        status=item.status.value,
        confidence=item.confidence,
        source_summary=item.source_summary,
        created_at=item.created_at.isoformat() if item.created_at else None,
        updated_at=item.updated_at.isoformat() if item.updated_at else None,
        has_embedding=has_emb,
    )


@router.post("/memory/items/{item_id}/approve", response_model=ApprovalResponse)
def approve_memory_item(
    item_id: str,
    db: Session = Depends(get_db),
) -> dict:
    """
    功能：
        审批记忆提案。

        将 pending_approval 状态改为 active，
        并生成 embedding 写入 memory_embeddings 表。
        embedding 生成失败时返回 500，前端可重试。

    参数：
        item_id: 记忆 UUID。
        db: 数据库会话。

    返回：
        dict: 审批结果。

    异常：
        404: 记忆不存在或状态不是 pending_approval。
        500: embedding 生成失败。
    """
    try:
        item_uuid = uuid.UUID(item_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的 item_id 格式")

    item = db.query(MemoryItem).filter(MemoryItem.id == item_uuid).first()
    if not item:
        raise HTTPException(status_code=404, detail="记忆不存在")
    if item.status != MemoryStatus.pending_approval:
        raise HTTPException(status_code=400, detail="记忆不是 pending_approval 状态")

    # 生成 embedding 并写入
    try:
        from app.memory.embedding import embedding_service
        from app.memory.retrieval import memory_retrieval_service

        embedding = embedding_service.embed_text(item.content)
        memory_retrieval_service.store_embedding(
            db, item.id, embedding,
            model_name=settings.embedding_model,
        )
    except Exception as exc:
        logger.error("Embedding 生成失败: %s", exc)
        raise HTTPException(status_code=500, detail=f"Embedding 生成失败: {exc}")

    # 更新状态为 active
    item.status = MemoryStatus.active
    db.commit()

    return ApprovalResponse(
        id=str(item.id),
        status=item.status.value,
        message="记忆已审批并激活",
    )


@router.post("/memory/items/{item_id}/reject", response_model=ApprovalResponse)
def reject_memory_item(
    item_id: str,
    db: Session = Depends(get_db),
) -> dict:
    """
    功能：
        拒绝记忆提案，将状态改为 disabled。

    参数：
        item_id: 记忆 UUID。
        db: 数据库会话。

    返回：
        dict: 操作结果。

    异常：
        404: 记忆不存在。
    """
    try:
        item_uuid = uuid.UUID(item_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的 item_id 格式")

    item = db.query(MemoryItem).filter(MemoryItem.id == item_uuid).first()
    if not item:
        raise HTTPException(status_code=404, detail="记忆不存在")

    item.status = MemoryStatus.disabled
    db.commit()

    return ApprovalResponse(
        id=str(item.id),
        status=item.status.value,
        message="记忆已拒绝",
    )


# 日志
import logging

logger = logging.getLogger(__name__)
