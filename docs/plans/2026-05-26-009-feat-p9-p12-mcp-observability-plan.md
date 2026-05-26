---
title: "feat: P9 MCP Server + P12 可观测性与生产化收尾"
type: feat
status: active
date: 2026-05-26
origin: docs/分阶段执行文档.md (Section 11: P9 MCP Server + Section 14: P12 可观测性与生产化收尾)
---

# P9 + P12: MCP Server 与可观测性生产化收尾

## Overview

将项目的工具、资源和 Prompt 通过 MCP (Model Context Protocol) 标准暴露给外部客户端（如 Claude Desktop、MCP Inspector），同时为整个系统接入 LangSmith tracing、OpenTelemetry instrumentation 和 token/cost/latency 追踪，完成面试展示所需的生产化包装和文档。

两个阶段合并理由：P9 暴露外部接口，P12 加生产级可观测性，两者都是"外部对接和生产就绪"主题。P12 的面试文档部分需等其他计划完成，但主体开发可并行推进。

## Problem Frame

当前系统（P0-P5）已具备完整的 Agent 运行时、工具注册、Supervisor 编排和 Docker Sandbox 能力，但存在两个关键缺口：

1. **外部对接缺失**：所有工具和资源只能在内部 LangGraph 图中使用，无法被外部 MCP 客户端发现和调用（参见 origin Section 11.1）。
2. **生产可观测性不足**：没有统一的 tracing/metrics 体系，无法量化每次 Run 的 token 消耗、成本、延迟和错误分类（参见 origin Section 14.1）。

## Requirements Trace

### MCP Server (P9)
- R1. 使用 FastMCP 构建 MCP Server，支持 tools/list、tools/call、resources/list、resources/read、prompts/list、prompts/get（参见 origin Section 11.2 交付范围）
- R2. 暴露 7 个 MCP 工具：sandbox.read_file、sandbox.write_file、sandbox.execute_command、memory.search、trace.read、docs.search、skill.load（参见 origin Section 11.3 Tools 列表）
- R3. 暴露 3 类 Resource：trace://runs/{run_id}、memory://user/preferences、sandbox://runs/{run_id}/files（参见 origin Section 11.3 Resources 列表）
- R4. 暴露 4 个 Prompt 模板：code_review、task_planning、memory_consolidation、react_agent_system（参见 origin Section 11.3 Prompts 列表）
- R5. 所有 MCP 调用走 Tool Registry ACL 权限校验（参见 origin Section 11.4 "所有 MCP 调用仍走 Tool Registry ACL"）
- R6. MCP 写操作接入 Human Approval（参见 origin Section 11.4 "MCP 写操作接入 Human Approval"）
- R7. MCP Inspector 可验证工具列表、调用和资源读取（参见 origin Section 11.5 验收标准）

### 可观测性与生产化 (P12)
- R8. LangSmith tracing 集成，graph 和 tool traces 可视化（参见 origin Section 14.3 "接入 LangSmith tracing"）
- R9. OpenTelemetry instrumentation for FastAPI，API 请求有 trace/span（参见 origin Section 14.3 "为 FastAPI 添加 OpenTelemetry"）
- R10. token/cost/latency per run 追踪，每个 run 有 token 和 cost 统计（参见 origin Section 14.3 "统计 token、latency、cost"）
- R11. 错误分类体系：TOOL_VALIDATION_ERROR、PERMISSION_DENIED、SANDBOX_TIMEOUT、LLM_OUTPUT_PARSE_ERROR、CHECKPOINT_RESUME_ERROR（参见 origin Section 14.3 错误分类列表）
- R12. docs/ARCHITECTURE.md 架构文档（参见 origin Section 14.3 "完成 docs/ARCHITECTURE.md"）
- R13. docs/INTERVIEW_NOTES.md 面试文档（参见 origin Section 14.3 "完成 docs/INTERVIEW_NOTES.md"）
- R14. Hero Demo 脚本（参见 origin Section 14.4 验收标准 "5 分钟内可完整展示 Hero Scenario"）

## Scope Boundaries

- **不做**：MCP Client 实现（本计划只做 Server 端）
- **不做**：Skills System（属于 P10，本计划只暴露 skill.load MCP 工具的 stub）
- **不做**：Evaluation System UI（属于 P11）
- **不做**：长期记忆真实向量检索（属于 P8，memory.search 暂用 stub 或内存检索）
- **不做**：Next.js 前端 MCP 页面（属于 P6，本计划聚焦后端 MCP 挂载和可观测性）
- **不做**：MCP 认证/鉴权（MCP 端点当前无认证保护，仅限本地开发使用；生产部署需添加 API Key 或 OAuth 认证，本计划将此作为已知安全限制标注在文档中）
- **延后**：INTERVIEW_NOTES.md 的最终完善需等其他阶段（P6-P11）完成后补充，本计划先写已有阶段的面试材料
- **延后**：Human Approval 完整流程（需 LangGraph interrupt 集成），MCP 侧先定义 approval 接口并返回 pending 状态

