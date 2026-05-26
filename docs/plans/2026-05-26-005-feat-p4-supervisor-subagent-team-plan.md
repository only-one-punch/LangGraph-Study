---
title: "feat: P4 Supervisor 与 SubAgent Team"
type: feat
status: active
date: 2026-05-26
origin: docs/分阶段执行文档.md (Section 6: P4 Supervisor 与 SubAgent Team)
---

# P4: Supervisor 与 SubAgent Team

## Overview

在 P3 单 ReAct Agent 之上，实现 Supervisor 编排多个专业子 Agent 的协作模式。Supervisor 接收用户目标后拆解为结构化 TaskPlan，按序调度 Research → Planner → Builder → Reviewer 子 Agent 执行，每个子 Agent 拥有独立的 system prompt、工具权限（ACL）和上下文隔离。Reviewer 失败时触发一次返工循环。所有任务状态写入 `agent_tasks` 表，事件携带 `task_id` 关联到具体子任务。

## Problem Frame

P3 实现了单 ReAct Agent 自主调用工具的闭环，但现实任务往往需要多个专业角色协作——调研、规划、构建、审查各有不同的工具权限和上下文需求。P4 要让系统从"一个 Agent 干所有事"进化为"Supervisor 拆解任务、调度子 Agent、验收结果"的多 Agent 编排模式（参见 origin Section 6.1-6.7）。

## Requirements Trace

### Agent 定义与配置
- R1. 定义 6 个 Agent 角色（Supervisor、Research、Planner、Builder、Reviewer、Memory），每个 Agent 有独立的 system prompt 和工具权限（参见 origin Section 6.3 Agent 职责表）
- R2. AgentConfig 数据结构封装 name、system_prompt、allowed_tools、description（参见 origin Section 6.4 "定义 AgentConfig"）

### 任务拆解与调度
- R3. Supervisor 输出结构化 TaskPlan，至少包含 4 个子任务（参见 origin Section 6.5 验收项"任务拆解"）
- R4. 子 Agent 按 order_index 顺序执行，每个子任务写入 `agent_tasks` 表（参见 origin Section 6.4 "将任务写入 agent_tasks"）
- R5. 子 Agent 上下文隔离——Supervisor 只接收子 Agent 的 output_summary，不接收全部中间日志（参见 origin Section 6.5 验收项"上下文隔离"）

### 返工逻辑
- R6. Reviewer 失败时触发一次 re-route，Builder 修复后 Reviewer 再次审查（参见 origin Section 6.4 "Reviewer 失败时触发一次 re-route"）

### 数据持久化与事件
- R7. agent_tasks 状态完整更新：pending → running → completed/failed/skipped（参见 origin Section 6.5 验收项"数据入库"）
- R8. 所有事件和工具调用携带 task_id，关联到具体子任务

### 前端与兼容性
- R9. 前端事件日志能区分不同子 Agent 的事件（通过 agent_name 着色）
- R10. P3 回归测试全部通过，P3 Demo（"请计算 23 + 19，并读取 docs/intro.md 总结一句话"）仍正常工作
- R11. 前端展示 Tasks 面板，显示任务列表（agent_name、description）和执行状态（pending/running/completed/failed）

## Scope Boundaries

- **不做**：Docker Sandbox 执行（属于 P5，Builder 本阶段使用模拟工具）
- **不做**：真实长期记忆检索（Memory Agent 本阶段为 stub）
- **不做**：并行子 Agent 执行（P4 顺序执行，并行属于后续优化）
- **不做**：Human-in-the-loop 中断恢复（origin 文档中 P4/P5/P8/P9 均涉及，本阶段延后处理）
- **不做**：LangGraph Checkpoint 持久化（继续使用无状态 invoke）
- **不做**：Agent Graph 可视化（属于 P6）
- **延后**：SSE 事件数据脱敏（Builder sandbox 工具的 file_content、command 等参数将在 SSE 中明文传输，P5 真实 Sandbox 时需评估过滤策略）

## Context & Research

### Relevant Code and Patterns

