"""
Agent 定义与配置测试。

验证 AGENT_REGISTRY 包含 6 个 Agent 角色，
TaskPlan/TaskItem 模型解析正确，
AgentConfig 与 ToolRegistry ACL 一致。
"""

import pytest

from app.agents.definitions import (
    AGENT_REGISTRY,
    AgentConfig,
    TaskItem,
    TaskPlan,
    get_default_task_plan,
)


class TestAgentRegistry:
    """AGENT_REGISTRY 注册完整性测试。"""

    def test_registry_has_6_agents(self):
        """
        验证注册表包含 6 个 Agent 角色。

        6 个角色为：supervisor、research、planner、builder、reviewer、memory。
        """
        expected = {"supervisor", "research", "planner", "builder", "reviewer", "memory"}
        assert set(AGENT_REGISTRY.keys()) == expected

    def test_each_agent_has_name_and_system_prompt(self):
        """
        验证每个 Agent 配置都有 name 和非空的 system_prompt。
        """
        for name, config in AGENT_REGISTRY.items():
            assert config.name == name
            assert isinstance(config.system_prompt, str)
            assert len(config.system_prompt) > 0

    def test_each_agent_has_description(self):
        """
        验证每个 Agent 配置都有非空的 description。
        """
        for config in AGENT_REGISTRY.values():
            assert isinstance(config.description, str)
            assert len(config.description) > 0

    def test_supervisor_has_no_tools(self):
        """
        Supervisor 不直接调用工具，allowed_tools 应为空。
        """
        assert AGENT_REGISTRY["supervisor"].allowed_tools == set()

    def test_research_tools(self):
        """
        Research Agent 应有 docs.read 和 memory.search_stub 工具权限。
        """
        assert AGENT_REGISTRY["research"].allowed_tools == {
            "docs.read",
            "memory.search_stub",
        }

    def test_planner_tools(self):
        """
        Planner Agent 应有 docs.read 工具权限。
        """
        assert AGENT_REGISTRY["planner"].allowed_tools == {"docs.read"}

    def test_builder_tools(self):
        """
        Builder Agent 应有全部 4 个 sandbox 工具权限。
        """
        assert AGENT_REGISTRY["builder"].allowed_tools == {
            "sandbox.write_file",
            "sandbox.execute_command",
            "sandbox.read_file",
            "sandbox.list_files",
        }

    def test_reviewer_tools(self):
        """
        Reviewer Agent 应有 docs.read + sandbox 只读工具权限。
        """
        assert AGENT_REGISTRY["reviewer"].allowed_tools == {
            "docs.read",
            "sandbox.read_file",
            "sandbox.list_files",
        }

    def test_reviewer_cannot_write_or_execute(self):
        """
        Reviewer Agent 不能写文件或执行命令。
        """
        tools = AGENT_REGISTRY["reviewer"].allowed_tools
        assert "sandbox.write_file" not in tools
        assert "sandbox.execute_command" not in tools

    def test_memory_tools(self):
        """
        Memory Agent 应有 memory.search_stub 权限（P4 stub）。
        """
        assert AGENT_REGISTRY["memory"].allowed_tools == {"memory.search_stub"}


class TestTaskPlan:
    """TaskPlan 和 TaskItem 模型解析测试。"""

    def test_parse_task_plan_from_dict(self):
        """
        TaskPlan 能从字典列表解析为 TaskItem 列表。
        """
        data = {
            "tasks": [
                {
                    "agent_name": "research",
                    "description": "调研二分查找",
                    "order_index": 1,
                },
                {
                    "agent_name": "builder",
                    "description": "构建代码",
                    "order_index": 2,
                },
            ]
        }
        plan = TaskPlan.model_validate(data)
        assert len(plan.tasks) == 2
        assert plan.tasks[0].agent_name == "research"
        assert plan.tasks[1].order_index == 2

    def test_task_item_requires_fields(self):
        """
        TaskItem 缺少必要字段时应抛出验证错误。
        """
        with pytest.raises(Exception):
            TaskItem(agent_name="research", description="test")

    def test_empty_task_plan(self):
        """
        TaskPlan 允许空的 tasks 列表（fallback 处理场景）。
        """
        plan = TaskPlan(tasks=[])
        assert len(plan.tasks) == 0


class TestDefaultTaskPlan:
    """get_default_task_plan fallback 测试。"""

    def test_default_plan_has_4_tasks(self):
        """
        默认 fallback 计划应包含 4 个子任务。
        """
        plan = get_default_task_plan("实现二分查找")
        assert len(plan.tasks) == 4

    def test_default_plan_order(self):
        """
        默认计划应按 research → planner → builder → reviewer 顺序排列。
        """
        plan = get_default_task_plan("测试目标")
        names = [t.agent_name for t in plan.tasks]
        assert names == ["research", "planner", "builder", "reviewer"]

    def test_default_plan_order_index(self):
        """
        默认计划的 order_index 应从 1 开始递增。
        """
        plan = get_default_task_plan("测试目标")
        indices = [t.order_index for t in plan.tasks]
        assert indices == [1, 2, 3, 4]

    def test_default_plan_contains_goal(self):
        """
        每个子任务的描述应包含用户原始目标。
        """
        goal = "写一个排序算法"
        plan = get_default_task_plan(goal)
        for task in plan.tasks:
            assert goal in task.description
