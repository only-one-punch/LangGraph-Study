"""
Memory API 集成测试。

验证记忆提案查询、审批/拒绝、记忆列表等端点的正确性。
"""

import uuid

import pytest
from sqlalchemy.orm import sessionmaker

from app.models.memory_item import MemoryItem, MemoryScope, MemoryStatus, MemoryType


def _make_memory(**overrides) -> MemoryItem:
    """
    创建测试用 MemoryItem，提供合理默认值。

    参数：
        **overrides: 覆盖默认字段值。

    返回：
        MemoryItem: 测试用记忆条目实例。
    """
    defaults = dict(
        content="测试记忆",
        memory_type=MemoryType.semantic,
        scope=MemoryScope.project,
        status=MemoryStatus.pending_approval,
        importance=5,
        confidence=0.8,
    )
    defaults.update(overrides)
    return MemoryItem(**defaults)


@pytest.fixture
def memory_db(api_client, engine, tables):
    """
    提供与 api_client 共享连接的数据库会话。

    因为 api_client 的 get_db 使用 engine 绑定的 session，
    所以这里也用同一 engine 创建 session 并 commit，
    确保 API 能读到写入的测试数据。

    返回：
        Session: 与 api_client 共享的数据库会话。
    """
    TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = TestSession()
    yield session
    # 安全清理：先 rollback 再删除
    try:
        session.rollback()
        session.query(MemoryItem).delete(synchronize_session=False)
        session.commit()
    except Exception:
        session.rollback()
    finally:
        session.close()


class TestListProposals:
    """GET /api/memory/proposals 端点测试。"""

    def test_list_proposals_returns_correct_format(self, api_client):
        """
        验证返回格式包含 items 和 total 字段。
        """
        response = api_client.get("/api/memory/proposals")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert isinstance(data["items"], list)

    def test_list_proposals_only_shows_pending(self, api_client, memory_db):
        """
        验证只返回 pending_approval 状态的提案。
        """
        memory_db.add_all([
            _make_memory(content="测试提案", status=MemoryStatus.pending_approval),
            _make_memory(content="已激活记忆", status=MemoryStatus.active),
        ])
        memory_db.commit()

        response = api_client.get("/api/memory/proposals")
        assert response.status_code == 200
        for item in response.json()["items"]:
            assert item["status"] == "pending_approval"

    def test_list_proposals_pagination(self, api_client, memory_db):
        """
        验证分页参数 limit 和 offset 正常工作。
        """
        for i in range(3):
            memory_db.add(_make_memory(content=f"提案 {i}", importance=i))
        memory_db.commit()

        response = api_client.get("/api/memory/proposals?limit=2&offset=0")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) <= 2
        assert data["total"] >= 3


class TestListMemoryItems:
    """GET /api/memory/items 端点测试。"""

    def test_list_items_returns_correct_format(self, api_client):
        """
        验证返回格式。
        """
        response = api_client.get("/api/memory/items")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data

    def test_list_items_filter_by_status(self, api_client, memory_db):
        """
        验证按 status 过滤。
        """
        memory_db.add_all([
            _make_memory(content="活跃记忆", status=MemoryStatus.active),
            _make_memory(content="禁用记忆", status=MemoryStatus.disabled),
        ])
        memory_db.commit()

        response = api_client.get("/api/memory/items?status=active")
        assert response.status_code == 200
        for item in response.json()["items"]:
            assert item["status"] == "active"

    def test_list_items_filter_by_memory_type(self, api_client, memory_db):
        """
        验证按 memory_type 过滤。
        """
        memory_db.add_all([
            _make_memory(content="语义记忆", memory_type=MemoryType.semantic, status=MemoryStatus.active),
            _make_memory(content="偏好记忆", memory_type=MemoryType.user_preference, status=MemoryStatus.active),
        ])
        memory_db.commit()

        response = api_client.get("/api/memory/items?memory_type=semantic")
        assert response.status_code == 200
        for item in response.json()["items"]:
            assert item["memory_type"] == "semantic"


class TestGetMemoryItem:
    """GET /api/memory/items/{item_id} 端点测试。"""

    def test_get_existing_item(self, api_client, memory_db):
        """
        验证获取存在的记忆详情。
        """
        item = _make_memory(
            content="测试记忆详情",
            memory_type=MemoryType.episodic,
            scope=MemoryScope.agent,
            status=MemoryStatus.active,
        )
        memory_db.add(item)
        memory_db.commit()

        response = api_client.get(f"/api/memory/items/{item.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["content"] == "测试记忆详情"
        assert data["memory_type"] == "episodic"

    def test_get_nonexistent_item_returns_404(self, api_client):
        """
        验证查询不存在的记忆返回 404。
        """
        fake_id = str(uuid.uuid4())
        response = api_client.get(f"/api/memory/items/{fake_id}")
        assert response.status_code == 404

    def test_get_invalid_uuid_returns_400(self, api_client):
        """
        验证无效 UUID 格式返回 400。
        """
        response = api_client.get("/api/memory/items/not-a-uuid")
        assert response.status_code == 400


class TestApproveMemoryItem:
    """POST /api/memory/items/{item_id}/approve 端点测试。"""

    def test_approve_pending_item(self, api_client, memory_db, monkeypatch):
        """
        验证审批 pending 提案成功（mock embedding 服务）。
        """
        item = _make_memory(content="待审批记忆", importance=6)
        memory_db.add(item)
        memory_db.commit()

        # Mock embedding 生成和存储，避免真实 API 调用
        from app.memory import embedding as emb_mod
        from app.memory import retrieval as ret_mod
        monkeypatch.setattr(emb_mod.embedding_service, "embed_text", lambda text: [0.1] * 1536)
        monkeypatch.setattr(
            ret_mod.memory_retrieval_service, "store_embedding",
            lambda session, mid, emb, model_name=None: None,
        )

        response = api_client.post(f"/api/memory/items/{item.id}/approve")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "active"
        assert "已审批" in data["message"]

    def test_approve_non_pending_returns_400(self, api_client, memory_db):
        """
        验证审批非 pending 状态的记忆返回 400。
        """
        item = _make_memory(content="已激活", status=MemoryStatus.active)
        memory_db.add(item)
        memory_db.commit()

        response = api_client.post(f"/api/memory/items/{item.id}/approve")
        assert response.status_code == 400

    def test_approve_nonexistent_returns_404(self, api_client):
        """
        验证审批不存在的记忆返回 404。
        """
        fake_id = str(uuid.uuid4())
        response = api_client.post(f"/api/memory/items/{fake_id}/approve")
        assert response.status_code == 404


class TestRejectMemoryItem:
    """POST /api/memory/items/{item_id}/reject 端点测试。"""

    def test_reject_pending_item(self, api_client, memory_db):
        """
        验证拒绝 pending 提案成功。
        """
        item = _make_memory(content="待拒绝记忆", importance=4)
        memory_db.add(item)
        memory_db.commit()

        response = api_client.post(f"/api/memory/items/{item.id}/reject")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "disabled"

    def test_reject_nonexistent_returns_404(self, api_client):
        """
        验证拒绝不存在的记忆返回 404。
        """
        fake_id = str(uuid.uuid4())
        response = api_client.post(f"/api/memory/items/{fake_id}/reject")
        assert response.status_code == 404
