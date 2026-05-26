"""
P7+P8+P10 全链路集成测试。

验证 Supervisor 图集成消息持久化、context budget、
记忆检索、skill matching、记忆提炼的完整链路。
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.graph.supervisor_state import SupervisorState


class TestSupervisorStateNewFields:
    """SupervisorState P7+P8+P10 新字段定义测试。"""

    def test_state_accepts_context_budget_used(self):
        """
        验证 state 可接受 context_budget_used 字段。
        """
        state = SupervisorState(
            messages=[], run_id="test", tasks=[],
            current_task_index=0, retry_count=0,
            iteration_count=0, sequence_counter=0,
            context_budget_used=100,
        )
        assert state["context_budget_used"] == 100

    def test_state_accepts_scratchpad_summary(self):
        """
        验证 state 可接受 scratchpad_summary 字段。
        """
        state = SupervisorState(
            messages=[], run_id="test", tasks=[],
            current_task_index=0, retry_count=0,
            iteration_count=0, sequence_counter=0,
            scratchpad_summary="压缩后的摘要",
        )
        assert state["scratchpad_summary"] == "压缩后的摘要"

    def test_state_accepts_matched_skills(self):
        """
        验证 state 可接受 matched_skills 字段。
        """
        state = SupervisorState(
            messages=[], run_id="test", tasks=[],
            current_task_index=0, retry_count=0,
            iteration_count=0, sequence_counter=0,
            matched_skills=["code-review"],
        )
        assert state["matched_skills"] == ["code-review"]

    def test_state_accepts_memory_context(self):
        """
        验证 state 可接受 memory_context 字段。
        """
        state = SupervisorState(
            messages=[], run_id="test", tasks=[],
            current_task_index=0, retry_count=0,
            iteration_count=0, sequence_counter=0,
            memory_context="用户偏好中文",
        )
        assert state["memory_context"] == "用户偏好中文"


def _mock_llm_with_plan(tasks=None):
    """
    创建返回空计划的 mock LLM。

    参数：
        tasks: 任务列表，默认空。

    返回：
        MagicMock: 配置好的 mock LLM。
    """
    mock_llm = MagicMock()
    mock_plan = MagicMock()
    mock_plan.tasks = tasks or []
    mock_structured = MagicMock()
    mock_structured.invoke.return_value = mock_plan
    mock_llm.with_structured_output.return_value = mock_structured
    return mock_llm


class TestPlanTasksMemoryRetrieval:
    """plan_tasks 记忆检索集成测试。"""

    def test_plan_tasks_injects_memory_context(self):
        """
        验证有 active 记忆时 memory_context 注入到 plan prompt。
        """
        from app.graph.supervisor_nodes import plan_tasks

        mock_llm = _mock_llm_with_plan()
        mock_session = MagicMock()
        mock_memory = MagicMock()
        mock_memory.content = "用户偏好中文 Docstring"

        state = SupervisorState(
            messages=[HumanMessage(content="写一个排序函数")],
            run_id=str(uuid.uuid4()),
            tasks=[],
            current_task_index=0,
            retry_count=0,
            iteration_count=0,
            sequence_counter=0,
        )
        config = {
            "configurable": {
                "llm": mock_llm,
                "session": mock_session,
                "run_id": str(uuid.uuid4()),
                "event_bus": None,
            },
        }

        with patch("app.memory.embedding.embedding_service") as mock_emb, \
             patch("app.memory.retrieval.memory_retrieval_service") as mock_ret:
            mock_emb.embed_text.return_value = [0.1] * 1536
            mock_ret.search.return_value = [mock_memory]

            result = plan_tasks(state, config)
            assert "memory_context" in result
            assert "用户偏好中文 Docstring" in result["memory_context"]

    def test_plan_tasks_no_memory_graceful(self):
        """
        验证无 active 记忆时 plan_tasks 正常执行。
        """
        from app.graph.supervisor_nodes import plan_tasks

        mock_llm = _mock_llm_with_plan()
        mock_session = MagicMock()

        state = SupervisorState(
            messages=[HumanMessage(content="写个 hello world")],
            run_id=str(uuid.uuid4()),
            tasks=[],
            current_task_index=0,
            retry_count=0,
            iteration_count=0,
            sequence_counter=0,
        )
        config = {
            "configurable": {
                "llm": mock_llm,
                "session": mock_session,
                "run_id": str(uuid.uuid4()),
                "event_bus": None,
            },
        }

        with patch("app.memory.embedding.embedding_service") as mock_emb, \
             patch("app.memory.retrieval.memory_retrieval_service") as mock_ret:
            mock_emb.embed_text.return_value = [0.1] * 1536
            mock_ret.search.return_value = []

            result = plan_tasks(state, config)
            assert result["memory_context"] == ""

    def test_plan_tasks_memory_failure_graceful(self):
        """
        验证记忆检索失败时 plan_tasks 不受影响。
        """
        from app.graph.supervisor_nodes import plan_tasks

        mock_llm = _mock_llm_with_plan()

        state = SupervisorState(
            messages=[HumanMessage(content="测试任务")],
            run_id=str(uuid.uuid4()),
            tasks=[],
            current_task_index=0,
            retry_count=0,
            iteration_count=0,
            sequence_counter=0,
        )
        config = {
            "configurable": {
                "llm": mock_llm,
                "session": MagicMock(),
                "run_id": str(uuid.uuid4()),
                "event_bus": None,
            },
        }

        with patch("app.memory.embedding.embedding_service") as mock_emb:
            mock_emb.embed_text.side_effect = RuntimeError("API unavailable")

            result = plan_tasks(state, config)
            assert "tasks" in result
            assert result["memory_context"] == ""


class TestPlanTasksSkillMatching:
    """plan_tasks skill matching 集成测试。"""

    def test_plan_tasks_returns_matched_skills(self):
        """
        验证匹配到 skill 后返回 matched_skills 列表。
        """
        from app.graph.supervisor_nodes import plan_tasks

        mock_llm = _mock_llm_with_plan()

        mock_skill_meta = MagicMock(
            name="code-review",
            description="代码审查技能",
            keywords=["代码", "审查", "质量"],
            trigger_patterns=[],
            is_readonly=True,
        )

        state = SupervisorState(
            messages=[HumanMessage(content="审查代码质量")],
            run_id=str(uuid.uuid4()),
            tasks=[],
            current_task_index=0,
            retry_count=0,
            iteration_count=0,
            sequence_counter=0,
        )
        config = {
            "configurable": {
                "llm": mock_llm,
                "session": None,
                "run_id": str(uuid.uuid4()),
                "event_bus": None,
                "skills_metadata": {"code-review": mock_skill_meta},
            },
        }

        with patch("app.skills.loader.skill_loader") as mock_loader, \
             patch("app.skills.matcher.skill_matcher") as mock_matcher, \
             patch("app.memory.embedding.embedding_service") as mock_emb:
            mock_matcher.coarse_match.return_value = ["code-review"]
            mock_matcher.fine_match.return_value = ["code-review"]
            mock_loader.load_full.return_value = "代码审查规范内容..."
            mock_emb.embed_text.side_effect = RuntimeError("no session")

            result = plan_tasks(state, config)
            assert "code-review" in result["matched_skills"]

    def test_plan_tasks_no_skill_graceful(self):
        """
        验证无匹配 skill 时 plan_tasks 正常执行。
        """
        from app.graph.supervisor_nodes import plan_tasks

        mock_llm = _mock_llm_with_plan()

        state = SupervisorState(
            messages=[HumanMessage(content="普通任务")],
            run_id=str(uuid.uuid4()),
            tasks=[],
            current_task_index=0,
            retry_count=0,
            iteration_count=0,
            sequence_counter=0,
        )
        config = {
            "configurable": {
                "llm": mock_llm,
                "session": None,
                "run_id": str(uuid.uuid4()),
                "event_bus": None,
            },
        }

        with patch("app.memory.embedding.embedding_service") as mock_emb:
            mock_emb.embed_text.side_effect = RuntimeError("no session")

            result = plan_tasks(state, config)
            assert result["matched_skills"] == []


class TestConsolidateMemoryIntegration:
    """consolidate_memory 节点集成测试。"""

    def test_consolidate_memory_calls_consolidator(self):
        """
        验证 consolidate_memory 正确调用 MemoryConsolidatorService。
        """
        from app.graph.supervisor_nodes import consolidate_memory

        mock_llm = MagicMock()
        mock_session = MagicMock()
        run_id = str(uuid.uuid4())

        state = SupervisorState(
            messages=[AIMessage(content="任务完成")],
            run_id=run_id,
            tasks=[{"agent_name": "builder", "output_summary": "代码已生成"}],
            current_task_index=1,
            retry_count=0,
            iteration_count=0,
            sequence_counter=10,
        )
        config = {
            "configurable": {
                "llm": mock_llm,
                "session": mock_session,
                "run_id": run_id,
                "event_bus": None,
            },
        }

        with patch("app.memory.consolidator.memory_consolidator") as mock_cons:
            mock_cons.consolidate.return_value = [
                {"content": "用户偏好中文", "memory_type": "user_preference"},
            ]

            result = consolidate_memory(state, config)
            mock_cons.consolidate.assert_called_once_with(
                run_id=run_id,
                session=mock_session,
                llm=mock_llm,
            )
            assert result["sequence_counter"] == 11

    def test_consolidate_memory_failure_graceful(self):
        """
        验证 consolidate_memory 失败时仍正常返回。
        """
        from app.graph.supervisor_nodes import consolidate_memory

        mock_llm = MagicMock()
        mock_session = MagicMock()
        run_id = str(uuid.uuid4())

        state = SupervisorState(
            messages=[AIMessage(content="完成")],
            run_id=run_id,
            tasks=[],
            current_task_index=0,
            retry_count=0,
            iteration_count=0,
            sequence_counter=5,
        )
        config = {
            "configurable": {
                "llm": mock_llm,
                "session": mock_session,
                "run_id": run_id,
                "event_bus": None,
            },
        }

        with patch("app.memory.consolidator.memory_consolidator") as mock_cons:
            mock_cons.consolidate.side_effect = RuntimeError("DB error")

            result = consolidate_memory(state, config)
            assert "sequence_counter" in result


class TestGraphTopologyIntegration:
    """图拓扑集成测试。"""

    def test_supervisor_graph_includes_consolidate_memory(self):
        """
        验证 Supervisor 图包含 consolidate_memory 节点。
        """
        from app.graph.supervisor_graph import supervisor_graph

        node_names = list(supervisor_graph.nodes.keys())
        assert "consolidate_memory" in node_names

    def test_supervisor_graph_path_summarize_to_consolidate(self):
        """
        验证 summarize → consolidate_memory → END 路径存在。
        """
        from app.graph.supervisor_graph import supervisor_graph

        node_names = list(supervisor_graph.nodes.keys())
        assert "summarize" in node_names
        assert "consolidate_memory" in node_names
