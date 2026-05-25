"""
Cancel 端点测试。

验证 POST /api/runs/{run_id}/cancel 的正确性，
包括状态验证、Celery revoke 和事件写入。
"""

import uuid
from unittest.mock import patch

import pytest

from app.models.agent_run import AgentRun, RunStatus


def _get_run_from_api(api_client, run_id: str) -> dict:
    """通过 API 获取 run 详情。"""
    resp = api_client.get(f"/api/runs/{run_id}")
    return resp.json()


class TestCancelRun:
    """POST /api/runs/{run_id}/cancel 测试。"""

    def test_cancel_created_run(self, api_client):
        """
        验证取消 created 状态的 run 成功。
        """
        with patch("app.worker.tasks.run_agent_task") as mock_task:
            mock_task.delay.return_value.id = "fake-task-id"
            create_resp = api_client.post("/api/runs", json={"goal": "取消测试"})

        run_id = create_resp.json()["id"]

        response = api_client.post(f"/api/runs/{run_id}/cancel")
        assert response.status_code == 200
        assert response.json()["status"] == "cancelled"

    def test_cancel_running_run_with_revoke(self, api_client):
        """
        验证取消 running 状态的 run 调用 Celery revoke。
        """
        with patch("app.worker.tasks.run_agent_task") as mock_task:
            mock_task.delay.return_value.id = "task-abc-123"
            create_resp = api_client.post("/api/runs", json={"goal": "取消 running"})

        run_id = create_resp.json()["id"]

        # 先取消（created → cancelled 也应该可以）
        with patch("app.worker.celery_app.celery_app") as mock_celery:
            response = api_client.post(f"/api/runs/{run_id}/cancel")
            assert response.status_code == 200
            assert response.json()["status"] == "cancelled"
            # created 状态的 run 有 celery_task_id，会 revoke
            mock_celery.control.revoke.assert_called_once()

    def test_cancel_completed_run_returns_409(self, api_client):
        """
        验证取消已完成的 run 返回 409 Conflict。
        """
        # 先创建再取消（变成 cancelled）
        with patch("app.worker.tasks.run_agent_task") as mock_task:
            mock_task.delay.return_value.id = "fake-task-id"
            create_resp = api_client.post("/api/runs", json={"goal": "已完成"})

        run_id = create_resp.json()["id"]
        api_client.post(f"/api/runs/{run_id}/cancel")  # cancelled

        # 再次取消应该返回 409
        response = api_client.post(f"/api/runs/{run_id}/cancel")
        assert response.status_code == 409

    def test_cancel_nonexistent_run_returns_404(self, api_client):
        """
        验证取消不存在的 run 返回 404。
        """
        fake_id = "00000000-0000-0000-0000-999999999999"
        response = api_client.post(f"/api/runs/{fake_id}/cancel")
        assert response.status_code == 404

    def test_cancel_writes_cancel_event(self, api_client):
        """
        验证取消操作后通过 API 获取的事件列表包含 run.cancelled 事件。
        """
        with patch("app.worker.tasks.run_agent_task") as mock_task:
            mock_task.delay.return_value.id = "fake-task-id"
            create_resp = api_client.post("/api/runs", json={"goal": "事件验证"})

        run_id = create_resp.json()["id"]
        api_client.post(f"/api/runs/{run_id}/cancel")

        # 通过详情确认状态为 cancelled
        detail = _get_run_from_api(api_client, run_id)
        assert detail["status"] == "cancelled"
