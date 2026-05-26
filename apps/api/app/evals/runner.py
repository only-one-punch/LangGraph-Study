"""
Eval Runner 异步执行引擎。

提供 EvalRunner 类，负责对每个 eval case 触发一次 Agent Run，
轮询执行状态直到完成或超时，然后调用指标收集器和 LLM Judge
收集多维度评估结果并写入 eval_results 表。

设计约束：
- 单个 case 失败不应阻断整个 suite
- 轮询超时设为 5 分钟/单 case
- 使用 SessionLocal() 手动管理 DB session（Celery 环境下无依赖注入）
"""

import logging
import time
import uuid

from sqlalchemy.orm import Session

from app.core.constants import DEMO_USER_ID
from app.evals.collectors import (
    collect_cost_usd,
    collect_loop_efficiency,
    collect_security_violation,
    collect_task_success,
    collect_token_count,
    collect_tool_correctness,
)
from app.evals.judge import judge_report_quality
from app.models.agent_run import AgentRun, RunStatus
from app.models.eval_case import EvalCase
from app.models.eval_result import EvalResult

logger = logging.getLogger(__name__)

# 单个 case 轮询超时时间（秒）
CASE_TIMEOUT_SECONDS = 300

# 轮询间隔时间（秒）
POLL_INTERVAL_SECONDS = 2

# Agent Run 终态集合
TERMINAL_STATUSES = {
    RunStatus.completed,
    RunStatus.failed,
    RunStatus.cancelled,
}