## Context & Research

### Relevant Code and Patterns

- `apps/api/app/tools/registry.py` — `ToolRegistry` 全局单例，已有 `execute_tool(tool_name, caller, input_dict)` 包含 ACL、校验、超时、错误处理完整链路
- `apps/api/app/tools/base.py` — `ToolDefinition`（name, description, input_schema, tool_fn, allowed_callers, timeout_ms）和 `ToolError`（error_code, message, tool_name）
- `apps/api/app/tools/sandbox_tools.py` — sandbox.read_file/write_file/execute_command/list_files 工具，通过 contextvars 获取 run_id
- `apps/api/app/tools/memory_tools.py` — memory.search_stub 工具，返回 mock JSON
- `apps/api/app/tools/trace_tools.py` — trace.write_event 工具（no-op）
- `apps/api/app/tools/docs_tools.py` — docs.read 工具，已有路径安全校验
- `apps/api/app/main.py` — FastAPI 入口，已有 CORS 中间件，可挂载 MCP sub-app
- `apps/api/app/core/config.py` — `Settings` 已有 langchain_tracing_v2、langchain_api_key、langchain_project 配置项
- `apps/api/app/core/event_bus.py` — Redis Pub/Sub 事件总线，publish/subscribe 模式
- `apps/api/app/api/runs.py` — Run API 路由，SSE 事件流，tool-calls 查询
- `apps/api/app/worker/tasks.py` — Celery 任务入口，`_run_with_graph()` 和 `_run_with_supervisor()` 两个执行路径
- `apps/api/app/agents/definitions.py` — AgentConfig 定义和 AGENT_REGISTRY
- `apps/api/app/models/tool_call.py` — ToolCall 审计模型，已有 status/duration_ms/error_code
- `apps/api/app/models/agent_event.py` — AgentEvent 事件模型
- `apps/api/app/models/agent_run.py` — AgentRun 模型，已有 state_summary (JSONB)
- `apps/api/app/mcp/__init__.py` — 空目录，待实现
- `apps/api/requirements.txt` — 已包含 `mcp>=1.0.0` 依赖

### Institutional Learnings

- 全局单例导出模式（registry、event_bus、react_graph），新模块遵循此模式
- RunnableConfig 注入模式：运行时依赖通过 configurable dict 传入，不污染图状态
- lazy import 避免循环依赖（tasks.py 模式）
- DB 写入失败不阻断主流程，try/except 捕获 + log 警告
- contextvars 传递 run_id 等请求上下文（sandbox_tools 模式）
- 中文 Docstring 和注释规范（CLAUDE.md）
- Pydantic v2 schema 校验贯穿工具系统

### External References

- FastMCP 官方文档：通过 `FastMCP("name")` 创建 Server，`@mcp.tool`/`@mcp.resource`/`@mcp.prompt` 装饰器注册组件，`mcp.http_app(path="/")` 生成 ASGI app 挂载到 FastAPI
- MCP 协议标准：tools/list + tools/call、resources/list + resources/read、prompts/list + prompts/get 三组接口
- OpenTelemetry Python：`opentelemetry-instrumentation-fastapi` 自动 instrumentation，`TracerProvider` + `SpanProcessor` 配置
- LangSmith：通过 `LANGCHAIN_TRACING_V2=true` + `LANGCHAIN_API_KEY` 环境变量启用，LangChain/LangGraph 自动上报

## Key Technical Decisions

- **Decision: FastMCP 挂载为 FastAPI sub-app 而非独立进程**：利用 FastMCP 的 `mcp.http_app()` 生成 ASGI app，通过 `app.mount("/mcp", mcp_app)` 挂载到现有 FastAPI，复用同一端口和进程，降低部署复杂度。MCP 和 REST API 共享数据库连接和 Tool Registry 实例。

- **Decision: MCP 工具通过 Tool Registry 间接调用而非直接函数调用**：MCP tool handler 统一通过 `registry.execute_tool(tool_name, "mcp_external", input_dict)` 调用，复用已有的 ACL、schema 校验、超时和错误处理链路。MCP caller 标识为 `"mcp_external"`，通过 MCP 初始化时扩展各工具的 allowed_callers 集合来授权（保留原始 caller 集合不变）。写操作在调用 registry 前由 MCP wrapper 拦截做 approval 检查。

