"""
评估模型的集成测试。

验证 eval_cases 和 eval_results 表的 JSONB 字段存储
和外键关联。
"""

from sqlalchemy import select

from app.models.eval_case import EvalCase
from app.models.eval_result import EvalResult


class TestEvalCaseModel:
    """评估用例模型测试。"""

    def test_create_eval_case_with_jsonb(self, db_session):
        """
        验证 EvalCase 写入 expected_tools JSONB，查询返回正确结构。
        """
        eval_case = EvalCase(
            name="基础代码生成",
            description="验证 Agent 能生成简单 Python 函数",
            difficulty="easy",
            expected_tools=["sandbox.execute_command", "file.write"],
            assertions={
                "must_contain": ["def ", "return"],
                "must_not_contain": ["exec(", "eval("],
            },
        )
        db_session.add(eval_case)
        db_session.flush()

        result = db_session.execute(
            select(EvalCase).where(EvalCase.name == "基础代码生成")
        ).scalar_one()
        assert result.expected_tools[0] == "sandbox.execute_command"
        assert result.assertions["must_contain"] == ["def ", "return"]
        assert result.is_active is True


class TestEvalResultModel:
    """评估结果模型测试。"""

    def test_create_eval_result(self, db_session):
        """
        验证 EvalResult 多维度评估结果正确存储。
        """
        eval_case = EvalCase(
            name="结果测试用例",
            description="测试评估结果存储",
        )
        db_session.add(eval_case)
        db_session.flush()

        result = EvalResult(
            eval_case_id=eval_case.id,
            task_success=True,
            security_violation=False,
            tool_correctness=0.95,
            loop_efficiency=5,
            cost_usd=0.023,
            token_count=1500,
            report_quality_score=8.5,
        )
        db_session.add(result)
        db_session.flush()

        db_result = db_session.execute(
            select(EvalResult).where(EvalResult.eval_case_id == eval_case.id)
        ).scalar_one()
        assert db_result.task_success is True
        assert db_result.tool_correctness == 0.95
        assert db_result.cost_usd == 0.023
        assert db_result.report_quality_score == 8.5