- `apps/api/app/graph/` — P3 ReAct 图结构（state.py、nodes.py、graph.py），P4 新增 supervisor 图
- `apps/api/app/models/agent_task.py` — `AgentTask` 模型，已有 `run_id`、`parent_task_id`、`agent_name`、`status`(pending/running/completed/failed/skipped)、`output_summary`、`order_index`、`depends_on` 字段，P4 直接使用无需迁移
- `apps/api/app/tools/registry.py` — `ToolRegistry` 已有 `check_permission(name, caller)` 和 `all_langchain_tools()`，P4 需新增 `get_tools_for_caller(caller)` 按 ACL 过滤工具
- `apps/api/app/tools/` — 工具 ACL 已定义的调用方：`research`、`planner`、`reviewer`、`react_agent`（docs_tools）、`supervisor`（memory_tools）、`system`（trace_tools）。`builder` 名称尚不存在于任何工具 ACL 中，将在 Unit 2 中新增 sandbox_tools 时引入
- `apps/api/app/worker/tasks.py` — `_run_with_graph()` 入口，P4 新增 `_run_with_supervisor()` 分支
- `apps/api/app/agents/` — 目前只有 `mock_agent.py`，P4 在此目录新增 Agent 定义
- `apps/api/app/core/event_bus.py` — `event_bus.publish()` 接受 `run_id` + dict，P4 事件将携带 `task_id`
- `apps/api/app/graph/nodes.py` — `call_tools` 中 ToolCall 构造的 `task_id` 参数目前硬编码为 None，P4 需传入实际值。`_publish_agent_step` 不涉及 task_id，P4 需评估 AgentEvent 是否需要新增 task_id 字段

### Institutional Learnings

- RunnableConfig 注入模式：`llm`、`session`、`run_id`、`caller`、`event_bus` 通过 `config["configurable"]` dict 传入，不污染图状态（P3 实践验证）
- 全局 sequence 计数器确保事件序列号唯一，避免前端 SSE 去重误删（P3 bug 修复经验）
- DB 写入失败不阻断推理，用 try/except 捕获、log 警告、继续返回结果（mock_agent + call_tools 实践）
- lazy import 避免循环依赖（tasks.py 模式）
- 模块级单例导出模式（event_bus、registry、react_graph）
- 中文 Docstring 和注释规范（CLAUDE.md 要求）

### External References

- LangGraph 多 Agent 模式：Supervisor 通过 send() 或 handoff 模式调度子 Agent
- LangChain Structured Output：`with_structured_output()` 强制 LLM 输出 Pydantic 模型
- P3 已验证 ChatOpenAI + DashScope `base_url` 参数兼容性

## Key Technical Decisions

- **Supervisor 图独立于 ReAct 图**：P4 新建 `supervisor_graph` 作为顶层编排图，它不做工具调用，只做任务拆解和调度。每个子 Agent 复用 P3 的 ReAct 图模式（bind_tools → tool_calls → ToolMessage 循环），但通过 config 注入不同的 system_prompt、caller、task_id 和过滤后的工具集。两个图共享同一套节点函数模式，但 Supervisor 图的节点是调度逻辑而非 LLM 工具调用
- **TaskPlan 作为 Supervisor 的结构化输出**：Supervisor LLM 使用 `with_structured_output(TaskPlan, method='function_calling')` 强制输出 `list[TaskItem]`，每个 TaskItem 包含 agent_name、description、order_index。使用 `method='function_calling'` 而非默认的 `method='json_schema'`，因为 DashScope/DeepSeek 的 OpenAI 兼容接口不支持 Structured Outputs API（response_format），但支持 Function Calling（tool_choice）。避免自由文本解析的不稳定性
- **子 Agent 通过 config 注入差异化配置**：每个子 Agent 共享同一个 `call_model` + `call_tools` 节点函数，但 config.configurable 中传入不同的 `system_prompt`、`caller`、`task_id` 和 `allowed_tools`。这避免了为每个子 Agent 创建独立图的开销
- **子 Agent 执行方式：execute_task 内部直接调用节点函数**：execute_task 节点不构建子图，而是直接在函数内部创建独立的 ReActState dict，然后循环调用 `call_model()` + `should_continue()` + `call_tools()` 函数（Python 函数调用，非 LangGraph 子图）。每个子 Agent 的 state 完全独立：独立的 messages、iteration_count（从 0 开始）。只有 sequence_counter 从 SupervisorState 传入并在执行后更新回 SupervisorState。子 Agent 执行完成后，将 output_summary 和最终 sequence_counter 合并回 SupervisorState
- **ToolRegistry 新增 `get_tools_for_caller(caller)` 方法**：返回 ACL 允许的 StructuredTool 子集，用于 `bind_tools()` 时限制子 Agent 可见工具
- **顺序执行而非并行**：P4 子 Agent 按 `order_index` 顺序执行，前一个完成后才开始下一个。这简化了状态管理和事件序列，并行执行留给后续优化
- **返工逻辑：条件边 + 重试计数器**：Supervisor 图维护 `retry_count: int` 状态。Reviewer 失败时 `should_retry` 条件边检查 `retry_count < 1`，满足则回到 Builder，否则结束
- **Worker 分支：环境变量控制图类型**：`tasks.py` 新增 `SUPERVISOR_MODE` 环境变量，`enabled` 时使用 `_run_with_supervisor()`，空值或 `disabled` 时继续使用 P3 的 `_run_with_graph()`。默认不启用，保留 P3 回归能力
- **P4 不做 Docker Sandbox**：Builder Agent 本阶段使用模拟的 `sandbox.write_file` 和 `sandbox.execute_command` stub 工具，只返回模拟成功结果。真实 Docker 执行属于 P5