- **Decision: MCP 写操作返回 approval_required 状态而非阻塞等待**：sandbox.write_file 和 sandbox.execute_command 等写操作在 MCP 侧检查 `requires_approval` 标记，标记为 true 时返回 `{"status": "approval_required", "approval_id": "..."}` 结构，由外部客户端处理审批流程后再调用确认端点。避免 MCP Server 阻塞在 Human Approval 上。

- **Decision: OpenTelemetry 和 LangSmith 并行使用**：LangSmith 负责 LangChain/LangGraph 内部的 graph trace 和 tool trace，OpenTelemetry 负责 FastAPI HTTP 层和业务逻辑层的通用 tracing。两者互补而非替代。

- **Decision: token/cost 统计通过 callback 机制在 LLM 调用后采集**：利用 ChatOpenAI 的 callbacks 机制（`get_openai_callback` 或自定义 callback handler），在每次 LLM 调用后记录 prompt_tokens、completion_tokens、total_cost 到 agent_runs.state_summary 中。

- **Decision: 错误分类复用 ToolError.error_code 并扩展**：P3/P5 已定义 PERMISSION_DENIED、TOOL_VALIDATION_ERROR、TIMEOUT、INTERNAL_ERROR，P12 新增 SANDBOX_TIMEOUT、LLM_OUTPUT_PARSE_ERROR、CHECKPOINT_RESUME_ERROR，统一记录到 tool_calls.error_code 和 agent_events.data 中。

## Open Questions

### Resolved During Planning

- Q: MCP Server 是独立进程还是挂载到 FastAPI？ → 挂载为 sub-app，复用进程和端口
- Q: MCP 写操作如何处理 Human Approval？ → 返回 approval_required 状态，不阻塞
- Q: token/cost 如何采集？ → ChatOpenAI callback 机制
- Q: LangSmith 和 OTEL 关系？ → 并行互补，LangSmith 负责图内部，OTEL 负责 HTTP 层

### Deferred to Implementation

- D1: memory.search MCP 工具在 P8 完成前使用 stub 还是内存搜索 → 取决于 P8 进度，先用 stub
- D2: skill.load MCP 工具在 P10 完成前如何实现 → 先返回空结果或 stub
- D3: INTERVIEW_NOTES.md 中 P6-P11 相关内容的具体素材 → 等其他计划完成后补充
- D4: MCP SSE 传输还是 HTTP 传输 → FastMCP 默认用 HTTP（推荐），但保留 SSE 选项用于 Inspector 兼容

## High-Level Technical Design

> *以下图示描述系统架构方向，供审阅验证，不是实现规范。实施 Agent 应将其作为上下文而非代码复制品。*

### MCP Server 集成架构

```mermaid
graph TB
    subgraph "FastAPI 主进程"
        API["FastAPI REST API<br/>/api/runs, /api/..."]
        MCP_APP["MCP ASGI Sub-App<br/>/mcp/*"]
        API --> MCP_APP
    end

    subgraph "MCP Server (FastMCP)"
        MT["MCP Tools<br/>sandbox.read_file<br/>sandbox.write_file<br/>sandbox.execute_command<br/>memory.search<br/>trace.read<br/>docs.search<br/>skill.load"]
        MR["MCP Resources<br/>trace://runs/{id}<br/>memory://user/preferences<br/>sandbox://runs/{id}/files"]
        MP["MCP Prompts<br/>code_review<br/>task_planning<br/>memory_consolidation<br/>react_agent_system"]
    end

    MCP_APP --> MT
    MCP_APP --> MR
    MCP_APP --> MP

    subgraph "内部依赖"
        REG["Tool Registry<br/>ACL + Schema + Timeout"]
        DB["PostgreSQL<br/>agent_runs, tool_calls, agent_events"]
        REDIS["Redis<br/>Event Bus"]
    end

    MT --> REG
    MT --> DB
    MR --> DB
    MR --> REDIS

    subgraph "外部客户端"
        INSPECTOR["MCP Inspector"]
        CLAUDE["Claude Desktop"]
    end

    INSPECTOR --> MCP_APP
    CLAUDE --> MCP_APP
```

### 可观测性数据流

```mermaid
graph LR
    subgraph "数据采集"
        REQ["FastAPI Request"]
        LLM["ChatOpenAI Call"]
        TOOL["Tool Execution"]
    end

    REQ --> OTEL["OpenTelemetry<br/>HTTP Span"]
    LLM --> LSMITH["LangSmith<br/>Graph Trace"]
    LLM --> CB["Callback Handler<br/>Token/Cost"]
    TOOL --> LSMITH
    TOOL --> DB_TC["tool_calls<br/>duration_ms, error_code"]

    CB --> SUMMARY["agent_runs.state_summary<br/>token_usage, cost"]
    OTEL --> EXPORTER["OTEL Exporter<br/>Console/Jaeger"]

    subgraph "查询"
        API_STATS["GET /api/runs/{id}<br/>含 cost/token 统计"]
    end

    SUMMARY --> API_STATS
```

