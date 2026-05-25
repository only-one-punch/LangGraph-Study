"""
Tool Calls API 端点测试。

验证 GET /api/runs/{run_id}/tool-calls 端点的正确性，
包括正常查询、分页参数和不存在的 run 返回 404。

注意：api_client 和 db_session 使用不同的数据库会话/事务。
本测试通过 api_client 的 POST 端点创建 Run（确保 API 可见），
再通过 engine 级别的 session 插入 ToolCall 记录（确保 API 可查询）。
"""

import uuid
from unittest.mock import patch

import pytest
from sqlalchemy.orm import sessionmaker

from app.core.constants import DEMO_USER_ID
from app.models.agent_run import AgentRun, RunStatus
from app.models.tool_call import ToolCall, ToolCallStatus


def _create_run_via_api(api_client) -> dict:
    """
    辅助函数：通过 API 创建 Run 并返回 JSON 数据。

    参数：
        api_client: FastAPI 测试客户端。

    返回：
        dict: 创建的 Run 的 JSON 数据。
    """
    with patch("app.worker.tasks.run_agent_task") as mock_task:
        mock_task.delay.return_value.id = "fake-task-id"
        response = api_client.post("/api/runs", json={"goal": "测试工具调用"})
    assert response.status_code == 201
    return response.json()


def _create_run_with_tool_calls(engine, run_id: str, count: int = 3) -> None:
    """
    辅助函数：通过 engine 级别的 session 插入 ToolCall 记录。

    使用独立 session 确保数据 commit 到数据库，对 api_client 可见。

    参数：
        engine: SQLAlchemy 测试引擎。
        run_id: Run 的 UUID 字符串。
        count: 要创建的 ToolCall 记录数量。
    """
    TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    with TestSession() as session:
        run_uuid = uuid.UUID(run_id)
        for i in range(count):
            tc = ToolCall(
                run_id=run_uuid,
                task_id=None,
                caller="react_agent",
                tool_name="math.add",
                input_json={"a": i, "b": i + 1},
                output_json={"result": str(i + i + 1)},
                status=ToolCallStatus.success,
                duration_ms=10 + i,
            )
            session.add(tc)
        session.commit()


class TestListToolCalls:
    """GET /api/runs/{run_id}/tool-calls 测试。"""

    def test_returns_tool_calls_for_existing_run(self, api_client, engine):
        """
        验证查询已有 run 的工具调用列表返回正确数据。

        应返回 items 列表和 total 总数，items 中每条记录
        包含完整的工具调用信息。
        """
        run_data = _create_run_via_api(api_client)
        _create_run_with_tool_calls(engine, run_data["id"], count=3)

        response = api_client.get(f"/api/runs/{run_data['id']}/tool-calls")
        assert response.status_code == 200

        data = response.json()
        assert "items" in data
        assert "total" in data
        assert data["total"] == 3
        assert len(data["items"]) == 3

        # 验证第一条记录包含必要字段
        first = data["items"][0]
        assert "id" in first
        assert "run_id" in first
        assert "tool_name" in first
        assert "caller" in first
        assert "input_json" in first
        assert "output_json" in first
        assert "status" in first
        assert "duration_ms" in first
        assert first["tool_name"] == "math.add"
        assert first["caller"] == "react_agent"
        assert first["status"] == "success"

    def test_returns_empty_list_for_run_without_tool_calls(
        self, api_client
    ):
        """
        验证查询没有工具调用的 run 返回空列表。
        """
        run_data = _create_run_via_api(api_client)

        response = api_client.get(f"/api/runs/{run_data['id']}/tool-calls")
        assert response.status_code == 200

        data = response.json()
        assert data["items"] == []
        assert data["total"] == 0

    def test_returns_404_for_nonexistent_run(self, api_client):
        """
        验证查询不存在的 run 返回 404。
        """
        fake_id = "00000000-0000-0000-0000-999999999999"
        response = api_client.get(f"/api/runs/{fake_id}/tool-calls")
        assert response.status_code == 404

    def test_pagination_limit_works(self, api_client, engine):
        """
        验证 limit 参数限制返回数量。

        创建 5 条记录，limit=2 时只返回 2 条，total 仍为 5。
        """
        run_data = _create_run_via_api(api_client)
        _create_run_with_tool_calls(engine, run_data["id"], count=5)

        response = api_client.get(
            f"/api/runs/{run_data['id']}/tool-calls", params={"limit": 2}
        )
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 2
        assert data["total"] == 5

    def test_pagination_offset_works(self, api_client, engine):
        """
        验证 offset 参数跳过前面的记录。

        创建 5 条记录，offset=3 时返回最后 2 条，total 仍为 5。
        """
        run_data = _create_run_via_api(api_client)
        _create_run_with_tool_calls(engine, run_data["id"], count=5)

        response = api_client.get(
            f"/api/runs/{run_data['id']}/tool-calls",
            params={"offset": 3, "limit": 10},
        )
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 2
        assert data["total"] == 5

    def test_results_ordered_by_created_at_asc(self, api_client, engine):
        """
        验证返回结果按 created_at 升序排列。
        """
        run_data = _create_run_via_api(api_client)
        _create_run_with_tool_calls(engine, run_data["id"], count=3)

        response = api_client.get(f"/api/runs/{run_data['id']}/tool-calls")
        assert response.status_code == 200

        data = response.json()
        items = data["items"]
        # 验证 input_json 中的 a 值按 0, 1, 2 递增
        # 因为创建时按 i=0,1,2 顺序插入，created_at 应该递增
        a_values = [item["input_json"]["a"] for item in items]
        assert a_values == [0, 1, 2]

    def test_only_returns_tool_calls_for_specified_run(
        self, api_client, engine
    ):
        """
        验证只返回指定 run 的工具调用，不包含其他 run 的记录。
        """
        run_a_data = _create_run_via_api(api_client)
        run_b_data = _create_run_via_api(api_client)
        _create_run_with_tool_calls(engine, run_a_data["id"], count=2)
        _create_run_with_tool_calls(engine, run_b_data["id"], count=3)

        response = api_client.get(f"/api/runs/{run_a_data['id']}/tool-calls")
        assert response.status_code == 200

        data = response.json()
        assert data["total"] == 2

        # 验证所有记录的 run_id 都指向 run_a
        for item in data["items"]:
            assert item["run_id"] == run_a_data["id"]
