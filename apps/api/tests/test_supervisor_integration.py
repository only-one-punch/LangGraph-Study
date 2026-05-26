"""
Unit 4 集成测试：Worker Supervisor 模式和 Tasks API。

覆盖：
- _run_with_supervisor Worker 分支
- SUPERVISOR_MODE 环境变量控制
- GET /api/runs/{run_id}/tasks 端点
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest

from app.models.agent_run import RunStatus


# ---- Worker Supervisor 模式测试 ----


class TestWorkerSupervisorMode:
    """Worker Supervisor 模式分支测试。"""

    def test_supervisor_mode_enabled_routes_to_supervisor(self) -> None:
        """
        SUPERVISOR_MODE=enabled 时调用 _run_with_supervisor。
        """
        from app.worker import tasks as task_module

        test_run_id = str(uuid.uuid4())

        mock_session = MagicMock()
        mock_run = MagicMock()
        mock_run.status = RunStatus.created
        mock_session.query.return_value.filter.return_value.first.return_value = mock_run

        with patch("app.db.session.SessionLocal", return_value=mock_session):
            with patch("app.core.config.settings") as mock_settings:
                mock_settings.openai_api_key = "sk-test"
                with patch.dict("os.environ", {"SUPERVISOR_MODE": "enabled"}):
                    with patch.object(task_module, "_run_with_supervisor") as mock_supervisor:
                        task_module.run_agent_task(test_run_id)
                        mock_supervisor.assert_called_once()

    def test_supervisor_mode_disabled_routes_to_graph(self) -> None:
        """
        SUPERVISOR_MODE 为空时使用 P3 _run_with_graph。
        """
        from app.worker import tasks as task_module

        test_run_id = str(uuid.uuid4())

        mock_session = MagicMock()
        mock_run = MagicMock()
        mock_run.status = RunStatus.created
        mock_session.query.return_value.filter.return_value.first.return_value = mock_run

        with patch("app.db.session.SessionLocal", return_value=mock_session):
            with patch("app.core.config.settings") as mock_settings:
                mock_settings.openai_api_key = "sk-test"
                with patch.dict("os.environ", {"SUPERVISOR_MODE": ""}):
                    with patch.object(task_module, "_run_with_graph") as mock_graph:
                        task_module.run_agent_task(test_run_id)
                        mock_graph.assert_called_once()


# ---- Tasks API 测试 ----


class TestTasksAPI:
    """GET /api/runs/{run_id}/tasks 端点测试。"""

    def test_list_tasks_returns_empty_for_new_run(self, api_client) -> None:
        """
        新创建的 Run 没有任务，返回空列表。
        """
        response = api_client.post("/api/runs", json={"goal": "测试任务列表"})
        run_id = response.json()["id"]

        response = api_client.get(f"/api/runs/{run_id}/tasks")

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["items"] == []

    def test_list_tasks_nonexistent_run_returns_404(self, api_client) -> None:
        """
        查询不存在的 Run 返回 404。
        """
        fake_id = str(uuid.uuid4())
        response = api_client.get(f"/api/runs/{fake_id}/tasks")

        assert response.status_code == 404

    def test_list_tasks_with_tasks_returns_ordered(self, api_client, engine, tables) -> None:
        """
        有任务的 Run 返回按 order_index 排序的列表。

        使用 api_client 同一个 engine 创建数据，确保事务可见。
        """
        from sqlalchemy.orm import sessionmaker
        from app.models.agent_run import AgentRun
        from app.models.agent_task import AgentTask, TaskStatus
        from app.core.constants import DEMO_USER_ID

        TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

        with TestSession() as db:
            run = AgentRun(
                user_id=DEMO_USER_ID,
                goal="带任务的测试",
                status=RunStatus.running,
            )
            db.add(run)
            db.commit()
            db.refresh(run)

            for i, (agent, status) in enumerate([
                ("research", TaskStatus.completed),
                ("builder", TaskStatus.pending),
            ], start=1):
                task = AgentTask(
                    id=uuid.uuid4(),
                    run_id=run.id,
                    agent_name=agent,
                    description=f"任务 {i}",
                    order_index=i,
                    status=status,
                )
                if status == TaskStatus.completed:
                    task.output_summary = f"{agent} 完成"
                db.add(task)
            db.commit()

            run_id = str(run.id)

        response = api_client.get(f"/api/runs/{run_id}/tasks")

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        assert data["items"][0]["agent_name"] == "research"
        assert data["items"][0]["status"] == "completed"
        assert data["items"][0]["output_summary"] == "research 完成"
        assert data["items"][1]["agent_name"] == "builder"
        assert data["items"][1]["status"] == "pending"

    def test_task_response_has_required_fields(self, api_client, engine, tables) -> None:
        """
        TaskResponse 包含所有必需字段。
        """
        from sqlalchemy.orm import sessionmaker
        from app.models.agent_run import AgentRun
        from app.models.agent_task import AgentTask, TaskStatus
        from app.core.constants import DEMO_USER_ID

        TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

        with TestSession() as db:
            run = AgentRun(
                user_id=DEMO_USER_ID,
                goal="字段验证",
                status=RunStatus.running,
            )
            db.add(run)
            db.commit()
            db.refresh(run)

            task = AgentTask(
                id=uuid.uuid4(),
                run_id=run.id,
                agent_name="reviewer",
                description="审查代码",
                order_index=1,
                status=TaskStatus.failed,
                output_summary="审查未通过：缺少测试",
            )
            db.add(task)
            db.commit()

            run_id = str(run.id)

        response = api_client.get(f"/api/runs/{run_id}/tasks")
        item = response.json()["items"][0]

        assert "id" in item
        assert item["agent_name"] == "reviewer"
        assert item["description"] == "审查代码"
        assert item["status"] == "failed"
        assert item["output_summary"] == "审查未通过：缺少测试"
        assert item["order_index"] == 1