## Implementation Units

- [ ] **Unit 1: MCP Server 骨架与 FastAPI 挂载**

**Goal:** 创建 FastMCP Server 实例，挂载到 FastAPI 主应用，确保 MCP Inspector 可连接并列出空工具列表。

**Requirements:** R1

**Dependencies:** 无（P0-P5 已完成）

**Files:**
- Create: `apps/api/app/mcp/server.py`
- Modify: `apps/api/app/main.py`
- Modify: `apps/api/app/core/config.py`
- Test: `apps/api/tests/test_mcp_server.py`

**Approach:**
- 在 `app/mcp/server.py` 中创建 `FastMCP("Agent Team Harness")` 实例
- 在 `config.py` 中新增 `mcp_server_enabled: bool = True` 和 `mcp_server_path: str = "/mcp"` 配置项
- 在 `main.py` 中调用 `mcp.http_app(path="/")` 获取 ASGI app，通过 `app.mount("/mcp", mcp_app)` 挂载，并传递 mcp_app 的 lifespan 给 FastAPI
- 编写测试验证 MCP endpoint 响应（HTTP GET /mcp 返回合理状态码）

**Patterns to follow:**
- `apps/api/app/main.py` 中 FastAPI 初始化和中间件挂载模式
- 全局单例导出模式（`mcp_server = FastMCP(...)` 模块级导出）

**Test scenarios:**
- Happy path: MCP endpoint 挂载成功，HTTP 请求 /mcp 路径返回非 404
- Happy path: MCP Inspector 可通过 HTTP 传输连接并列出空工具列表
- Edge case: mcp_server_enabled=false 时不挂载 MCP 路由
- Integration: FastAPI 原有 REST API 路由不受 MCP 挂载影响

**Verification:**
- `uvicorn app.main:app` 启动后，`curl http://localhost:8000/mcp` 返回合理响应
- MCP Inspector 可连接并列出空工具列表

---

- [ ] **Unit 2: MCP Tools 注册——暴露 7 个工具**

**Goal:** 将 sandbox.read_file、sandbox.write_file、sandbox.execute_command、memory.search、trace.read、docs.search、skill.load 注册为 MCP 工具，通过 Tool Registry 间接调用，MCP Inspector 可列出并调用。

**Requirements:** R2, R5

**Dependencies:** Unit 1

**Files:**
- Create: `apps/api/app/mcp/tools.py`
- Modify: `apps/api/app/mcp/server.py`
- Test: `apps/api/tests/test_mcp_tools.py`

**Approach:**
- 为每个 MCP 工具定义 Pydantic input schema（复用或适配已有工具的 schema）
- 使用 `@mcp.tool()` 装饰器注册 7 个工具函数
- 每个工具函数内部统一通过 `registry.execute_tool(tool_name, "mcp_external", input_dict)` 调用，复用已有的 ACL、schema 校验、超时和错误处理链路
- 为支持 MCP 外部调用，在各工具的 `allowed_callers` 中新增 `"mcp_external"`：通过 MCP 侧的 `register_mcp_tools()` 函数集中管理，调用 `registry.get(tool_name)` 获取已有 ToolDefinition，用扩展后的 `allowed_callers` 重新注册（保留原 caller 集合并追加 `"mcp_external"`），不修改原始工具模块代码
- 对于写操作（sandbox.write_file、sandbox.execute_command），在 MCP wrapper 层拦截：调用前检查 `requires_approval` 标记，标记为 true 时跳过 registry.execute_tool，直接返回 `{"status": "approval_required", "approval_id": "..."}` 结构；审批通过后再调用 registry.execute_tool 执行
- 注意：`docs.search` 在现有代码中为 `docs.read`（按路径读取），MCP 侧暴露为 `docs.search` 需新增关键词搜索包装（或直接映射到 docs.read 并在描述中说明按路径搜索）

**Technical design:**
MCP 工具调用流程：
```
MCP Client → tools/call → MCP Tool Handler
  → 写操作检查：requires_approval?
    → 是：返回 {"status": "approval_required", "approval_id": ...}
    → 否/读操作：继续
  → registry.execute_tool(tool_name, "mcp_external", input_dict)
    → ACL 权限检查（mcp_external 在 allowed_callers 中）
    → Pydantic schema 校验
    → 带超时的工具执行
    → 错误处理（ToolError 结构返回）
  → 返回结果给 MCP Client
```

