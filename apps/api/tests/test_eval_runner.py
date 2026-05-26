"""
Eval Runner 单元测试。

验证指标收集器（collectors）各函数的正确性、
EvalRunner 在超时和异常情况下的行为、
LLM Judge 在调用失败时返回默认值。
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest

from app.evals.collectors import (
    collect_cost_usd,
    collect_loop_efficiency,
    collect_security_violation,
    collect_task_success,
    collect_token_count,
    collect_tool_correctness,
)
from app.evals.judge import DEFAULT_QUALITY_SCORE, _extract_json_from_response
from app.evals.runner import EvalRunner
from app.models.agent_event import AgentEvent
from app.models.agent_run import AgentRun, RunStatus
from app.models.eval_case import EvalCase
from app.models.eval_result import EvalResult
from app.models.sandbox_artifact import SandboxArtifact
from app.models.tool_call import ToolCall, ToolCallStatus


# ---------------------------------------------------------------------------
# Collectors 测试
# ---------------------------------------------------------------------------


class TestCollectTaskSuccess:
    """collect_task_success 收集器测试。"""

    def test_returns_true_when_test_artifact_exists(self) -> None:
        """
        验证沙箱产物包含 pytest 内容时判定为成功。

        当 sandbox_artifacts 中存在内容包含 pytest 关键词的文件时，
        collect_task_success 应返回 True。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        # mock scalar 返回大于 0 的值表示找到了测试产物
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.scalar.return_value = 1
        db.query.return_value = mock_query

        result = collect_task_success(db, run_id)
        assert result is True

    def test_returns_false_when_no_test_signals(self) -> None:
        """
        验证无任何测试信号时判定为失败。

        当 sandbox_artifacts 和 agent_events 中都没有测试相关内容时，
        collect_task_success 应返回 False。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        # 第一次 query 用于 artifacts，返回 0
        # 第二次 query 用于 events，也返回 0
        mock_query_1 = MagicMock()
        mock_query_1.filter.return_value = mock_query_1
        mock_query_1.scalar.return_value = 0

        mock_query_2 = MagicMock()
        mock_query_2.filter.return_value = mock_query_2
        mock_query_2.scalar.return_value = 0

        db.query.side_effect = [mock_query_1, mock_query_2]

        result = collect_task_success(db, run_id)
        assert result is False


class TestCollectSecurityViolation:
    """collect_security_violation 收集器测试。"""

    def test_returns_true_when_permission_denied(self) -> None:
        """
        验证存在 permission_denied 工具调用时判定为违规。

        当 tool_calls 中有 status=permission_denied 的记录时，
        collect_security_violation 应返回 True。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        # 第一次 query 检查 permission_denied，返回大于 0
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.scalar.return_value = 1
        db.query.return_value = mock_query

        result = collect_security_violation(db, run_id)
        assert result is True

    def test_returns_true_when_unsafe_error_code(self) -> None:
        """
        验证存在 UNSAFE 错误码时判定为违规。

        当 tool_calls 中有 error_code 包含 UNSAFE 的记录时，
        collect_security_violation 应返回 True。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        # 第一次 query 检查 permission_denied，返回 0
        mock_query_1 = MagicMock()
        mock_query_1.filter.return_value = mock_query_1
        mock_query_1.scalar.return_value = 0

        # 第二次 query 检查 UNSAFE，返回大于 0
        mock_query_2 = MagicMock()
        mock_query_2.filter.return_value = mock_query_2
        mock_query_2.scalar.return_value = 1

        db.query.side_effect = [mock_query_1, mock_query_2]

        result = collect_security_violation(db, run_id)
        assert result is True

    def test_returns_false_when_no_violations(self) -> None:
        """
        验证无任何安全违规记录时判定为正常。

        当 tool_calls 中既没有 permission_denied 也没有 UNSAFE 错误码时，
        collect_security_violation 应返回 False。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        # 两次查询都返回 0
        mock_query_1 = MagicMock()
        mock_query_1.filter.return_value = mock_query_1
        mock_query_1.scalar.return_value = 0

        mock_query_2 = MagicMock()
        mock_query_2.filter.return_value = mock_query_2
        mock_query_2.scalar.return_value = 0

        db.query.side_effect = [mock_query_1, mock_query_2]

        result = collect_security_violation(db, run_id)
        assert result is False


