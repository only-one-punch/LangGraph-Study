---
title: "feat: P3 ReAct Loop 与 Tool Registry"
type: feat
status: active
date: 2026-05-25
origin: docs/分阶段执行文档.md (Section 5: P3 ReAct 与 Tool Registry)
---

# P3: ReAct Loop 与 Tool Registry

## Overview

在 P2 端到端链路之上，用真实 LangGraph ReAct 图替换 mock agent，实现 LLM 驱动的工具调用闭环。同时建立声明式 Tool Registry，支持 Pydantic schema 校验、调用方权限控制（ACL）、工具超时和审计持久化。

## Problem Frame

P2 跑通了 FastAPI → Celery → Redis → SSE → Next.js 的完整链路，但 Worker 中运行的是硬编码 5 步 mock agent。没有任何真实的 LLM 调用、工具执行或权限控制。P3 要让系统变成一个真正的 ReAct Agent：LLM 根据用户目标自主决定调用哪个工具、传什么参数，工具执行结果反馈给 LLM 继续推理，直到任务完成（参见 origin Section 5.1-5.6）。

## Requirements Trace

### ReAct Graph
- R1. 实现 LangGraph 最小 ReAct 图：model_node → should_continue → tool_node → model_node → END（参见 origin Section 5.3）
- R9. Worker 使用真实 LangGraph 图执行，替换 mock agent（参见 origin Section 5.1）

### Tool Registry
- R2. Tool Registry 支持声明式注册工具，每个工具绑定 Pydantic input/output schema（参见 origin Section 5.2"Pydantic schema 校验"）
- R3. 工具调用前执行 ACL 检查，未授权调用返回 PERMISSION_DENIED（参见 origin Section 5.2"Tool ACL"）
- R4. Schema 校验失败返回 TOOL_VALIDATION_ERROR（参见 origin Section 5.6 验收项"Schema 校验"）
- R5. 工具超时和错误返回结构化 ToolError（参见 origin Section 5.2"tool timeout 和错误返回"）
- R8. 第一批工具：math.add (all)、docs.read (Research/Planner/Reviewer)、trace.write_event (system)、memory.search_stub (Supervisor/Research)（参见 origin Section 5.4）

### Observability
- R6. 每次 tool call 写入 tool_calls 表，记录 caller、input_json、output_json、status、duration_ms、error_code（参见 origin Section 5.5"将每次 tool call 写入 tool_calls 表"）
- R7. tool.call 和 tool.result 事件写入 agent_events 并通过 event_bus 发布（参见 origin Section 5.5"将 tool event 写入 agent_events"）

### Frontend & Compatibility
- R10. 前端能看到 tool input/output（参见 origin Section 5.6 验收项"UI"）
- R11. P2 回归测试全部通过，P2 验收 Demo 不被破坏

## Scope Boundaries

- **不做**：Supervisor 多 Agent 编排（属于 P4）
- **不做**：Docker Sandbox 执行（属于 P5）
- **不做**：真实长期记忆检索（memory.search_stub 只返回固定 mock 数据）
- **不做**：Human-in-the-loop 中断恢复（属于 P4/P7）
- **不做**：LangGraph Checkpoint 持久化（P3 用最简单的无状态 invoke）
- **不做**：Agent Graph 可视化（属于 P6）

## Context & Research

### Relevant Code and Patterns

- `apps/api/app/worker/tasks.py` — Celery 任务入口，当前调用 `run_mock_agent()`，P3 改为调用 LangGraph 图
- `apps/api/app/agents/mock_agent.py` — P2 的 5 步 mock 流程，P3 保留文件但 Worker 默认使用真实图
- `apps/api/app/models/tool_call.py` — `ToolCall` 模型已定义，含 caller、tool_name、input_json/output_json、status（含 permission_denied）、duration_ms、error_code，P3 直接使用无需迁移
- `apps/api/app/models/agent_event.py` — append-only 事件表，event_type 支持 tool.call / tool.result
- `apps/api/app/core/event_bus.py` — 同步 publish + 异步 subscribe 模式，工具执行期间继续使用 `event_bus.publish()`
- `apps/api/app/core/config.py` — `openai_api_key`、`openai_model`（gpt-4o）、`langchain_*` LangSmith 配置已就绪
- `apps/api/app/db/session.py` — `SessionLocal` 供 Worker 直接使用
- `apps/api/requirements.txt` — `langgraph>=0.2.0`、`langchain-core>=0.3.0`、`langchain-openai>=0.3.0` 已安装
- `apps/api/tests/conftest.py` — 共享 fixtures（engine/tables/db_session/api_client），P3 测试复用
- `apps/web/src/app/runs/[id]/page.tsx` — SSE 事件日志已有 details 折叠展示 data JSON，tool 事件可复用此渲染模式