## Open Questions

### Resolved During Planning

- **子 Agent 图复用 vs 独立**：选择共享节点函数 + config 注入差异化配置。理由：6 个 Agent 的图拓扑相同（ReAct），只有 system prompt 和工具集不同，无需 6 份图代码
- **TaskPlan 格式**：使用 Pydantic `with_structured_output(TaskPlan, method='function_calling')` 强制结构化输出，避免正则解析
- **返工范围**：只允许 Builder → Reviewer 的一次返工，不允许无限循环
- **并行 vs 顺序**：P4 顺序执行，简化实现

### Deferred to Implementation

- **Supervisor system prompt 的精确措辞**：实现时根据实际 LLM 测试效果调整
- **子 Agent output_summary 的截取策略**：实现时决定是让 LLM 自行总结还是截取最后一条 AIMessage
- **Builder 模拟工具的返回格式**：P4 Builder 用 stub 工具，具体返回值在实现时定义

## High-Level Technical Design

> *This illustrates the intended approach and is directional guidance for review, not implementation specification. The implementing agent should treat it as context, not code to reproduce.*

**Supervisor 图拓扑：**

```
START
  → supervisor_plan(state, config)
    → LLM with_structured_output(TaskPlan) → 校验 + 过滤 → 写入 agent_tasks
  → execute_task(state, config)
    → 获取 current_task_index 对应任务
    → 更新 agent_task status=running
    → 构建 sub-config (system_prompt, caller, task_id, filtered_tools)
    → call_model(state, sub-config) → call_tools → ... → END
    → 更新 agent_task status=completed/failed, output_summary
  → should_continue_tasks(state)
    → current_task_index < len(tasks) → execute_task (下一个任务)
    → 否则 → should_retry
  → should_retry(state)
    → Reviewer 失败且 retry_count < 1 → 回到 execute_task (重置到 Builder 的 task_index)
    → 否则 → summarize
  → supervisor_summarize(state, config)
    → 拼接 output_summary → 更新 run.state_summary
```

**子 Agent 执行复用 ReAct 模式：**

每个子 Agent 的执行本质上是一次 ReAct 循环（call_model → should_continue → call_tools → ... → END），区别仅在于：
- `system_prompt` 不同（通过 config 注入）
- `bind_tools` 只绑定该 Agent 有权限的工具（通过 `get_tools_for_caller(caller)`）
- 所有事件和工具调用携带 `task_id`
- caller 名称用于 ACL 和事件溯源

## Implementation Units

- [ ] **Unit 1: Agent 定义与配置**

**Goal:** 定义 6 个 Agent 角色的配置（system prompt、工具权限），以及 TaskPlan 结构化输出模型。

**Requirements:** R1, R2

**Dependencies:** None

**Files:**
- Create: `apps/api/app/agents/definitions.py`
- Modify: `apps/api/app/agents/__init__.py`
- Test: `apps/api/tests/test_agent_definitions.py`