**Patterns to follow:**
- `apps/api/app/tools/` 下各工具模块的注册模式
- `apps/api/app/tools/base.py` 中 ToolDefinition 和 ToolError 的错误处理模式

**Test scenarios:**
- Happy path: MCP tools/list 返回 7 个工具
- Happy path: 调用 sandbox.read_file MCP 工具返回文件内容
- Happy path: 调用 memory.search MCP 工具返回搜索结果
- Happy path: 调用 docs.search MCP 工具返回文档内容
- Error path: 调用不存在的工具返回错误
- Error path: 调用工具时传入非法参数返回校验错误
- Edge case: 写操作（sandbox.write_file）返回 approval_required
- Integration: MCP 工具调用产生的事件和 tool_call 记录可追溯

**Verification:**
- MCP Inspector 的 tools/list 展示 7 个工具及其 schema
- MCP Inspector 的 tools/call 可成功调用 sandbox.read_file、memory.search、trace.read
- 写操作返回 approval_required 状态

---

- [ ] **Unit 3: MCP Resources 和 Prompts 注册**

**Goal:** 注册 3 类 MCP Resource 和 4 个 MCP Prompt，通过 MCP Inspector 可列出和读取。

**Requirements:** R3, R4

**Dependencies:** Unit 1

**Files:**
- Create: `apps/api/app/mcp/resources.py`
- Create: `apps/api/app/mcp/prompts.py`
- Modify: `apps/api/app/mcp/server.py`
- Test: `apps/api/tests/test_mcp_resources.py`
- Test: `apps/api/tests/test_mcp_prompts.py`

**Approach:**

Resources:
- `trace://runs/{run_id}` — 查询 agent_events 表，返回 run 的完整事件流（JSON 数组）
- `memory://user/preferences` — 查询 memory_items 表（scope=user, status=active），返回用户偏好列表
- `sandbox://runs/{run_id}/files` — 列出指定 run 的 workspace 文件树

Prompts:
- `code_review` — 参数：code (str), language (str, default="python")；返回代码审查 prompt 模板
- `task_planning` — 参数：goal (str), context (str, optional)；返回任务规划 prompt 模板
- `memory_consolidation` — 参数：trace_summary (str)；返回记忆归纳 prompt 模板
- `react_agent_system` — 参数：task_type (str, optional)；返回 ReAct Agent 系统 prompt 模板

使用 `@mcp.resource("uri://{param}")` 装饰器注册 Resource，`@mcp.prompt` 装饰器注册 Prompt。

**Patterns to follow:**
- `apps/api/app/api/runs.py` 中数据库查询模式
- `apps/api/app/tools/docs_tools.py` 中路径安全校验模式

**Test scenarios:**
- Happy path: resources/list 返回 3 个 resource URI 模板
- Happy path: resources/read trace://runs/{valid_id} 返回事件流 JSON
- Happy path: resources/read memory://user/preferences 返回偏好列表
- Happy path: resources/read sandbox://runs/{valid_id}/files 返回文件列表
- Happy path: prompts/list 返回 4 个 prompt
- Happy path: prompts/get code_review 返回 prompt 模板文本
- Error path: resources/read trace://runs/{invalid_id} 返回空或错误
- Edge case: memory_items 表为空时 resource 返回空数组

**Verification:**
- MCP Inspector 可列出所有 resources 和 prompts
- 资源读取返回正确数据
- Prompt 模板包含合理的指导内容

---

- [ ] **Unit 4: LangSmith Tracing 集成**

**Goal:** 配置 LangSmith 环境变量和 callback，使 LangGraph 执行过程的 graph trace 和 tool trace 自动上报到 LangSmith 平台。

**Requirements:** R8

**Dependencies:** 无（可独立于 Unit 1-3 开发）

**Files:**
- Modify: `apps/api/app/core/config.py`
- Modify: `apps/api/app/worker/tasks.py`
- Create: `apps/api/app/core/tracing.py`
- Test: `apps/api/tests/test_tracing.py`

**Approach:**
- 在 `config.py` 中确认已有 langchain_tracing_v2、langchain_api_key、langchain_project 配置项（已存在）
- 创建 `app/core/tracing.py` 封装 LangSmith 初始化逻辑：
  - 读取 Settings 中的 tracing 配置
  - 当 langchain_tracing_v2=true 时，设置环境变量 `LANGCHAIN_TRACING_V2`、`LANGCHAIN_API_KEY`、`LANGCHAIN_PROJECT`
  - 提供 `is_tracing_enabled()` 辅助函数