### Institutional Learnings

- Worker 中使用 lazy import 避免循环依赖（参见 P2 tasks.py 实践）
- event_bus.publish 失败不应阻断主流程（参见 mock_agent.py 的 try/except 模式）
- 测试使用独立 _test 数据库，api_client fixture 自动清理 demo user 数据

### External References

- LangGraph ReAct 模式：MessagesState + StateGraph + conditional edges
- LangChain tool 定义：`@tool(args_schema=PydanticModel)` 或 `StructuredTool`
- ChatOpenAI.bind_tools() 绑定工具到 LLM，模型自动生成 tool_calls
- 自定义 tool node 通过 RunnableConfig 传递 caller identity

## Key Technical Decisions

- **自定义 tool node 而非 prebuilt ToolNode**：需要 ACL 检查、DB 持久化、event_bus 发布三层 side effect，prebuilt ToolNode 不支持这些 hook。自定义 tool node 是一个接收 state + config 的函数，内部按序执行 ACL → validate → execute → persist → publish（参见 research findings）
- **通过 RunnableConfig 传递运行时依赖**：run_id、SQLAlchemy session、caller 名称通过 `config["configurable"]` dict 传入图执行。避免污染 MessagesState，且 LangGraph 0.2.28 已验证支持此模式。session 是 Python 对象，sync invoke 时直接引用传递，无序列化问题
- **ToolDefinition 封装 LangChain Tool + 自定义元数据**：每个工具同时持有 `StructuredTool`（给 bind_tools 用）和 `allowed_callers`/`timeout_ms`（给 registry ACL/超时用）。Registry 返回 ToolDefinition 给自定义 tool node。注意：此抽象服务于 P3+P4 共用需求，P3 只有单一 caller 但 ACL 基础设施在 P4 多 Agent 场景下将被激活
- **P3 单一 caller = "react_agent"**：P3 只有单个 ReAct agent，caller 固定为 "react_agent"。ACL 矩阵已定义各工具的允许 caller，P3 的 react_agent 拥有全部工具权限。P4 将引入多 caller（supervisor/research/planner/builder/reviewer），届时真正发挥 ACL 作用。P3 中 ACL denied 测试作为 P4 准备性测试保留，确保接口正确
- **保留 mock_agent.py 不删除**：P2 的 mock agent 保留作为无 LLM 调用的快速验证手段。Worker tasks.py 新增分支逻辑：如 openai_api_key 为空则回退到 mock agent，否则使用真实图。这确保没有 API key 时仍可运行 P2 Demo
- **tool_calls 在自定义 tool node 内写入**：每次工具执行后立即 INSERT tool_calls 记录，不等到图执行结束。这样即使图中途失败，已执行的工具调用也有审计记录。使用同一个 SQLAlchemy session 保证事务一致性。**Commit 策略**：tool node 内每次工具调用后立即 commit（INSERT tool_calls + agent_events + commit + event_bus publish），与 mock_agent 的每步 commit 模式一致。DB 写入失败时 try/except 捕获异常、log 警告，但仍然返回 ToolMessage 给 LLM（审计记录是 best-effort，不阻断推理循环）
- **无 LangGraph Checkpointer**：P3 不配置 checkpointer，图是无状态执行。P7（短期记忆与上下文管理）再引入 Checkpoint 持久化

## Open Questions

### Resolved During Planning