**Approach:**
- `definitions.py`：定义 `AgentConfig` dataclass（name、system_prompt、allowed_tools、description）和 `AGENT_REGISTRY: dict[str, AgentConfig]` 字典
- 6 个 Agent 配置：Supervisor（拆任务、不调工具）、Research（docs.read、memory.search_stub）、Planner（docs.read）、Builder（模拟 sandbox 工具）、Reviewer（docs.read）、Memory（memory.search_stub——仅注册为角色定义为 P5/P6 预留 ACL 配置，不在 Supervisor 默认调度链中）
- 定义 `TaskPlan` 和 `TaskItem` Pydantic 模型，用于 Supervisor 的 `with_structured_output()` 结构化输出
- `__init__.py`：导出 AGENT_REGISTRY、AgentConfig、TaskPlan

**Patterns to follow:**
- `apps/api/app/tools/registry.py` — 注册表模式
- `apps/api/app/core/config.py` — Pydantic 模型定义风格

**Test scenarios:**
- Happy path: AGENT_REGISTRY 包含 6 个 Agent，每个有 name 和 system_prompt
- Happy path: TaskPlan 模型能解析 JSON 列表为 TaskItem 列表
- Edge case: AgentConfig 的 allowed_tools 与 ToolRegistry 注册的工具名匹配
- Integration: 各 Agent 的 allowed_callers 与 ToolRegistry ACL 一致

**Verification:**
- `pytest tests/test_agent_definitions.py` 全部通过
- `AGENT_REGISTRY["research"]` 的 allowed_tools 包含 `docs.read` 和 `memory.search_stub`

- [ ] **Unit 2: ToolRegistry 扩展与 Builder Stub 工具**

**Goal:** ToolRegistry 新增 `get_tools_for_caller(caller)` 方法按 ACL 过滤工具。新增 Builder 使用的模拟 sandbox 工具。

**Requirements:** R2（工具权限过滤）

**Dependencies:** Unit 1（Agent 定义引用工具名）

**Files:**
- Modify: `apps/api/app/tools/registry.py`
- Create: `apps/api/app/tools/sandbox_tools.py`（Builder 模拟工具）
- Modify: `apps/api/app/tools/__init__.py`
- Test: `apps/api/tests/test_tool_registry.py`（追加测试）
- Test: `apps/api/tests/test_tools_impl.py`（追加 Builder 工具测试）

**Approach:**
- `registry.py`：新增 `get_tools_for_caller(caller: str) -> list[StructuredTool]` 方法，遍历所有注册工具，返回 `allowed_callers` 包含 caller 或 `"all"` 的 StructuredTool 列表
- `sandbox_tools.py`：两个 stub 工具
  - `sandbox.write_file(file_path: str, content: str)` → 返回 "file written: {file_path}"，allowed_callers={"builder"}
  - `sandbox.execute_command(program: str, args: list[str])` → 返回 "executed: {program} {' '.join(args)}\nexit_code: 0"，allowed_callers={"builder"}
- `__init__.py`：导入 sandbox_tools 触发注册

**Patterns to follow:**
- `apps/api/app/tools/math_tools.py` — 工具定义和注册模式
- `apps/api/app/tools/registry.py` — 现有 registry 方法模式

**Test scenarios:**
- Happy path: `registry.get_tools_for_caller("research")` 返回 docs.read + memory.search_stub + math.add（math.add 的 allowed_callers={"all"} 是通配符，所有 caller 均可使用）
- Happy path: `registry.get_tools_for_caller("builder")` 返回 sandbox.write_file + sandbox.execute_command
- Happy path: `registry.get_tools_for_caller("supervisor")` 返回空列表（Supervisor 不调工具）
- Error path: `registry.get_tools_for_caller("unknown_agent")` 返回空列表
- Happy path: sandbox.write_file("test.py", "print('hi')") 返回成功消息
- Happy path: sandbox.execute_command("python", ["-m", "pytest"]) 返回模拟成功结果

**Verification:**
- `pytest tests/test_tool_registry.py tests/test_tools_impl.py` 全部通过
- `registry.get_tools_for_caller("builder")` 返回 2 个 StructuredTool

- [ ] **Unit 3: Supervisor 图**

**Goal:** 构建多 Agent 编排图，实现任务拆解 → 子 Agent 调度 → 返工判断 → 最终总结的完整流程。