- 在 `worker/tasks.py` 的 `_run_with_graph()` 和 `_run_with_supervisor()` 中调用 tracing 初始化
- 确保 LangGraph invoke 时自动产生 run trace（LangGraph 内置 LangSmith 集成，无需额外代码）

**Patterns to follow:**
- `apps/api/app/core/config.py` 中 Settings 配置模式
- `apps/api/app/worker/tasks.py` 中 lazy import 和环境检测模式

**Test scenarios:**
- Happy path: langchain_tracing_v2=true 时，环境变量正确设置
- Happy path: langchain_tracing_v2=false 时，不设置 tracing 环境变量
- Edge case: langchain_api_key 为空时，tracing 降级为 no-op

**Verification:**
- 启动 Worker 执行一次 Run 后，LangSmith 项目页面可看到 graph 执行 trace
- 每个 graph node 和 tool call 在 LangSmith 中有独立的 span

---

- [ ] **Unit 5: OpenTelemetry Instrumentation**

**Goal:** 为 FastAPI 添加 OpenTelemetry 自动 instrumentation，API 请求产生 trace/span，可导出到 Console 或 Jaeger。

**Requirements:** R9

**Dependencies:** 无（可独立于其他 Unit 开发）

**Files:**
- Create: `apps/api/app/core/otel.py`
- Modify: `apps/api/app/main.py`
- Modify: `apps/api/requirements.txt`
- Test: `apps/api/tests/test_otel.py`

**Approach:**
- 在 requirements.txt 中新增：`opentelemetry-api>=1.20.0`、`opentelemetry-sdk>=1.20.0`、`opentelemetry-instrumentation-fastapi>=0.41b0`、`opentelemetry-exporter-otlp>=1.20.0`（可选，用于 Jaeger 导出）
- 创建 `app/core/otel.py`：
  - 初始化 TracerProvider
  - 添加 ConsoleSpanExporter（默认，用于开发调试）
  - 可选添加 OTLP Exporter（通过 `OTEL_EXPORTER_OTLP_ENDPOINT` 环境变量配置）
  - 提供 `setup_otel()` 函数
- 在 `main.py` 中调用 `setup_otel()` 后再创建 FastAPI app
- 使用 `FastAPIInstrumentor.instrument_app(app)` 自动为所有 API 路由添加 span
- 新增 `otel_enabled: bool = False` 配置项（默认关闭，需显式启用）

**Patterns to follow:**
- `apps/api/app/core/config.py` 中 Settings 扩展模式

**Test scenarios:**
- Happy path: otel_enabled=true 时，API 请求产生 span 并输出到 console
- Happy path: otel_enabled=false 时，不初始化 OTEL
- Integration: GET /api/runs 请求在 console 中显示为 span（包含 HTTP method、path、status code）

**Verification:**
- 启动 API 后，`curl http://localhost:8000/api/runs` 在 console 输出中可见 OTEL span
- 每个 API 请求有 trace_id 和 span_id

---

- [ ] **Unit 6: Token/Cost/Latency 追踪与错误分类体系**

**Goal:** 实现每次 Run 的 token 消耗、成本和延迟统计，建立统一的错误分类体系。

**Requirements:** R10, R11

**Dependencies:** Unit 4（LangSmith 集成复用 callback 机制）

**Files:**
- Create: `apps/api/app/core/cost_tracker.py`
- Create: `apps/api/app/core/error_taxonomy.py`
- Modify: `apps/api/app/worker/tasks.py`
- Modify: `apps/api/app/schemas/run.py`
- Test: `apps/api/tests/test_cost_tracker.py`
- Test: `apps/api/tests/test_error_taxonomy.py`

**Approach:**

Cost Tracker:
- 创建 `app/core/cost_tracker.py`，定义 `RunCostTracker` 类
- 使用 LangChain 的 `get_openai_callback()` context manager 包裹 LLM 调用
- 在 `_run_with_graph()` 和 `_run_with_supervisor()` 中使用 callback 采集 token 使用量
- Run 完成后将 `token_usage`（prompt_tokens, completion_tokens, total_tokens）和 `estimated_cost` 写入 `agent_runs.state_summary` JSONB 字段
- 在 RunResponse schema 中新增 `token_usage` 和 `estimated_cost` 可选字段（从 state_summary 提取）

Error Taxonomy:
- 创建 `app/core/error_taxonomy.py`，定义 `ErrorCategory` 枚举
- 错误分类：TOOL_VALIDATION_ERROR、PERMISSION_DENIED、SANDBOX_TIMEOUT、LLM_OUTPUT_PARSE_ERROR、CHECKPOINT_RESUME_ERROR、TIMEOUT、INTERNAL_ERROR
- 提供 `classify_error(exception) -> ErrorCategory` 辅助函数，根据异常类型和消息自动分类
- 在 `worker/tasks.py` 的异常处理中使用 `classify_error` 并记录到 `agent_runs.error_message`