- **自定义 tool node vs prebuilt ToolNode**：选择自定义。理由见 Key Technical Decisions。
- **依赖注入方式**：通过 RunnableConfig 传递 session/run_id/caller。不污染 state，LangGraph 原生支持。
- **P3 caller 名称**：固定 "react_agent"，ACL 全量放行。P4 再细化。
- **mock_agent 处置**：保留，API key 为空时回退。
- **Checkpointer**：P3 不配置。

### Deferred to Implementation

- **具体 Pydantic schema 字段定义**：每个工具的输入输出字段名和约束在实现时根据实际需求微调
- **LLM 返回 tool_calls 为空时的处理**：在实现时根据实际测试决定是否需要额外处理

## Implementation Units

- [ ] **Unit 1: Tool Registry 核心**

**Goal:** 建立声明式工具注册表，支持 Pydantic schema 校验、ACL 权限检查、超时控制和结构化错误返回。

**Requirements:** R2, R3, R4, R5

**Dependencies:** None

**Files:**
- Create: `apps/api/app/tools/registry.py`
- Create: `apps/api/app/tools/base.py`
- Modify: `apps/api/app/tools/__init__.py`
- Test: `apps/api/tests/test_tool_registry.py`

**Approach:**
- `base.py`：定义 `ToolDefinition` dataclass（name、description、input_schema、allowed_callers、timeout_ms）和 `ToolError` 结构化错误类型
- `registry.py`：`ToolRegistry` 单例类，提供 `register(tool_def)`、`get(name)`、`all_langchain_tools()` 方法。ACL 检查方法 `check_permission(tool_name, caller)` 返回 bool
- 工具执行包装器 `execute_tool(tool_name, caller, input_dict, session, run_id)` 按序执行：ACL 检查 → Pydantic 校验 → 超时执行 → 返回结果或 ToolError
- `__init__.py`：导出 registry 实例和关键类

**Patterns to follow:**
- `apps/api/app/core/event_bus.py` — 单例导出模式（`event_bus = EventBus()`）
- `apps/api/app/core/config.py` — pydantic-settings 导出模式

**Test scenarios:**
- Happy path: 注册工具后可通过 name 获取 ToolDefinition
- Happy path: `all_langchain_tools()` 返回 StructuredTool 列表可传给 bind_tools
- Happy path: allowed caller 执行工具成功
- Error path: 未注册工具抛出 KeyError
- Error path: 未授权 caller 返回 PERMISSION_DENIED ToolError，error_code 正确
- Error path: 输入参数不符合 Pydantic schema 返回 TOOL_VALIDATION_ERROR
- Edge case: 工具执行超时返回 TIMEOUT ToolError
- Edge case: 工具内部异常返回 INTERNAL_ERROR ToolError，不向上抛出

**Verification:**
- `pytest tests/test_tool_registry.py` 全部通过
- 注册 math.add 后 `registry.get("math.add")` 返回有效的 ToolDefinition
- 未授权调用 `registry.check_permission("trace.write_event", "research")` 返回 False

- [ ] **Unit 2: 第一批工具实现**

**Goal:** 实现 4 个具体工具函数，通过 @tool 装饰器 + Pydantic args_schema 定义，注册到 ToolRegistry。

**Requirements:** R8

**Dependencies:** Unit 1

**Files:**
- Create: `apps/api/app/tools/math_tools.py`
- Create: `apps/api/app/tools/docs_tools.py`
- Create: `apps/api/app/tools/trace_tools.py`
- Create: `apps/api/app/tools/memory_tools.py`
- Modify: `apps/api/app/tools/__init__.py`（导入所有工具模块触发注册）
- Test: `apps/api/tests/test_tools_impl.py`