**Requirements:** R3, R4, R5, R6, R7, R8

**Dependencies:** Unit 1, Unit 2

**Files:**
- Create: `apps/api/app/graph/supervisor_state.py`
- Create: `apps/api/app/graph/supervisor_nodes.py`
- Create: `apps/api/app/graph/supervisor_graph.py`
- Modify: `apps/api/app/graph/__init__.py`
- Modify: `apps/api/app/graph/nodes.py`（修改 call_model 使用 config 中的过滤工具集；修改 _publish_agent_step 接受 agent_name 和 task_id 参数）
- Test: `apps/api/tests/test_supervisor_graph.py`

**Approach:**
- `supervisor_state.py`：定义 `SupervisorState(TypedDict)` 继承 MessagesState，增加 `run_id: str`、`tasks: list[dict]`（TaskPlan 序列化）、`current_task_index: int`、`retry_count: int`、`sequence_counter: int`、`iteration_count: int`
- `supervisor_nodes.py`：
  - `plan_tasks(state, config)`：Supervisor LLM 使用 `with_structured_output(TaskPlan, method='function_calling')` 生成任务计划。生成后校验 TaskPlan：过滤掉 agent_name 不在 AGENT_REGISTRY 中的条目（记录 warning 日志），过滤掉 agent_name='memory' 的条目（P4 stub 不调度）。过滤后为空列表则使用默认 4 步 fallback（Research → Planner → Builder → Reviewer）。校验后写入 `agent_tasks` 表，返回 tasks 列表
  - `execute_task(state, config)`：获取当前任务，更新 agent_task status=running，构建子 Agent config（注入 system_prompt、caller、task_id、过滤工具集），执行子 Agent ReAct 循环（复用 call_model + call_tools 节点逻辑），更新 agent_task status + output_summary
  - `should_continue_tasks(state)`：检查 current_task_index < len(tasks)，是则继续，否则到 should_retry
  - `should_retry(state)`：检查最后一个 Reviewer 任务是否失败且 retry_count < 1，是则回到 execute_task（重新执行 Builder+Reviewer 段），否则到 summarize
  - `summarize(state, config)`：拼接所有子 Agent 的 output_summary 为最终报告（不调用 LLM），更新 run.state_summary。格式为每个子 Agent 一行：`{agent_name}: {output_summary}`
- `supervisor_graph.py`：`build_supervisor_graph()` 工厂函数，组装 StateGraph
- 事件发布：每个子 Agent 执行期间，所有 agent_event 和 tool_call 记录携带 `task_id`
- **call_model 修改**：现有 call_model 硬编码 `registry.all_langchain_tools()`，需改为优先从 config.configurable 读取 `tools` 列表，无则回退到 `all_langchain_tools()`。同时从 config 读取 `caller` 传给 `_publish_agent_step`，替换硬编码的 `'react_agent'`
- **_publish_agent_step 修改**：新增 `agent_name: str = 'react_agent'` 和 `task_id: str | None = None` 参数，替换硬编码值
- **call_tools 修改**：从 config.configurable 读取 `task_id`，传入 ToolCall 和 AgentEvent 构造函数
- 上下文隔离：子 Agent 的 ReAct 循环在 execute_task 内部构建独立的 ReActState（从任务描述开始的新 messages 列表），不继承 Supervisor 的完整对话历史。子 Agent 完成后只返回 output_summary 给 Supervisor。每个子 Agent 的 iteration_count 在 execute_task 内部独立计数，不累积到 SupervisorState
- **返工状态重置**：should_retry 触发返工时，需重置 current_task_index 到 Builder 任务的 order_index，子 Agent 的 iteration_count 独立计数不受影响
- **Session 事务隔离**：子 Agent 共享同一个 SQLAlchemy session，但 call_tools 每次工具调用后独立 commit（现有模式）。execute_task 在每个子 Agent 执行前后各 commit 一次 agent_task status 变更，确保中途失败也能保留状态。子 Agent 内部的 rollback 仅回滚当前工具调用的未提交变更，不影响已 commit 的记录

**Patterns to follow:**
- `apps/api/app/graph/nodes.py` — call_model/call_tools 节点函数模式（RunnableConfig 注入、事件发布、DB 持久化）
- `apps/api/app/graph/graph.py` — build_react_graph() 工厂模式
- `apps/api/app/agents/mock_agent.py` — 事件写入 + event_bus publish 模式