**Patterns to follow:**
- `apps/api/app/tools/base.py` 中 ToolError 的错误分类模式
- `apps/api/app/worker/tasks.py` 中状态更新和事件发布模式

**Test scenarios:**
- Happy path: LLM 调用后 token_usage 和 cost 正确记录到 state_summary
- Happy path: Run 完成后 API 返回 token_usage 和 estimated_cost
- Happy path: 工具校验异常分类为 TOOL_VALIDATION_ERROR
- Happy path: 权限拒绝异常分类为 PERMISSION_DENIED
- Happy path: 沙箱超时异常分类为 SANDBOX_TIMEOUT
- Happy path: LLM 输出解析失败分类为 LLM_OUTPUT_PARSE_ERROR
- Edge case: 未知异常分类为 INTERNAL_ERROR
- Integration: 失败 Run 的 error_message 中包含错误分类前缀

**Verification:**
- 执行一次 Run 后，GET /api/runs/{id} 响应包含 token_usage 和 estimated_cost
- 失败 Run 的 error_message 以错误分类码开头（如 "[SANDBOX_TIMEOUT] ..."）

---

- [ ] **Unit 7: MCP API 端点与 Human Approval 接口**

**Goal:** 添加 REST API 端点查询 MCP 调用状态和处理 Human Approval。

**Requirements:** R6

**Dependencies:** Unit 2, Unit 6

**Files:**
- Create: `apps/api/app/api/mcp.py`
- Modify: `apps/api/app/main.py`
- Create: `apps/api/app/schemas/mcp.py`
- Test: `apps/api/tests/test_mcp_api.py`

**Approach:**
- 创建 `app/api/mcp.py` 路由模块，包含：
  - `GET /api/mcp/pending-approvals` — 列出等待审批的 MCP 写操作
  - `POST /api/mcp/approvals/{approval_id}/approve` — 批准写操作
  - `POST /api/mcp/approvals/{approval_id}/reject` — 拒绝写操作
- Approval 状态存储在内存 dict 中（生产环境应使用 DB，本阶段简化）
- 创建 `app/schemas/mcp.py` 定义 ApprovalResponse、ApprovalAction 等 DTO
- 将 MCP 路由注册到 FastAPI 主应用

**Patterns to follow:**
- `apps/api/app/api/runs.py` 路由定义模式
- `apps/api/app/schemas/run.py` DTO 定义模式

**Test scenarios:**
- Happy path: 写操作产生 pending approval，可查询列表
- Happy path: 批准后，后续相同写操作直接执行
- Happy path: 拒绝后，写操作不执行
- Edge case: 无 pending approvals 时返回空列表
- Error path: 无效 approval_id 返回 404

**Verification:**
- API 端点可正常调用并返回预期结果
- MCP 写操作流程完整：调用 → 返回 approval_required → 查询 → 审批 → 确认

---

- [ ] **Unit 8: 架构文档与面试材料**

**Goal:** 完成 docs/ARCHITECTURE.md、docs/INTERVIEW_NOTES.md 初稿和 Hero Demo 脚本。

**Requirements:** R12, R13, R14

**Dependencies:** Unit 1-7（需要完整的系统功能来描述架构）

**Files:**
- Create: `docs/ARCHITECTURE.md`
- Create: `docs/INTERVIEW_NOTES.md`
- Create: `docs/HERO_DEMO.md`

**Approach:**

ARCHITECTURE.md:
- 系统整体架构图（更新 PRD 中的架构，反映实际实现）
- 数据流：用户请求 → FastAPI → Celery → LangGraph → Tool → DB → SSE → 前端
- 数据库 ER 图（agent_runs、agent_tasks、agent_events、tool_calls、memory_items、memory_embeddings）
- MCP 协议集成架构
- 可观测性架构（LangSmith + OpenTelemetry）
- 安全模型（Docker Sandbox、Tool ACL、路径守卫、命令过滤）

INTERVIEW_NOTES.md:
- 项目一句话介绍（PRD Section 8.1 的实现版）
- 核心技术决策与理由（每个决策 2-3 分钟讲解）
- 面试 Q&A（覆盖：多 Agent 架构、安全沙箱、长期记忆、可观测性、MCP 协议等）
- 面试官可能深挖的问题和应答

HERO_DEMO.md:
- 环境准备检查清单
- Hero Scenario 完整执行步骤
- 预期输出展示点（Graph 实时高亮、Tool Call 展开、Sandbox 文件树、Memory 审批）
- Demo 脚本话术

