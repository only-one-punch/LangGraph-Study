"""
Agent 角色定义与任务计划模型。

定义 P4 Supervisor + SubAgent 架构中的 6 个 Agent 角色配置，
以及 Supervisor 结构化输出使用的 TaskPlan/TaskItem Pydantic 模型。
每个 Agent 拥有独立的 system prompt、工具权限（ACL）和角色描述。
"""

from dataclasses import dataclass, field

from pydantic import BaseModel


@dataclass
class AgentConfig:
    """
    Agent 角色配置。

    封装单个 Agent 的名称、系统提示词、允许使用的工具列表和角色描述，
    用于 Supervisor 调度子 Agent 时注入差异化配置。

    属性：
        name: Agent 角色唯一标识，如 "supervisor"、"research"。
        system_prompt: Agent 的系统提示词，定义其行为和职责。
        allowed_tools: 该 Agent 有权限使用的工具名称集合。
        description: Agent 角色的简短描述，用于 TaskPlan 生成时指导 LLM。

    示例：
        >>> config = AgentConfig(
        ...     name="research",
        ...     system_prompt="你是一个调研 Agent...",
        ...     allowed_tools={"docs.read", "memory.search_stub"},
        ...     description="负责信息调研和资料收集",
        ... )
        >>> config.name
        'research'
    """

    name: str
    system_prompt: str
    allowed_tools: set[str] = field(default_factory=set)
    description: str = ""
    context_budget: int = 0  # 0 表示不限制，由 Settings 默认值控制


# Supervisor 角色：负责任务拆解和调度，不直接调用工具
SUPERVISOR_CONFIG = AgentConfig(
    name="supervisor",
    system_prompt=(
        "你是一个任务规划 Supervisor。接收用户目标后，将其拆解为结构化的子任务计划。"
        "每个子任务指定一个专业 Agent（research、planner、builder、reviewer）执行。"
        "按顺序安排：先调研（research），再规划（planner），再构建（builder），最后审查（reviewer）。"
        "只输出任务计划，不直接执行任何工具。"
    ),
    allowed_tools=set(),
    description="任务规划与调度，不直接调用工具",
)

# Research 角色：负责信息调研和资料收集
RESEARCH_CONFIG = AgentConfig(
    name="research",
    system_prompt=(
        "你是一个调研 Agent。根据任务描述，使用可用工具收集和整理相关信息。"
        "将调研结果整理成结构化的摘要，供后续规划 Agent 使用。"
    ),
    allowed_tools={"docs.read", "memory.search_stub"},
    description="负责信息调研和资料收集",
)

# Planner 角色：负责制定实施方案
PLANNER_CONFIG = AgentConfig(
    name="planner",
    system_prompt=(
        "你是一个规划 Agent。基于调研结果，制定详细的实施方案。"
        "方案应包含具体步骤、所需资源和预期产出，供 Builder Agent 执行。"
    ),
    allowed_tools={"docs.read"},
    description="负责制定实施方案",
)

# Builder 角色：负责代码构建
BUILDER_CONFIG = AgentConfig(
    name="builder",
    system_prompt=(
        "你是一个构建 Agent。根据规划方案，使用可用工具编写代码文件并执行验证。"
        "按照方案逐步实现，每一步都输出清晰的构建结果。"
    ),
    allowed_tools={
        "sandbox.write_file",
        "sandbox.execute_command",
        "sandbox.read_file",
        "sandbox.list_files",
    },
    description="负责代码构建和文件操作",
)

# Reviewer 角色：负责质量审查，可检查沙箱产物
REVIEWER_CONFIG = AgentConfig(
    name="reviewer",
    system_prompt=(
        "你是一个审查 Agent。检查 Builder 的输出是否符合规划方案的要求。"
        "评估代码质量、功能完整性和正确性。"
        "使用 sandbox.read_file 和 sandbox.list_files 检查 Builder 在沙箱中生成的代码和测试结果。"
        "通过时输出 'PASS'，未通过时输出 'FAIL' 并说明原因。"
    ),
    allowed_tools={"docs.read", "sandbox.read_file", "sandbox.list_files"},
    description="负责质量审查和验证",
)

# Memory 角色：仅注册为定义，P4 不调度（P5/P6 实现真实记忆功能）
MEMORY_CONFIG = AgentConfig(
    name="memory",
    system_prompt=(
        "你是一个记忆管理 Agent。负责存储和检索长期记忆信息。"
        "当前阶段为模拟模式，仅返回预设结果。"
    ),
    allowed_tools={"memory.search_stub"},
    description="负责长期记忆检索（P4 stub，不在调度链中）",
)

# Agent 注册表：name → AgentConfig 映射，供 Supervisor 查询和校验
AGENT_REGISTRY: dict[str, AgentConfig] = {
    config.name: config
    for config in [
        SUPERVISOR_CONFIG,
        RESEARCH_CONFIG,
        PLANNER_CONFIG,
        BUILDER_CONFIG,
        REVIEWER_CONFIG,
        MEMORY_CONFIG,
    ]
}


class TaskItem(BaseModel):
    """
    单个子任务定义。

    Supervisor LLM 输出的 TaskPlan 中的每个条目，
    指定由哪个 Agent 执行什么任务。

    属性：
        agent_name: 执行此任务的 Agent 角色名称，必须在 AGENT_REGISTRY 中。
        description: 任务描述，传递给子 Agent 作为目标。
        order_index: 任务执行顺序，从 1 开始递增。

    示例：
        >>> item = TaskItem(
        ...     agent_name="research",
        ...     description="调研 Python 二分查找的实现方法",
        ...     order_index=1,
        ... )
        >>> item.agent_name
        'research'
    """

    agent_name: str
    description: str
    order_index: int


class TaskPlan(BaseModel):
    """
    Supervisor 结构化任务计划。

    由 Supervisor LLM 通过 with_structured_output() 生成，
    包含有序的子任务列表。解析失败时使用 fallback 默认计划。

    属性：
        tasks: 子任务列表，按 order_index 升序执行。

    示例：
        >>> plan = TaskPlan(tasks=[
        ...     TaskItem(agent_name="research", description="调研", order_index=1),
        ...     TaskItem(agent_name="builder", description="构建", order_index=2),
        ... ])
        >>> len(plan.tasks)
        2
    """

    tasks: list[TaskItem]


def get_default_task_plan(goal: str) -> TaskPlan:
    """
    生成默认 4 步任务计划（fallback）。

    当 with_structured_output 解析失败或过滤后为空时使用。
    按标准流程生成 Research → Planner → Builder → Reviewer 四步计划。

    参数：
        goal: 用户原始目标，嵌入到每个子任务的描述中。

    返回：
        TaskPlan: 包含 4 个子任务的默认计划。

    示例：
        >>> plan = get_default_task_plan("实现二分查找")
        >>> len(plan.tasks)
        4
        >>> plan.tasks[0].agent_name
        'research'
    """
    return TaskPlan(
        tasks=[
            TaskItem(
                agent_name="research",
                description=f"调研与以下目标相关的信息和资料：{goal}",
                order_index=1,
            ),
            TaskItem(
                agent_name="planner",
                description=f"基于调研结果，制定以下目标的实施方案：{goal}",
                order_index=2,
            ),
            TaskItem(
                agent_name="builder",
                description=f"根据方案，实现以下目标的代码：{goal}",
                order_index=3,
            ),
            TaskItem(
                agent_name="reviewer",
                description=f"审查以下目标的实现结果是否符合要求：{goal}",
                order_index=4,
            ),
        ]
    )