**Test scenarios:**
- Happy path: plan_tasks 生成 4+ 个子任务，写入 agent_tasks 表，状态为 pending
- Happy path: execute_task 正确更新 agent_task status 为 running → completed，output_summary 非空
- Happy path: 所有子 Agent 按顺序执行，agent_tasks 表有完整的生命周期记录
- Happy path: 子 Agent 事件和工具调用携带正确的 task_id
- Integration: 完整 Supervisor 图执行（mock LLM），从 plan → execute → summarize，agent_tasks 有 4+ 条记录
- Error path: 子 Agent 执行失败时，agent_task status=failed，后续任务仍可执行或跳过
- Edge case: should_retry 在 Reviewer 失败时返回 True（retry_count=0），成功时返回 False
- Edge case: retry_count >= 1 时即使 Reviewer 再次失败也不重试
- Edge case: 子 Agent 的 call_tools 中 ACL 使用子 Agent 的 caller 名称，而非 "react_agent"
- Error path: with_structured_output 解析失败时 fallback 到默认 4 步计划（Research → Planner → Builder → Reviewer）
- Edge case: Supervisor LLM 生成的 TaskPlan 中包含未定义的 agent_name 时的校验处理
- Edge case: 子 Agent 的 ReAct 循环使用独立的 ReActState，messages 不累积到 SupervisorState

**Verification:**
- `pytest tests/test_supervisor_graph.py` 全部通过
- Mock LLM 输入 "帮我写一个 Python 二分查找" 后，agent_tasks 表有 4+ 条记录，按 order_index 排序
- Reviewer 返回失败时，retry_count 递增，Builder 被重新调度

- [ ] **Unit 4: Worker 集成与 API 扩展**

**Goal:** Celery Worker 支持 Supervisor 模式执行。新增任务查询 API 和前端子 Agent 事件展示。

**Requirements:** R7, R9, R10, R11

**Dependencies:** Unit 3

**Files:**
- Modify: `apps/api/app/worker/tasks.py`
- Modify: `apps/api/app/api/runs.py`
- Modify: `apps/api/app/schemas/run.py`
- Modify: `apps/web/src/app/runs/[id]/page.tsx`
- Test: `apps/api/tests/test_supervisor_integration.py`
- Test: `apps/api/tests/test_tasks_api.py`

**Approach:**
- `tasks.py`：修改 `_run_with_graph()` 或新增 `_run_with_supervisor()`。Worker 根据 Supervisor 模式标志决定使用 Supervisor 图还是单 ReAct 图。保留 P3 单 Agent 路径不被破坏
- `runs.py`：新增 `GET /api/runs/{run_id}/tasks` 端点，查询 agent_tasks 按 order_index ASC 返回，包含 status/output_summary
- `schemas/run.py`：新增 `TaskResponse` 和 `TaskListResponse` Pydantic DTO
- `page.tsx`：增强事件日志中 `agent_name` 的展示——为不同 Agent 名称使用不同颜色（Supervisor=金色、Research=蓝色、Planner=紫色、Builder=绿色、Reviewer=红色、Memory=青色）。添加"Tasks"面板展示任务列表和状态

**Patterns to follow:**
- `apps/api/app/worker/tasks.py` — 现有 Worker 分支逻辑（openai_api_key 检测）
- `apps/api/app/api/runs.py` — 现有 API 路由模式
- `apps/web/src/app/runs/[id]/page.tsx` — 现有事件渲染和工具调用面板模式

**Test scenarios:**
- Integration: Worker 使用 Supervisor 图执行 run（mock LLM），agent_tasks 表有完整记录
- Integration: P3 单 ReAct Agent 模式仍能正常工作（回归测试）
- Happy path: GET /api/runs/{run_id}/tasks 返回任务列表，按 order_index 排序
- Error path: GET /api/runs/{invalid_id}/tasks 返回 404
- Edge case: 没有任务的 run 返回空列表

**Verification:**
- `pytest tests/test_supervisor_integration.py tests/test_tasks_api.py` 全部通过
- P3 回归测试（test_react_graph.py、test_worker_integration.py、test_api_runs.py）仍通过
- 前端输入 "帮我写一个 Python 二分查找" 后，事件日志能看到不同颜色的 Agent 事件，Tasks 面板显示任务进度