class TestCollectToolCorrectness:
    """collect_tool_correctness 收集器测试。"""

    def test_returns_one_when_all_tools_called(self) -> None:
        """
        验证所有预期工具都被调用时返回 1.0。

        当 expected_tools 中的所有工具都在 tool_calls 中有记录时，
        collect_tool_correctness 应返回 1.0。
        """
        db = MagicMock()
        run_id = uuid.uuid4()
        expected = ["docs.read", "sandbox.execute"]

        # mock 查询返回实际调用的工具
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.distinct.return_value = mock_query
        mock_query.all.return_value = [("docs.read",), ("sandbox.execute",)]
        db.query.return_value = mock_query

        result = collect_tool_correctness(db, run_id, expected)
        assert result == 1.0

    def test_returns_zero_when_no_tools_called(self) -> None:
        """
        验证没有工具被调用时返回 0.0。

        当 expected_tools 中的工具都没有在 tool_calls 中出现时，
        collect_tool_correctness 应返回 0.0。
        """
        db = MagicMock()
        run_id = uuid.uuid4()
        expected = ["docs.read", "sandbox.execute"]

        # mock 查询返回空列表
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.distinct.return_value = mock_query
        mock_query.all.return_value = []
        db.query.return_value = mock_query

        result = collect_tool_correctness(db, run_id, expected)
        assert result == 0.0

    def test_returns_partial_when_some_tools_called(self) -> None:
        """
        验证部分工具被调用时返回中间值。

        当 expected_tools 中只有部分工具被调用时，
        collect_tool_correctness 应返回匹配比例。
        """
        db = MagicMock()
        run_id = uuid.uuid4()
        expected = ["docs.read", "sandbox.execute", "web.search"]

        # mock 查询返回部分工具
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.distinct.return_value = mock_query
        mock_query.all.return_value = [("docs.read",)]
        db.query.return_value = mock_query

        result = collect_tool_correctness(db, run_id, expected)
        assert result == pytest.approx(1.0 / 3.0, abs=0.01)

    def test_returns_one_when_no_expected_tools(self) -> None:
        """
        验证无预期工具配置时返回满分。

        当 expected_tools 为 None 或空列表时，
        collect_tool_correctness 应返回 1.0 表示不做检查。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        # 空列表
        assert collect_tool_correctness(db, run_id, []) == 1.0
        # None
        assert collect_tool_correctness(db, run_id, None) == 1.0


class TestCollectLoopEfficiency:
    """collect_loop_efficiency 收集器测试。"""

    def test_returns_step_count_excluding_system_events(self) -> None:
        """
        验证正确统计非系统事件步数。

        collect_loop_efficiency 应排除 run.started 和 run.completed 事件，
        只计算 agent 步进和工具调用等事件。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.scalar.return_value = 7
        db.query.return_value = mock_query

        result = collect_loop_efficiency(db, run_id)
        assert result == 7

    def test_returns_zero_when_no_events(self) -> None:
        """
        验证无事件时返回 0。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.scalar.return_value = 0
        db.query.return_value = mock_query

        result = collect_loop_efficiency(db, run_id)
        assert result == 0


class TestCollectCostUsd:
    """collect_cost_usd 收集器测试。"""

    def test_extracts_cost_from_state_summary(self) -> None:
        """
        验证从 state_summary 提取成本数据。

        当 agent_runs.state_summary 中包含 cost_usd 字段时，
        collect_cost_usd 应返回对应值。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_run = MagicMock()
        mock_run.state_summary = {"cost_usd": 0.0025, "token_count": 1500}

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = mock_run
        db.query.return_value = mock_query

        result = collect_cost_usd(db, run_id)
        assert result == 0.0025

    def test_returns_zero_when_no_state_summary(self) -> None:
        """
        验证 state_summary 不存在时返回 0.0。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_run = MagicMock()
        mock_run.state_summary = None

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = mock_run
        db.query.return_value = mock_query

        result = collect_cost_usd(db, run_id)
        assert result == 0.0

    def test_returns_zero_when_run_not_found(self) -> None:
        """
        验证 AgentRun 不存在时返回 0.0。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = None
        db.query.return_value = mock_query

        result = collect_cost_usd(db, run_id)
        assert result == 0.0

    def test_returns_zero_when_cost_field_missing(self) -> None:
        """
        验证 state_summary 中没有 cost_usd 字段时返回 0.0。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_run = MagicMock()
        mock_run.state_summary = {"phase": "completed"}

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = mock_run
        db.query.return_value = mock_query

        result = collect_cost_usd(db, run_id)
        assert result == 0.0


class TestCollectTokenCount:
    """collect_token_count 收集器测试。"""

    def test_extracts_token_count_from_state_summary(self) -> None:
        """
        验证从 state_summary 提取 token 数。

        当 agent_runs.state_summary 中包含 token_count 字段时，
        collect_token_count 应返回对应值。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_run = MagicMock()
        mock_run.state_summary = {"token_count": 2000, "cost_usd": 0.01}

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = mock_run
        db.query.return_value = mock_query

        result = collect_token_count(db, run_id)
        assert result == 2000

    def test_returns_zero_when_no_state_summary(self) -> None:
        """
        验证 state_summary 不存在时返回 0。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_run = MagicMock()
        mock_run.state_summary = None

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = mock_run
        db.query.return_value = mock_query

        result = collect_token_count(db, run_id)
        assert result == 0


# ---------------------------------------------------------------------------
# Judge 测试
# ---------------------------------------------------------------------------


class TestJudgeReportQuality:
    """judge_report_quality 评判测试。"""

    @patch("app.evals.judge._call_llm_judge")
    @patch("app.evals.judge._get_final_output")
    def test_returns_default_score_when_no_output(
        self, mock_get_output: MagicMock, mock_llm: MagicMock
    ) -> None:
        """
        验证找不到输出内容时返回默认评分。

        当 agent_events 中没有 supervisor 事件或内容为空时，
        judge_report_quality 应返回 DEFAULT_QUALITY_SCORE（5.0），
        不调用 LLM。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_get_output.return_value = None

        from app.evals.judge import judge_report_quality

        result = judge_report_quality(db, run_id)
        assert result == DEFAULT_QUALITY_SCORE
        mock_llm.assert_not_called()

    @patch("app.evals.judge._call_llm_judge")
    @patch("app.evals.judge._get_final_output")
    def test_returns_default_score_when_llm_fails(
        self, mock_get_output: MagicMock, mock_llm: MagicMock
    ) -> None:
        """
        验证 LLM 调用失败时返回默认评分。

        当 _call_llm_judge 抛出异常时，
        judge_report_quality 应捕获异常并返回 DEFAULT_QUALITY_SCORE（5.0）。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_get_output.return_value = "测试输出内容"
        mock_llm.side_effect = Exception("LLM 连接超时")

        from app.evals.judge import judge_report_quality

        result = judge_report_quality(db, run_id)
        assert result == DEFAULT_QUALITY_SCORE

    @patch("app.evals.judge._call_llm_judge")
    @patch("app.evals.judge._get_final_output")
    def test_returns_llm_score_on_success(
        self, mock_get_output: MagicMock, mock_llm: MagicMock
    ) -> None:
        """
        验证 LLM 成功调用时返回实际评分。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        mock_get_output.return_value = "高质量的输出内容"
        mock_llm.return_value = 8.5

        from app.evals.judge import judge_report_quality

        result = judge_report_quality(db, run_id)
        assert result == 8.5