**Approach:**
- 每个工具文件定义 Pydantic input schema、工具函数、创建 ToolDefinition 并调用 `registry.register()`
- `math_tools.py`：MathAddInput(a: float, b: float)，返回 a+b 的字符串，allowed_callers={"all"}，timeout_ms=5000
- `docs_tools.py`：DocsReadInput(file_path: str)，读取 docs/ 目录下指定文件内容，allowed_callers={"research", "planner", "reviewer", "react_agent"}，timeout_ms=10000。路径安全：使用 `os.path.realpath()` 解析为绝对路径，验证结果路径以 docs 基准目录开头，拒绝任何包含 `..` 的路径
- `trace_tools.py`：TraceWriteEventInput(event_type: str, data: dict)，allowed_callers={"system", "react_agent"}，timeout_ms=5000。实际实现为 no-op（返回 "event written"），真实写入由 graph tool node 统一处理
- `memory_tools.py`：MemorySearchInput(query: str, top_k: int=3)，返回固定 mock 数据，allowed_callers={"supervisor", "research", "react_agent"}，timeout_ms=5000
- 工具模块在 `__init__.py` 中导入时自动注册

**Patterns to follow:**
- `apps/api/app/models/` — Pydantic v2 + 类型注解风格
- LangChain `@tool(args_schema=...)` 或 `StructuredTool` 模式

**Test scenarios:**
- Happy path: math.add(23, 19) 返回 "42"
- Happy path: docs.read("intro.md") 读取到文件内容
- Error path: docs.read("nonexistent.md") 返回文件不存在错误
- Error path: docs.read("../../../etc/passwd") 路径越界被拒绝
- Happy path: memory.search_stub("test") 返回 mock 结果
- Integration: 4 个工具都已注册到 registry，`registry.get("math.add")` 非空

**Verification:**
- `pytest tests/test_tools_impl.py` 全部通过
- `registry.get("math.add")`、`registry.get("docs.read")`、`registry.get("trace.write_event")`、`registry.get("memory.search_stub")` 均返回有效 ToolDefinition

- [ ] **Unit 3: LangGraph ReAct 图**

**Goal:** 构建最小 LangGraph StateGraph，实现 ReAct 工具调用循环。自定义 tool node 集成 ACL、DB 持久化和事件发布。

**Requirements:** R1, R6, R7

**Dependencies:** Unit 1, Unit 2

**Files:**
- Create: `apps/api/app/graph/state.py`
- Create: `apps/api/app/graph/nodes.py`
- Create: `apps/api/app/graph/graph.py`
- Modify: `apps/api/app/graph/__init__.py`
- Test: `apps/api/tests/test_react_graph.py`

**Approach:**
- `state.py`：定义 `ReActState(TypedDict)` 继承 MessagesState，增加 `run_id: str`、`iteration_count: int`（默认 0，用于 max_iterations 限制）和 `sequence_counter: int`（默认 0，用于 agent_events 序号生成，避免 DB 查询）字段
- `nodes.py`：
  - `call_model(state, config)`：从 config 获取 ChatOpenAI 实例，bind_tools 后 invoke，返回新 AIMessage
  - `should_continue(state)`：检查 `state["messages"][-1].tool_calls`，有则返回 "tools"，无则返回 END。同时检查 `iteration_count >= max_iterations`（默认 10），超限时返回 END
  - `call_tools(state, config)`：自定义 tool node，从 config.configurable 获取 session/run_id/caller，遍历 tool_calls 执行 ACL → validate → execute → persist（tool_calls 表 task_id 传入 None + agent_events 表 + event_bus publish），返回 ToolMessage 列表。P3 阶段 tool_calls.task_id 始终为 None（P4 引入 task 分解后传入实际 task_id）
- `graph.py`：`build_react_graph()` 工厂函数，组装 StateGraph（START → call_model → should_continue → call_tools → call_model → ...）
- ChatOpenAI 在 tasks.py 中创建，通过 config 传入图（不在图模块内创建，便于测试注入 mock LLM）
- tool node 内的 sequence 计数从数据库查询当前 run 最大 sequence + 1 开始

**Execution note:** 先写 call_tools 节点的失败测试（ACL denied、schema error、timeout），再实现通过逻辑。

**Patterns to follow:**
- `apps/api/app/agents/mock_agent.py` — 事件写入 + event_bus publish 模式
- `apps/api/app/core/event_bus.py` — sync publish 接口
- LangGraph 官方 ReAct quickstart 模式（MessagesState + StateGraph + conditional edges）