## System-Wide Impact

- **Interaction graph:** Worker tasks.py 是主要变更点。新增 `GET /api/runs/{run_id}/tasks` 端点。Supervisor 图内的 execute_task 节点调用现有 call_model/call_tools 逻辑，向 agent_tasks、agent_events、tool_calls 表和 event_bus 写入。不影响其他表或端点
- **Error propagation:** 子 Agent 执行失败不中断 Supervisor 图——execute_task 捕获异常，将 agent_task 标记为 failed，Supervisor 决定是否继续。Reviewer 失败触发返工。只有 Supervisor LLM API 不可用才向上传播到 Worker 的 try/except
- **State lifecycle risks:** agent_tasks INSERT 使用与 run status 相同的 session。子 Agent 执行期间 agent_task status 从 pending → running → completed/failed，每步 commit 确保中途失败也能保留状态
- **API surface parity:** 新增 GET /api/runs/{run_id}/tasks 端点，不影响现有端点。SSE 事件流自动包含子 Agent 事件（agent_name 字段区分）
- **Integration coverage:** test_supervisor_graph.py 使用 mock LLM 测试完整 Supervisor 图流程。test_supervisor_integration.py 测试 Worker → Supervisor 图 → DB 完整链路
- **Unchanged invariants:** P3 的所有 API 端点、单 ReAct 图、mock_agent 回退、cancel 逻辑不变。ToolRegistry 的现有方法不变（只新增 get_tools_for_caller）

## Risks & Dependencies

| Risk | Mitigation |
|------|------------|
| Supervisor LLM 无法生成有效的结构化 TaskPlan | 使用 `with_structured_output(TaskPlan)` 强制约束输出格式；添加 fallback：解析失败时使用默认 4 步计划 |
| 子 Agent 执行时间过长导致 Worker 超时 | 每个 ReAct 循环保留 max_iterations=10 限制；Worker 总超时由 Celery task time_limit 控制 |
| P3 回归被 P4 代码破坏 | Worker 保留 P3 分支逻辑（单 ReAct 模式）；CI 中先跑 P3 测试再跑 P4 测试 |
| Builder 模拟工具与 P5 真实 Sandbox 接口不一致 | P4 stub 工具的接口签名与 P5 设计保持一致（file_path、content、program、args 参数名），P5 只需替换实现 |
| LLM API 调用成本（多 Agent 每个子任务都调用 LLM） | 使用 DashScope 的 qwen-plus 或 deepseek-v4-pro 等高性价比模型；max_iterations 限制循环次数 |

## Documentation / Operational Notes

- 新增 API 端点 `GET /api/runs/{run_id}/tasks` 需在 runs router 中注册
- Worker 通过 `SUPERVISOR_MODE` 环境变量控制图类型：`enabled` 使用 Supervisor 图，空值或 `disabled` 使用 P3 单 ReAct 图。P4 开发阶段默认不启用，需显式设置 `SUPERVISOR_MODE=enabled` 才使用多 Agent 模式
- Demo 验证：启动 Worker 后在前端输入 "帮我写一个 Python 二分查找项目"，观察 Supervisor 拆任务 → 子 Agent 执行 → 事件流
- P4 Builder Agent 使用模拟工具（sandbox.write_file 和 sandbox.execute_command 返回模拟成功结果），Demo 中用户看到的 Builder 执行结果是预定义的成功消息，非真实代码生成。真实 Docker Sandbox 执行属于 P5
- 前端颜色映射：Supervisor(金色)、Research(蓝色)、Planner(紫色)、Builder(绿色)、Reviewer(红色)、Memory(青色)

## Sources & References

- **Origin document:** [docs/分阶段执行文档.md](docs/分阶段执行文档.md) (Section 6)
- **P3 plan (completed):** [docs/plans/2026-05-25-004-feat-p3-react-tool-registry-plan.md](docs/plans/2026-05-25-004-feat-p3-react-tool-registry-plan.md)
- Existing model: `apps/api/app/models/agent_task.py`
- Existing registry: `apps/api/app/tools/registry.py`
- Existing graph: `apps/api/app/graph/nodes.py`