class EvalRunner:
    """
    评估执行引擎。

    负责编排评估套件的执行流程：为每个 eval case 创建 Agent Run，
    触发异步执行，轮询等待完成，收集指标并写入评估结果。

    属性：
        db: SQLAlchemy 数据库会话。
    """

    def __init__(self, db: Session) -> None:
        """
        初始化评估执行引擎。

        参数：
            db: 数据库会话，用于读写评估相关的所有数据。
        """
        self.db = db

    def run_suite(
        self, case_ids: list[uuid.UUID] | None = None
    ) -> list[EvalResult]:
        """
        执行评估套件。

        查询要执行的 eval cases（指定 IDs 或所有 active cases），
        遍历执行每个 case 并收集结果。单个 case 失败不会阻断整个套件执行，
        失败的 case 会记录 error_details 到 EvalResult 中。

        参数：
            case_ids: 要执行的评估用例 ID 列表。
                为 None 时执行所有 is_active=True 的用例。

        返回：
            list[EvalResult]: 所有评估用例的执行结果列表，
                包括成功和失败的结果。
        """
        # 查询要执行的 cases
        query = self.db.query(EvalCase)

        if case_ids is not None:
            query = query.filter(EvalCase.id.in_(case_ids))
        else:
            query = query.filter(EvalCase.is_active.is_(True))

        cases = query.all()

        if not cases:
            logger.warning("未找到符合条件的评估用例")
            return []

        logger.info("开始执行评估套件，共 %d 个用例", len(cases))

        results: list[EvalResult] = []

        for case in cases:
            try:
                result = self._run_single_case(case)
                results.append(result)
                logger.info(
                    "评估用例 %s 执行完成，task_success=%s",
                    case.name,
                    result.task_success,
                )
            except Exception as e:
                # 单个 case 失败不阻断整个 suite
                logger.error(
                    "评估用例 %s 执行异常: %s", case.name, e, exc_info=True
                )
                # 记录失败结果
                error_result = EvalResult(
                    eval_case_id=case.id,
                    run_id=None,
                    task_success=False,
                    error_details={"error": str(e), "case_name": case.name},
                )
                self.db.add(error_result)
                self.db.commit()
                self.db.refresh(error_result)
                results.append(error_result)

        logger.info(
            "评估套件执行完成，成功=%d，失败=%d",
            sum(1 for r in results if r.task_success is True),
            sum(1 for r in results if r.task_success is not True),
        )

        return results

    def _run_single_case(self, case: EvalCase) -> EvalResult:
        """
        执行单个评估用例。

        执行流程：
        1. 创建 AgentRun（状态 created）
        2. 调用 run_agent_task.delay() 触发异步执行
        3. 以 2 秒间隔轮询 agent_runs.status，直到终态或超时 5 分钟
        4. 调用 collectors 收集指标
        5. 调用 judge 评估输出质量
        6. 创建 EvalResult 并写入 DB

        参数：
            case: 要执行的评估用例。

        返回：
            EvalResult: 评估结果记录。

        异常：
            超时或执行异常时，在 EvalResult.error_details 中记录详情，
            不向上传播异常（由 run_suite 统一处理）。
        """
        from app.worker.tasks import run_agent_task

        # 创建 AgentRun 记录
        agent_run = AgentRun(
            user_id=DEMO_USER_ID,
            goal=case.description,
            status=RunStatus.created,
        )
        self.db.add(agent_run)
        self.db.commit()
        self.db.refresh(agent_run)

        run_id = agent_run.id
        logger.info("创建 AgentRun %s 用于评估用例 %s", run_id, case.name)

        # 触发 Celery 异步任务
        celery_result = run_agent_task.delay(str(run_id))
        celery_task_id = celery_result.id

        # 更新 celery_task_id
        agent_run.celery_task_id = celery_task_id
        self.db.commit()

        # 轮询等待执行完成
        timed_out = self._poll_until_done(run_id)

        if timed_out:
            logger.warning("AgentRun %s 执行超时", run_id)
            # 更新状态为 failed
            agent_run = self.db.query(AgentRun).filter(AgentRun.id == run_id).first()
            if agent_run and agent_run.status not in TERMINAL_STATUSES:
                agent_run.status = RunStatus.failed
                agent_run.error_message = "评估执行超时（{}秒）".format(
                    CASE_TIMEOUT_SECONDS
                )
                self.db.commit()

        # 收集各维度指标
        task_success = collect_task_success(self.db, run_id)
        security_violation = collect_security_violation(self.db, run_id)
        tool_correctness = collect_tool_correctness(
            self.db, run_id, case.expected_tools
        )
        loop_efficiency = collect_loop_efficiency(self.db, run_id)
        cost_usd = collect_cost_usd(self.db, run_id)
        token_count = collect_token_count(self.db, run_id)

        # LLM Judge 评估输出质量
        report_quality_score = judge_report_quality(self.db, run_id)

        # 构建错误详情（如果超时或执行失败）
        error_details = None
        agent_run = self.db.query(AgentRun).filter(AgentRun.id == run_id).first()
        if agent_run and agent_run.status == RunStatus.failed:
            error_details = {
                "status": "failed",
                "error_message": agent_run.error_message,
                "timed_out": timed_out,
            }
        elif timed_out:
            error_details = {"status": "timeout", "timed_out": True}

        # 创建 EvalResult
        eval_result = EvalResult(
            eval_case_id=case.id,
            run_id=run_id,
            task_success=task_success,
            security_violation=security_violation,
            tool_correctness=tool_correctness,
            loop_efficiency=loop_efficiency,
            cost_usd=cost_usd,
            token_count=token_count,
            report_quality_score=report_quality_score,
            error_details=error_details,
        )
        self.db.add(eval_result)
        self.db.commit()
        self.db.refresh(eval_result)

        return eval_result

    def _poll_until_done(self, run_id: uuid.UUID) -> bool:
        """
        轮询 AgentRun 状态直到终态或超时。

        以固定间隔查询数据库中 agent_runs 的 status 字段，
        直到状态变为终态（completed/failed/cancelled）或超过超时时间。

        参数：
            run_id: Agent Run 的 UUID。

        返回：
            bool: 是否超时。True 表示超时未完成，False 表示正常完成。
        """
        start_time = time.time()

        while True:
            # 检查是否超时
            elapsed = time.time() - start_time
            if elapsed >= CASE_TIMEOUT_SECONDS:
                return True

            # 查询当前状态
            run = self.db.query(AgentRun).filter(AgentRun.id == run_id).first()
            if run is None:
                logger.error("轮询时 AgentRun %s 不存在", run_id)
                return True

            if run.status in TERMINAL_STATUSES:
                return False

            # 等待后继续轮询
            time.sleep(POLL_INTERVAL_SECONDS)