**Test scenarios:**
- Happy path: 图收到 "计算 23+19" 后，LLM 生成 math.add tool_call，tool node 执行返回 "42"
- Happy path: tool_calls 表记录了 caller、tool_name、input_json、output_json、status=success、duration_ms > 0
- Happy path: agent_events 包含 tool.call 和 tool.result 事件
- Error path: ACL denied 时 tool_calls 记录 status=permission_denied，返回给 LLM 的 ToolMessage 包含 PERMISSION_DENIED
- Error path: 工具抛异常时 tool_calls 记录 status=error，ToolMessage 包含错误信息
- Integration: 图执行完整 ReAct 循环（invoke），tool call 和 result 都通过 event_bus 发布
- Edge case: LLM 不调用工具直接回复时，图正常结束，无 tool_calls 记录
- Edge case: LLM 循环超过 max_iterations（默认 10 轮）时，图终止并标记 run 为 failed

**Verification:**
- `pytest tests/test_react_graph.py` 全部通过
- 使用 mock LLM 返回 tool_calls，验证 call_tools 节点正确执行 ACL/persist/publish
- tool_calls 表有完整的审计记录

- [ ] **Unit 4: Worker 集成与 API 扩展**

**Goal:** Celery Worker 使用真实 LangGraph 图执行，替换 mock agent。新增 tool_calls 查询 API。

**Requirements:** R6（读取/API 暴露）, R9

**Dependencies:** Unit 3

**Files:**
- Modify: `apps/api/app/worker/tasks.py`
- Modify: `apps/api/app/api/runs.py`
- Modify: `apps/api/app/schemas/run.py`
- Test: `apps/api/tests/test_worker_integration.py`
- Test: `apps/api/tests/test_tool_calls_api.py`

**Approach:**
- `tasks.py`：修改 `run_agent_task`，在函数开头检测 `settings.openai_api_key`：
  - 非空：lazy import 构建图（模块级 compile 一次复用），创建 ChatOpenAI，通过 config.configurable 传入 session/run_id/caller="react_agent"，调用 `graph.invoke()`
  - 为空（默认空字符串）：回退到 `run_mock_agent()`（保持 P2 Demo 可用）
- `runs.py`：新增 `GET /api/runs/{run_id}/tool-calls` 端点，查询 tool_calls 表按 created_at ASC 排序返回，支持 limit/offset 分页参数，响应 schema 包含 items + total
- `schemas/run.py`：新增 `ToolCallResponse` Pydantic DTO（from_attributes）
- 图执行期间的 run 状态更新（created → running → completed/failed）保留在 tasks.py 中处理

**Patterns to follow:**
- `apps/api/app/worker/tasks.py` — 现有 Celery 任务结构（lazy import、双 try/except、status 更新）
- `apps/api/app/api/runs.py` — 现有 API 路由模式（Depends(get_db)、404 处理）

**Test scenarios:**
- Integration: Worker 使用真实图执行 run（mock LLM），tool_calls 和 agent_events 表有记录
- Integration: Worker 无 API key 时回退到 mock agent，行为与 P2 一致
- Happy path: GET /api/runs/{run_id}/tool-calls 返回该 run 的工具调用列表
- Error path: GET /api/runs/{invalid_id}/tool-calls 返回 404
- Edge case: run 执行中取消时，已执行的 tool_calls 仍然有记录

**Verification:**
- `pytest tests/test_worker_integration.py` 和 `tests/test_tool_calls_api.py` 全部通过
- `make worker` 启动后 Worker 日志显示 LangGraph 图编译成功
- P2 回归测试（test_api_runs.py、test_api_cancel.py）仍通过

- [ ] **Unit 5: 前端工具调用展示**

**Goal:** 前端 SSE 事件日志能清晰展示工具调用的 input/output，新增 tool calls 查询。

**Requirements:** R10

**Dependencies:** Unit 4

**Files:**
- Modify: `apps/web/src/lib/api.ts`
- Modify: `apps/web/src/app/runs/[id]/page.tsx`

