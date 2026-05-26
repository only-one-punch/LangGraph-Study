"""
Eval API 集成测试。

验证评估用例的 CRUD 端点、评估结果查询、统计聚合和评估触发的正确性。
"""

import uuid

import pytest

from app.models.eval_case import EvalCase


class TestListEvalCases:
    """GET /api/evals/cases 列表查询测试。"""

    def test_list_eval_cases_returns_list_format(self, api_client):
        """
        验证查询评估用例返回正确的列表格式。

        应返回 200 状态码，包含 items 和 total 字段。
        """
        response = api_client.get("/api/evals/cases")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert isinstance(data["items"], list)

    def test_list_eval_cases_with_is_active_filter(self, api_client):
        """
        验证 is_active 筛选参数正常工作。

        筛选 is_active=true 时应仅返回启用的用例。
        """
        response = api_client.get("/api/evals/cases", params={"is_active": True})
        assert response.status_code == 200
        data = response.json()
        for item in data["items"]:
            assert item["is_active"] is True


class TestCreateEvalCase:
    """POST /api/evals/cases 创建评估用例测试。"""

    def test_create_eval_case_returns_created(self, api_client):
        """
        验证创建评估用例返回 201 和完整记录。

        正常创建应返回 201 状态码，id 非空，
        name 和 description 与输入一致。
        """
        payload = {
            "name": "测试用例",
            "description": "这是一个测试评估用例",
            "difficulty": "easy",
            "expected_tools": ["docs.read"],
            "assertions": {"max_steps": 5},
        }
        response = api_client.post("/api/evals/cases", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert data["id"] is not None
        assert data["name"] == "测试用例"
        assert data["description"] == "这是一个测试评估用例"
        assert data["difficulty"] == "easy"
        assert data["expected_tools"] == ["docs.read"]
        assert data["assertions"] == {"max_steps": 5}
        assert data["is_active"] is True
        assert data["created_at"] is not None
        assert data["updated_at"] is not None

    def test_create_eval_case_with_minimal_fields(self, api_client):
        """
        验证仅提供必填字段可成功创建。

        只提供 name 和 description，其他字段为可选。
        """
        payload = {
            "name": "最小用例",
            "description": "仅包含必填字段",
        }
        response = api_client.post("/api/evals/cases", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "最小用例"
        assert data["difficulty"] is None
        assert data["expected_tools"] is None

    def test_create_eval_case_missing_name_returns_422(self, api_client):
        """
        验证缺少必填字段 name 返回 422 验证错误。
        """
        payload = {"description": "缺少 name 字段"}
        response = api_client.post("/api/evals/cases", json=payload)
        assert response.status_code == 422

    def test_create_eval_case_missing_description_returns_422(self, api_client):
        """
        验证缺少必填字段 description 返回 422 验证错误。
        """
        payload = {"name": "缺少描述"}
        response = api_client.post("/api/evals/cases", json=payload)
        assert response.status_code == 422

    def test_create_eval_case_empty_name_returns_422(self, api_client):
        """
        验证空 name 返回 422 验证错误。
        """
        payload = {"name": "", "description": "名称为空"}
        response = api_client.post("/api/evals/cases", json=payload)
        assert response.status_code == 422

    def test_create_eval_case_empty_description_returns_422(self, api_client):
        """
        验证空 description 返回 422 验证错误。
        """
        payload = {"name": "描述为空", "description": ""}
        response = api_client.post("/api/evals/cases", json=payload)
        assert response.status_code == 422


class TestGetEvalCase:
    """GET /api/evals/cases/{case_id} 详情查询测试。"""

    def test_get_eval_case_returns_detail(self, api_client):
        """
        验证查询已有评估用例返回完整详情。
        """
        # 先创建一个用例
        create_resp = api_client.post(
            "/api/evals/cases",
            json={
                "name": "详情查询测试",
                "description": "测试详情查询",
                "difficulty": "medium",
            },
        )
        case_id = create_resp.json()["id"]

        response = api_client.get(f"/api/evals/cases/{case_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == case_id
        assert data["name"] == "详情查询测试"
        assert data["description"] == "测试详情查询"
        assert data["difficulty"] == "medium"

    def test_get_nonexistent_eval_case_returns_404(self, api_client):
        """
        验证查询不存在的评估用例返回 404。
        """
        fake_id = "00000000-0000-0000-0000-999999999999"
        response = api_client.get(f"/api/evals/cases/{fake_id}")
        assert response.status_code == 404


class TestListEvalResults:
    """GET /api/evals/results 评估结果列表测试。"""

    def test_list_eval_results_returns_list_format(self, api_client):
        """
        验证查询评估结果返回正确的列表格式。
        """
        response = api_client.get("/api/evals/results")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert isinstance(data["items"], list)

    def test_list_eval_results_filter_by_case_id(self, api_client):
        """
        验证按 case_id 筛选评估结果。

        使用不存在的 case_id 筛选应返回空列表。
        """
        fake_case_id = "00000000-0000-0000-0000-999999999999"
        response = api_client.get(
            "/api/evals/results", params={"case_id": fake_case_id}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["total"] == 0

    def test_list_eval_results_with_valid_case_id(self, api_client):
        """
        验证使用有效 case_id 筛选评估结果。

        通过 API 创建评估用例，再通过内部 session 插入结果，
        然后按 case_id 筛选验证。
        """
        # 通过 API 创建评估用例
        create_resp = api_client.post(
            "/api/evals/cases",
            json={
                "name": "结果筛选测试",
                "description": "用于筛选结果测试",
            },
        )
        assert create_resp.status_code == 201
        case_id = create_resp.json()["id"]

        # 通过 api_client 共享的 session 插入评估结果
        from app.main import app as fastapi_app
        from app.db.session import get_db
        from app.models.eval_result import EvalResult

        db_gen = fastapi_app.dependency_overrides[get_db]()
        db = next(db_gen)
        eval_result = EvalResult(
            eval_case_id=uuid.UUID(case_id),
            task_success=True,
            tool_correctness=0.9,
            loop_efficiency=5,
        )
        db.add(eval_result)
        db.commit()

        # 按该 case_id 筛选
        response = api_client.get(
            "/api/evals/results", params={"case_id": case_id}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        for item in data["items"]:
            assert item["eval_case_id"] == case_id


class TestGetEvalStats:
    """GET /api/evals/stats 统计聚合测试。"""

    def test_stats_returns_zero_when_no_results(self, api_client):
        """
        验证无评估结果时统计 API 返回零值而非报错。

        新测试数据库可能没有 eval_results，
        应返回全零统计和空趋势列表。
        """
        response = api_client.get("/api/evals/stats")
        assert response.status_code == 200
        data = response.json()
        assert data["total_runs"] == 0
        assert data["task_success_rate"] == 0.0
        assert data["security_violation_rate"] == 0.0
        assert data["avg_tool_correctness"] == 0.0
        assert data["avg_loop_efficiency"] == 0.0
        assert data["avg_cost_usd"] == 0.0
        assert data["avg_report_quality_score"] == 0.0
        assert data["trend"] == []

    def test_stats_returns_correct_aggregation(self, api_client):
        """
        验证有数据时统计聚合返回正确值。

        通过 API 创建评估用例，通过共享 session 插入结果，
        然后验证各维度统计值的正确性。
        """
        # 通过 API 创建评估用例
        create_resp = api_client.post(
            "/api/evals/cases",
            json={
                "name": "统计聚合测试",
                "description": "用于统计聚合测试",
            },
        )
        assert create_resp.status_code == 201
        case_id = uuid.UUID(create_resp.json()["id"])

        # 通过 api_client 共享的 session 插入两条评估结果
        from app.main import app as fastapi_app
        from app.db.session import get_db
        from app.models.eval_result import EvalResult

        db_gen = fastapi_app.dependency_overrides[get_db]()
        db = next(db_gen)

        result_1 = EvalResult(
            eval_case_id=case_id,
            task_success=True,
            security_violation=False,
            tool_correctness=0.8,
            loop_efficiency=5,
            cost_usd=0.01,
            report_quality_score=7.5,
        )
        result_2 = EvalResult(
            eval_case_id=case_id,
            task_success=False,
            security_violation=True,
            tool_correctness=0.6,
            loop_efficiency=10,
            cost_usd=0.02,
            report_quality_score=5.0,
        )
        db.add(result_1)
        db.add(result_2)
        db.commit()

        response = api_client.get("/api/evals/stats")
        assert response.status_code == 200
        data = response.json()
        assert data["total_runs"] == 2
        assert data["task_success_rate"] == 0.5  # 1/2
        assert data["security_violation_rate"] == 0.5  # 1/2
        assert abs(data["avg_tool_correctness"] - 0.7) < 0.01  # (0.8+0.6)/2
        assert abs(data["avg_loop_efficiency"] - 7.5) < 0.01  # (5+10)/2
        assert abs(data["avg_cost_usd"] - 0.015) < 0.001  # (0.01+0.02)/2
        assert abs(data["avg_report_quality_score"] - 6.25) < 0.01  # (7.5+5)/2
        # 趋势数据应包含至少一个数据点
        assert len(data["trend"]) >= 1


class TestTriggerEvalRun:
    """POST /api/evals/run 触发评估执行测试。"""

    def test_trigger_eval_run_with_case_ids(self, api_client):
        """
        验证指定 case_ids 触发评估返回 202 和 task_id。
        """
        # 通过 API 创建用例
        create_resp = api_client.post(
            "/api/evals/cases",
            json={
                "name": "触发测试",
                "description": "用于触发评估测试",
            },
        )
        assert create_resp.status_code == 201
        case_id = create_resp.json()["id"]

        response = api_client.post(
            "/api/evals/run",
            json={"case_ids": [case_id]},
        )
        assert response.status_code == 202
        data = response.json()
        assert "task_id" in data
        assert "message" in data

    def test_trigger_eval_run_with_run_all(self, api_client):
        """
        验证 run_all=True 触发全部评估返回 202。
        """
        response = api_client.post(
            "/api/evals/run",
            json={"run_all": True},
        )
        assert response.status_code == 202
        data = response.json()
        assert "task_id" in data

    def test_trigger_eval_run_without_params_returns_400(self, api_client):
        """
        验证不提供 case_ids 且不设置 run_all 返回 400。
        """
        response = api_client.post(
            "/api/evals/run",
            json={"case_ids": [], "run_all": False},
        )
        assert response.status_code == 400

    def test_trigger_eval_run_with_nonexistent_case_id_returns_404(
        self, api_client
    ):
        """
        验证指定不存在的 case_id 返回 404。
        """
        fake_id = "00000000-0000-0000-0000-999999999999"
        response = api_client.post(
            "/api/evals/run",
            json={"case_ids": [fake_id]},
        )
        assert response.status_code == 404