**Test expectation:** none — 纯文档交付，无代码行为变更

**Verification:**
- ARCHITECTURE.md 覆盖所有已实现模块
- INTERVIEW_NOTES.md 覆盖所有面试讲点
- HERO_DEMO.md 可在 5 分钟内完整执行

---

## System-Wide Impact

- **Interaction graph:** MCP 挂载到 FastAPI 后，所有 HTTP 请求需经过 FastAPI 路由匹配，新增 `/mcp` 前缀路由不影响 `/api` 和 `/health` 等现有路由
- **Error propagation:** MCP 工具调用失败时，错误通过 ToolError 结构返回给 MCP Client，不传播到 FastAPI 层；OTEL span 记录错误状态但不影响请求返回
- **State lifecycle risks:** Cost/Token 统计写入 state_summary JSONB，需注意并发写入问题（Celery Worker 是单线程消费，风险较低）；Approval 状态使用内存存储，Worker 重启会丢失 pending approvals
- **API surface parity:** MCP 工具和内部 LangGraph 工具共享底层 Tool Registry 执行路径（ACL、校验、超时、错误处理），行为一致；MCP 侧额外在调用 registry 前添加 approval 检查拦截写操作
- **Integration coverage:** MCP Inspector 连接 → tools/list → tools/call → Resource read → Prompt get 的完整链路需端到端验证；LangSmith tracing 需实际执行 Run 后在平台验证
- **Unchanged invariants:** 现有工具模块代码不变（MCP 初始化时动态扩展 allowed_callers，不修改原始工具注册代码）；现有 API 端点行为不变；Worker 执行逻辑不改变核心流程（仅新增 tracing 和 cost 采集包装）

## Risks & Dependencies

| Risk | Mitigation |
|------|------------|
| FastMCP 版本兼容性（mcp>=1.0.0 vs FastMCP 最新版） | requirements.txt 已声明 `mcp>=1.0.0`，FastMCP 2.x 基于 mcp SDK 构建，升级 pin 到兼容版本 |
| MCP ASGI sub-app 与 FastAPI lifespan 冲突 | 参考官方文档将 mcp_app.lifespan 传递给 FastAPI，或使用 Starlette mount 方式 |
| LangSmith 环境变量在 Celery Worker 中未生效 | 在 Worker 进程启动时显式设置环境变量，不依赖 fork 继承 |
| OTEL instrumentation 影响 API 性能 | 默认关闭（otel_enabled=false），仅在需要时启用；生产环境可采样 |
| Approval 内存存储在 Worker 重启后丢失 | 标注为已知限制，后续可迁移到 Redis 或 DB 持久化 |
| INTERVIEW_NOTES.md 内容需等 P6-P11 完成 | 先写 P0-P5 + P9 + P12 已实现部分的材料，标注 TODO 待补充 |
| MCP 端点无认证保护 | 当前仅限本地开发使用，文档中标注安全限制；生产部署前需添加认证机制 |

## Documentation / Operational Notes

- ARCHITECTURE.md 需在所有 Unit 完成后撰写，确保反映最终系统状态
- INTERVIEW_NOTES.md 初稿覆盖已实现阶段，后续阶段完成后追加
- HERO_DEMO.md 假设完整 Hero Scenario 链路可用（依赖 P6-P11 前端和评测）
- 新增环境变量：OTEL_ENABLED、OTEL_EXPORTER_OTLP_ENDPOINT（可选）、MCP_SERVER_ENABLED
- requirements.txt 新增依赖：opentelemetry-api、opentelemetry-sdk、opentelemetry-instrumentation-fastapi、opentelemetry-exporter-otlp（可选）

## Sources & References

- **Origin document:** [docs/分阶段执行文档.md](docs/分阶段执行文档.md) (Section 11: P9 MCP Server + Section 14: P12 可观测性与生产化收尾)
- **PRD document:** [docs/Study-PRD.md](docs/Study-PRD.md) (Section 4.5 MCP 设计 + Section 4.3 LangSmith 深度整合)
- Related code: `apps/api/app/tools/registry.py` (Tool Registry)
- Related code: `apps/api/app/main.py` (FastAPI 入口)
- Related code: `apps/api/app/core/config.py` (配置)
- External docs: [FastMCP 官方文档](https://gofastmcp.com)
- External docs: [OpenTelemetry Python](https://opentelemetry.io/docs/languages/python/)
- External docs: [LangSmith](https://docs.smith.langchain.com/)
- Related plans: `docs/plans/2026-05-26-005-feat-p4-supervisor-subagent-team-plan.md`
- Related plans: `docs/plans/2026-05-26-006-feat-p5-docker-sandbox-safe-execution-plan.md`