**Approach:**
- `api.ts`：新增 `ToolCall` interface（id、tool_name、caller、input_json、output_json、status、duration_ms、error_code）和 `getToolCalls(runId)` 函数
- `page.tsx`：在事件日志中增强 tool.call / tool.result 事件的渲染：
  - tool.call：显示工具名称、调用者、输入参数（格式化 JSON）
  - tool.result：显示执行状态（success/error/timeout/permission_denied）、输出结果、耗时
  - 使用不同颜色区分成功（绿）和失败（红）状态
- 可选：在 run detail 页底部添加 "Tool Calls" 折叠面板，展示 GET /api/runs/{run_id}/tool-calls 的结构化列表

**Patterns to follow:**
- `apps/web/src/app/runs/[id]/page.tsx` — 现有事件渲染模式（details 折叠 + JSON stringify）
- `apps/web/src/lib/api.ts` — 现有 API 客户端模式

**Test scenarios:**
- Test expectation: none — 纯 UI 变更，通过手动 Demo 验证

**Verification:**
- 输入 "请计算 23 + 19" 后，前端事件日志显示 math.add 工具调用，可展开看到 input {a: 23, b: 19} 和 output "42"
- 工具执行错误时前端显示红色状态标记

## System-Wide Impact

- **Interaction graph:** Worker tasks.py 是唯一入口变更点。图执行期间 tool node 向 tool_calls 表、agent_events 表和 event_bus 写入，不影响其他表或端点
- **Error propagation:** 工具执行失败不中断图执行——ToolMessage 将错误信息返回给 LLM 自行决定是否重试或换策略。只有图级异常（LLM API 不可用）才向上传播到 tasks.py 的 try/except
- **State lifecycle risks:** tool_calls INSERT 使用与 run status 更新相同的 session，确保同一事务。如 session commit 失败，tool_calls 和 run status 可能不一致——可接受，因为 tool_calls 是审计日志而非状态驱动
- **API surface parity:** 新增 GET /api/runs/{run_id}/tool-calls 端点，不影响现有端点。现有 SSE 事件流自动包含 tool.call / tool.result 事件
- **Integration coverage:** test_react_graph.py 使用 mock LLM 测试完整 tool node 流程（ACL → validate → execute → persist → publish）。test_worker_integration.py 测试 Worker 到图到 DB 的完整链路
- **Unchanged invariants:** P2 的所有 API 端点、SSE 机制、cancel 逻辑和 Next.js 页面结构不变。mock_agent.py 保留作为 API key 为空时的回退

## Risks & Dependencies

| Risk | Mitigation |
|------|------------|
| OpenAI API key 未配置时无法运行真实图 | 检测 key 为空自动回退 mock agent，确保 P2 Demo 不受影响 |
| LLM 产生不合法 tool_calls（工具名不存在） | tool node 查找失败时返回 ToolMessage 错误，LLM 自行纠正 |
| LLM 陷入无限工具调用循环 | 图添加 max_iterations 限制（默认 10 轮），超限强制结束并标记 run 为 failed |
| 工具执行耗时过长影响 Worker | 每个工具设置 timeout_ms，超时返回 TIMEOUT 错误不阻塞 |
| P2 回归测试被 P3 代码破坏 | CI 中先跑 P2 测试（test_api_runs.py、test_api_cancel.py、test_worker_tasks.py）再跑 P3 测试 |

## Documentation / Operational Notes

- `.env.example` 需添加 `OPENAI_API_KEY` 说明（如已有则确认）
- 新增 API 端点 `GET /api/runs/{run_id}/tool-calls` 需更新 `apps/api/app/main.py` 路由注册（如 runs router 已 include 则无需额外操作）
- Demo 验证命令：启动 Worker 后在前端输入 "请计算 23 + 19"，观察 tool call 事件

## Sources & References

- **Origin document:** [docs/分阶段执行文档.md](docs/分阶段执行文档.md) (Section 5)
- **P2 plan (completed):** [docs/plans/2026-05-23-003-feat-p2-run-lifecycle-trace-plan.md](docs/plans/2026-05-23-003-feat-p2-run-lifecycle-trace-plan.md)
- Existing model: `apps/api/app/models/tool_call.py`
- Existing event bus: `apps/api/app/core/event_bus.py`
- External: LangGraph ReAct quickstart, LangChain tool-calling docs