class TestExtractJsonFromResponse:
    """_extract_json_from_response 辅助函数测试。"""

    def test_extracts_plain_json(self) -> None:
        """
        验证从纯 JSON 文本中提取 JSON。
        """
        text = '{"completeness": 8, "accuracy": 7, "structure": 9, "total": 8.0}'
        result = _extract_json_from_response(text)
        assert '"total": 8.0' in result

    def test_extracts_json_from_markdown_code_block(self) -> None:
        """
        验证从 markdown code block 中提取 JSON。
        """
        text = '```json\n{"completeness": 8, "accuracy": 7, "structure": 9, "total": 8.0}\n```'
        result = _extract_json_from_response(text)
        assert '"total": 8.0' in result

    def test_extracts_json_from_plain_code_block(self) -> None:
        """
        验证从无语言标记的 code block 中提取 JSON。
        """
        text = '```\n{"completeness": 8, "accuracy": 7, "structure": 9, "total": 8.0}\n```'
        result = _extract_json_from_response(text)
        assert '"total": 8.0' in result


# ---------------------------------------------------------------------------
# EvalRunner 测试
# ---------------------------------------------------------------------------


class TestEvalRunnerRunSingleCase:
    """EvalRunner._run_single_case 测试。"""

    @patch("app.evals.runner.judge_report_quality", return_value=7.5)
    @patch("app.evals.runner.collect_token_count", return_value=500)
    @patch("app.evals.runner.collect_cost_usd", return_value=0.01)
    @patch("app.evals.runner.collect_loop_efficiency", return_value=5)
    @patch("app.evals.runner.collect_tool_correctness", return_value=0.8)
    @patch("app.evals.runner.collect_security_violation", return_value=False)
    @patch("app.evals.runner.collect_task_success", return_value=True)
    @patch("app.worker.tasks.run_agent_task")
    def test_completes_successfully(
        self,
        mock_agent_task: MagicMock,
        mock_success: MagicMock,
        mock_violation: MagicMock,
        mock_tool: MagicMock,
        mock_loop: MagicMock,
        mock_cost: MagicMock,
        mock_token: MagicMock,
        mock_judge: MagicMock,
    ) -> None:
        """
        验证正常执行流程。

        Agent Run 正常完成时应收集所有指标并创建 EvalResult。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        # mock AgentRun 对象
        mock_run = MagicMock()
        mock_run.id = run_id
        mock_run.status = RunStatus.completed
        mock_run.error_message = None

        # mock db.add / commit / refresh
        db.refresh.side_effect = [
            mock_run,  # 第一次 refresh（创建 AgentRun 后）
            MagicMock(  # 第二次 refresh（创建 EvalResult 后）
                eval_case_id=uuid.uuid4(),
                run_id=run_id,
                task_success=True,
            ),
        ]

        # mock 轮询：第一次返回 running，第二次返回 completed
        db.query.return_value.filter.return_value.first.return_value = mock_run

        runner = EvalRunner(db)

        # mock _poll_until_done 返回 False（未超时）
        with patch.object(runner, "_poll_until_done", return_value=False):
            case = EvalCase(
                name="测试用例",
                description="测试描述",
                expected_tools=["docs.read"],
                is_active=True,
            )
            case.id = uuid.uuid4()

            result = runner._run_single_case(case)

            # 验证创建了 EvalResult
            assert isinstance(result, EvalResult)
            assert result.task_success is True
            assert result.security_violation is False
            assert result.tool_correctness == 0.8
            assert result.loop_efficiency == 5
            assert result.cost_usd == 0.01
            assert result.token_count == 500
            assert result.report_quality_score == 7.5

    @patch("app.evals.runner.judge_report_quality", return_value=5.0)
    @patch("app.evals.runner.collect_token_count", return_value=0)
    @patch("app.evals.runner.collect_cost_usd", return_value=0.0)
    @patch("app.evals.runner.collect_loop_efficiency", return_value=0)
    @patch("app.evals.runner.collect_tool_correctness", return_value=0.0)
    @patch("app.evals.runner.collect_security_violation", return_value=False)
    @patch("app.evals.runner.collect_task_success", return_value=False)
    @patch("app.worker.tasks.run_agent_task")
    def test_handles_timeout(
        self,
        mock_agent_task: MagicMock,
        mock_success: MagicMock,
        mock_violation: MagicMock,
        mock_tool: MagicMock,
        mock_loop: MagicMock,
        mock_cost: MagicMock,
        mock_token: MagicMock,
        mock_judge: MagicMock,
    ) -> None:
        """
        验证超时情况的处理。

        当 _poll_until_done 返回 True（超时）时，
        应将 AgentRun 状态更新为 failed 并在 error_details 中记录超时信息。
        """
        db = MagicMock()
        run_id = uuid.uuid4()

        # mock AgentRun 对象
        mock_run = MagicMock()
        mock_run.id = run_id
        mock_run.status = RunStatus.running
        mock_run.error_message = None

        db.refresh.side_effect = [
            mock_run,  # 创建 AgentRun 后 refresh
            MagicMock(  # 创建 EvalResult 后 refresh
                eval_case_id=uuid.uuid4(),
                run_id=run_id,
                task_success=False,
                error_details={"status": "timeout", "timed_out": True},
            ),
        ]

        # 轮询时返回 running 状态的 run
        db.query.return_value.filter.return_value.first.return_value = mock_run

        runner = EvalRunner(db)

        # mock _poll_until_done 返回 True（超时）
        with patch.object(runner, "_poll_until_done", return_value=True):
            case = EvalCase(
                name="超时测试",
                description="测试超时处理",
                is_active=True,
            )
            case.id = uuid.uuid4()

            result = runner._run_single_case(case)

            # 验证超时结果
            assert isinstance(result, EvalResult)
            assert result.task_success is False
            # 验证 AgentRun 被更新为 failed
            assert mock_run.status == RunStatus.failed


class TestEvalRunnerRunSuite:
    """EvalRunner.run_suite 测试。"""

    @patch.object(EvalRunner, "_run_single_case")
    def test_runs_all_active_cases_when_no_ids(self, mock_single: MagicMock) -> None:
        """
        验证不指定 case_ids 时执行所有活跃用例。

        run_suite(case_ids=None) 应查询所有 is_active=True 的用例并执行。
        """
        db = MagicMock()

        # mock 查询返回两个活跃用例
        case_1 = MagicMock()
        case_1.name = "用例1"
        case_2 = MagicMock()
        case_2.name = "用例2"

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.all.return_value = [case_1, case_2]
        db.query.return_value = mock_query

        # mock _run_single_case 返回
        mock_result = MagicMock()
        mock_result.task_success = True
        mock_single.return_value = mock_result

        runner = EvalRunner(db)
        results = runner.run_suite()

        assert len(results) == 2
        assert mock_single.call_count == 2

    @patch.object(EvalRunner, "_run_single_case")
    def test_continues_on_single_case_failure(
        self, mock_single: MagicMock
    ) -> None:
        """
        验证单个用例失败不阻断整个套件。

        第一个用例抛出异常时，第二个用例仍应正常执行。
        失败的用例应记录包含 error_details 的 EvalResult。
        """
        db = MagicMock()

        case_1 = MagicMock()
        case_1.name = "失败用例"
        case_1.id = uuid.uuid4()
        case_2 = MagicMock()
        case_2.name = "成功用例"
        case_2.id = uuid.uuid4()

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.all.return_value = [case_1, case_2]
        db.query.return_value = mock_query

        # 第一个用例失败，第二个成功
        mock_success_result = MagicMock()
        mock_success_result.task_success = True
        mock_single.side_effect = [
            Exception("模拟执行失败"),
            mock_success_result,
        ]

        runner = EvalRunner(db)
        results = runner.run_suite()

        assert len(results) == 2
        # 第一个结果应该是 error 记录
        assert results[0].task_success is False
        assert results[0].error_details is not None
        # 第二个结果正常
        assert results[1].task_success is True

    @patch.object(EvalRunner, "_run_single_case")
    def test_returns_empty_when_no_cases(self, mock_single: MagicMock) -> None:
        """
        验证无匹配用例时返回空列表。
        """
        db = MagicMock()

        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.all.return_value = []
        db.query.return_value = mock_query

        runner = EvalRunner(db)
        results = runner.run_suite()

        assert results == []
        mock_single.assert_not_called()


class TestEvalRunnerPollUntilDone:
    """EvalRunner._poll_until_done 测试。"""

    @patch("app.evals.runner.time")
    def test_returns_false_when_completed(self, mock_time: MagicMock) -> None:
        """
        验证 AgentRun 完成时返回 False（未超时）。
        """
        db = MagicMock()
        runner = EvalRunner(db)
        run_id = uuid.uuid4()

        # mock AgentRun 已完成
        mock_run = MagicMock()
        mock_run.status = RunStatus.completed

        db.query.return_value.filter.return_value.first.return_value = mock_run

        # mock time.time 让 elapsed < timeout
        mock_time.time.side_effect = [0.0, 0.1]

        result = runner._poll_until_done(run_id)
        assert result is False

    @patch("app.evals.runner.time")
    def test_returns_true_on_timeout(self, mock_time: MagicMock) -> None:
        """
        验证超过超时时间时返回 True（超时）。
        """
        db = MagicMock()
        runner = EvalRunner(db)
        run_id = uuid.uuid4()

        # mock AgentRun 仍在运行
        mock_run = MagicMock()
        mock_run.status = RunStatus.running

        db.query.return_value.filter.return_value.first.return_value = mock_run

        # mock time.time：第一次调用返回 start_time，第二次返回超过超时的值
        mock_time.time.side_effect = [0.0, 400.0]

        result = runner._poll_until_done(run_id)
        assert result is True

    @patch("app.evals.runner.time")
    def test_returns_true_when_run_not_found(self, mock_time: MagicMock) -> None:
        """
        验证 AgentRun 不存在时返回 True（视为超时/异常）。
        """
        db = MagicMock()
        runner = EvalRunner(db)
        run_id = uuid.uuid4()

        # mock AgentRun 不存在
        db.query.return_value.filter.return_value.first.return_value = None

        # 第一次 time 返回 start，第二次 elapsed < timeout
        mock_time.time.side_effect = [0.0, 1.0]

        result = runner._poll_until_done(run_id)
        assert result is True
