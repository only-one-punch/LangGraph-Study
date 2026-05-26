---
title: "feat: P2 Run 生命周期与实时 Trace"
type: feat
status: completed
date: 2026-05-23
origin: docs/分阶段执行文档.md (Section 4: P2 Run 生命周期与实时 Trace)
---

# P2: Run 生命周期与实时 Trace

## Overview

在 P1 数据库基础设施之上，实现 Agent Run 的完整生命周期：创建、Celery 异步执行、事件写入、Redis 实时推送、SSE 前端订阅。P2 是项目的第一个"端到端垂直切片"——从 FastAPI API 到 Celery Worker 到 Next.js 前端，串联起完整的运行链路。

## Problem Frame

P1 完成了 11 张表的 schema 定义和 seed 数据验证，但所有目录（`api/`、`schemas/`、`worker/`、`agents/`）都是空的。目前没有任何 API 端点、后台任务、或前端页面。用户无法创建 Run、无法执行任务、无法看到实时日志。P2 要让这条链路跑起来：用户在前端输入目标 → FastAPI 创建 Run → Celery Worker 异步执行 mock agent → 事件通过 Redis pub/sub 实时推送到前端（参见 origin: docs/分阶段执行文档.md Section 4.1-4.5）。

## Requirements Trace

- R1a. `POST /api/runs` 创建 `agent_runs` 记录（status=created），返回 `run_id`（参见 origin Section 4.4）
- R1b. 创建成功后派发 Celery 异步任务，将 Celery task_id 写入 `celery_task_id` 字段
- R2. `GET /api/runs` 返回 Run 列表，支持状态筛选
- R3. `GET /api/runs/{run_id}` 返回 Run 详情，包含当前状态和 state_summary
- R4. `GET /api/runs/{run_id}/events` 通过 SSE 实时推送事件流，前端无需刷新即可看到日志（参见 origin Section 4.5 验收项"实时推送"）
- R5. `POST /api/runs/{run_id}/cancel` 取消正在执行的 Run
- R6. Celery Worker 异步执行 mock agent 流程，不阻塞 FastAPI（参见 origin Section 4.5 验收项"异步执行"）
- R7. Mock agent 每一步写入 `agent_events`，事件入库可查（参见 origin Section 4.5 验收项"事件入库"）
- R8. Run 状态从 created → running → completed/failed 正确流转（参见 origin Section 4.5 验收项"状态更新"）
- R9. Next.js 前端有 Run 列表页和实时日志显示
- R10. P1 的验收 Demo 不被破坏（`make infra-up && make migrate && make db-seed` 仍然正常），P1 回归测试（`test_migration_and_seed.py`）通过

## Scope Boundaries

- **不做**：真实的 LangGraph Agent 编排（属于 P3 ReAct 与 Tool Registry）
- **不做**：用户认证/鉴权系统（P2 使用 demo user 的固定 UUID）
- **不做**：Agent Graph 可视化（属于 P6 Next.js 可视化控制台）
- **不做**：Sandbox 执行（属于 P5 Docker Sandbox）
- **不做**：长期记忆检索（属于 P8）
- **不做**：WebSocket 支持（P2 仅用 SSE，如需双向通信后续阶段再评估）

## Context & Research

### Relevant Code and Patterns

- `apps/api/app/db/session.py` — `SessionLocal` 已导出供 Celery Worker 直接使用，`get_db()` yield 生成器已就绪
- `apps/api/app/core/config.py` — `redis_url` 已配置为 `redis://localhost:6379/0`，`database_url` 已配置
- `apps/api/app/models/agent_run.py` — `RunStatus` 枚举（created/planning/running/completed/failed/cancelled）
- `apps/api/app/models/agent_event.py` — append-only 设计，`sequence` 字段用于排序
- `apps/api/app/models/agent_task.py` — `TaskStatus` 枚举（pending/running/completed/failed/skipped）
- `apps/api/app/main.py` — FastAPI 入口，CORS 已配置（允许 localhost:3000），仅 `/health` 和 `/` 路由
- `infra/docker-compose.yml` — Redis 7 Alpine 已运行在 6379 端口
- `Makefile` — `worker` 目标已定义：`cd $(API_DIR) && $(CELERY) -A app.worker worker --loglevel=info`
- `apps/api/requirements.txt` — `celery[redis]>=5.4.0`、`redis>=5.2.0`、`langgraph>=0.2.0` 已安装
- `apps/web/` — Next.js 16 + Tailwind CSS 4 脚手架已就绪

### P1 关键决策（必须遵守）

- **同步 SQLAlchemy**：使用 `postgresql+psycopg://` 同步驱动。Celery Worker 是同步阻塞模型，直接使用 `SessionLocal`。SSE 端点中的数据库查询通过 `run_in_executor` 处理（参见 P1 Plan Key Technical Decisions）
- **Append-only event log**：`agent_events` 表不做 UPDATE/DELETE，Worker 只做 INSERT
- **Demo User UUID**：`00000000-0000-0000-0000-000000000001`（来自 `apps/api/scripts/seed.py`，常量应提取到 `app/core/constants.py` 供 API 和 Worker 共同导入）

## Key Technical Decisions

- **SSE over WebSocket**：Run 事件流是单向的（server → client），SSE 比 WebSocket 更简单、更符合 REST 语义、原生支持自动重连。不需要双向通信（参见 origin Section 4.2"SSE 实时事件流"）
- **Redis Pub/Sub 模式**：Worker 每产生一个事件就 `PUBLISH` 到 `run:{run_id}:events` 频道。SSE 端点 `SUBSCRIBE` 该频道并转发给客户端。新连接时先从数据库查询历史事件补发，再监听实时推送。这避免了 SSE 端点轮询数据库
- **Celery 任务设计**：`run_agent_task(run_id)` 接收 run_id，在 Worker 中加载 Run、执行 mock 流程、写入事件、发布 Redis 消息。任务失败时捕获异常并更新 Run 状态为 `failed`。Celery task_id 存储在 `agent_runs` 表新增的 `celery_task_id` 字段（String 类型），而非复用 `thread_id`（UUID 类型，留给 P3 LangGraph 检查点）
- **新增字段 celery_task_id**：P2 需新增 Alembic 迁移，在 `agent_runs` 表添加 `celery_task_id` 列（String(255), nullable）。`thread_id` 保持不变，留给 P3 LangGraph 使用
- **Mock Agent 流程**：P2 的 mock agent 模拟 5 步流程（run.created → worker.started → mock_agent.step_1 → mock_agent.step_2 → run.completed），每步 sleep 1-2 秒模拟工作。P3/P4 将替换为真实 LangGraph 图
- **用户处理**：P2 使用 demo user 固定 UUID，不实现认证系统。所有 Run 关联到 demo user
- **Cancel 策略**：使用 Celery `revoke(task_id, terminate=True)` 强制终止，同时更新数据库状态为 `cancelled`。如 `celery_task_id` 为空（Run 尚未被 Worker 拾取），仅更新数据库状态，跳过 revoke 调用。P2 不实现协作式取消（mock agent 无需检查 cancel 信号）
- **SSE 实现方式**：使用 Starlette `StreamingResponse` + `text/event-stream` content type。Redis pub/sub 使用 `redis.asyncio`（`aioredis` 已合并进 `redis>=4.2.0`）的 async 客户端，在 async generator 中直接 await，无需 `run_in_executor` 包装。数据库查询仍通过 `run_in_executor` 包装（同步 SQLAlchemy）

## Open Questions

### Resolved During Planning

- **SSE vs WebSocket**：选择 SSE。理由见 Key Technical Decisions。
- **用户认证**：P2 不做认证，使用 demo user UUID。
- **Cancel 策略**：Celery revoke 强制终止，跳过空的 celery_task_id。不实现协作式取消。

### Deferred to Implementation

- **SSE 重连机制**：客户端使用 `EventSource` 自带的 `Last-Event-ID` 重连支持，还是自定义重连逻辑，在实施时根据实际体验决定
- **连接池参数**：P1 已指出连接池参数在 P2 引入实际负载后调整

## Implementation Units

```mermaid
graph TB
    U1[Unit 1: Schemas & Run CRUD API<br/>R1a: 创建记录] --> U2[Unit 2: Celery Worker & Mock Agent<br/>R1b: 派发任务]
    U1 --> U3[Unit 3: SSE & Redis Event Bus]
    U2 --> U3
    U1 --> U4[Unit 4: Cancel & State Validation]
    U2 --> U4
    U1 --> U5[Unit 5: Next.js Run Pages]
    U3 --> U5
```

- [ ] **Unit 1: Pydantic Schemas & Run CRUD API**

**Goal:** 定义 Run API 的请求/响应 DTO，实现 POST/GET/GET:id 三个端点，注册路由到 FastAPI。

**Requirements:** R1a（创建 agent_runs 记录）, R2, R3

**Dependencies:** P1 完成（数据库表、模型、Session）

**Files:**
- Create: `apps/api/app/core/constants.py`（提取 DEMO_USER_ID 等常量，供 API 和 Worker 共同导入）
- Create: `apps/api/app/schemas/run.py`（RunCreate, RunResponse, RunListResponse 等 Pydantic schema）
- Create: `apps/api/app/api/__init__.py`（更新，导出 router）
- Create: `apps/api/app/api/runs.py`（Run CRUD 路由：POST, GET list, GET detail）
- Modify: `apps/api/app/main.py`（注册 runs router）
- Test: `apps/api/tests/test_api_runs.py`

**Approach:**
- Pydantic schema 分为请求（RunCreate）和响应（RunResponse）模型。RunCreate 接收 `goal`（必填）字段；RunResponse 返回完整 run 数据含 id、status、state_summary、created_at 等
- `POST /api/runs`：创建 AgentRun 记录（status=created, user_id=demo_user_uuid），返回 run_id。Celery 任务派发在 Unit 2 补接
- `GET /api/runs`：查询所有 run 列表，按 created_at DESC 排序，支持可选 `status` query parameter 筛选，支持 `limit`/`offset` 分页参数（P2 默认 limit=50）
- `GET /api/runs/{run_id}`：查询单个 run 详情，404 处理
- 在 `main.py` 中注册 router：`app.include_router(runs_router, prefix="/api")`
- 使用 `get_db()` 依赖注入获取数据库会话

**Patterns to follow:**
- FastAPI Router + dependency injection 模式（`Depends(get_db)`）
- Pydantic v2 model_config 配置
- P1 的模型枚举引用：`from app.models.agent_run import RunStatus`
- Demo user UUID：常量应提取到 `app/core/constants.py`，从该模块导入（避免跨 `scripts/` 和 `app/` 的导入耦合）

**Test scenarios:**
- Happy path: POST /api/runs 创建 run，返回 run_id 和 status=created
- Happy path: GET /api/runs 返回 run 列表（含刚创建的 run）
- Happy path: GET /api/runs/{run_id} 返回 run 详情
- Error path: GET /api/runs/{不存在的uuid} 返回 404
- Edge case: GET /api/runs?status=completed 仅返回已完成 run

**Verification:**
- FastAPI 启动无报错，`/docs` 页面显示 3 个 run 端点
- pytest 测试通过

---

- [ ] **Unit 2: Celery Worker & Mock Agent**

**Goal:** 配置 Celery 应用，创建 mock agent 流程，实现 `run_agent_task` 异步任务，补接 POST /api/runs 的任务派发。

**Requirements:** R1b（派发 Celery 任务，保存 task_id）, R6, R7, R8

**Dependencies:** Unit 1（需要在 POST /api/runs 中触发 Celery 任务）

**Files:**
- Create: `apps/api/app/worker/__init__.py`（更新，导出 celery_app）
- Create: `apps/api/app/worker/celery_app.py`（Celery 应用配置，Redis broker）
- Create: `apps/api/app/worker/tasks.py`（run_agent_task 任务定义）
- Create: `apps/api/app/agents/__init__.py`（更新）
- Create: `apps/api/app/agents/mock_agent.py`（Mock agent 流程：5 步模拟）
- Modify: `apps/api/app/api/runs.py`（POST 端点添加 Celery 任务派发）
- Create: `apps/api/alembic/versions/xxx_add_celery_task_id.py`（新增 celery_task_id 列的迁移）
- Test: `apps/api/tests/test_worker_tasks.py`

**Approach:**
- **Alembic 迁移**：新增 `celery_task_id` 列（String(255), nullable）到 `agent_runs` 表。`thread_id` 保留给 P3 LangGraph 检查点使用
- **Celery 应用**：在 `worker/celery_app.py` 创建 Celery 实例，使用 `settings.redis_url` 作为 broker 和 backend。配置序列化（JSON）、任务超时（300s）
- **Mock Agent 流程**：`mock_agent.py` 定义 `run_mock_agent(run_id, session)` 函数，模拟 5 步流程：
  1. run.created 事件
  2. worker.started 事件
  3. mock_agent.step_1 事件（模拟分析阶段，sleep 1-2s）
  4. mock_agent.step_2 事件（模拟执行阶段，sleep 1-2s）
  5. run.completed 事件
  每步：INSERT agent_events（含 sequence 递增），更新 agent_runs 状态
- **Celery 任务**：`run_agent_task(run_id)` 从数据库加载 Run，调用 mock agent，异常时更新状态为 failed 并记录 error_message
- **任务派发**：在 `POST /api/runs` 中调用 `run_agent_task.delay(run_id)`，将 Celery task_id 保存到新增的 `celery_task_id` 字段（String 类型，兼容 Celery 的字符串 task_id）
- **会话隔离**：使用 `SessionLocal()` 在任务内创建独立会话，不跨任务共享
- **导入链注意**：`tasks.py` 使用 lazy import 引用 mock_agent 和 models（函数体内 import），避免 Celery Worker 启动时与 FastAPI 模块的循环依赖。`celery_app.py` 仅配置 broker/序列化，不导入任务定义

**Patterns to follow:**
- `from app.db.session import SessionLocal` — Worker 中直接使用 SessionLocal 而非 get_db
- P1 的 AgentEvent 模型：INSERT 时必须提供 run_id, event_type, sequence, agent_name, data
- P1 的 RunStatus 状态流转：created → running → completed/failed
- Demo user UUID 关联

**Execution note:** 先写 mock_agent 的单元测试（验证事件写入和状态流转），再实现 Celery 集成

**Test scenarios:**
- Happy path: mock_agent 写入 5 个事件，sequence 从 1 到 5 递增
- Happy path: Run 状态从 created → running → completed 正确流转
- Happy path: Run started_at 和 completed_at 被正确设置
- Error path: mock_agent 执行中抛异常，Run 状态更新为 failed，error_message 非空
- Integration: Celery task.delay() 返回有效 task_id
- Edge case: 同一 run_id 不会被重复执行

**Verification:**
- `make worker` 启动 Celery Worker 无报错
- 通过 API POST /api/runs 创建 run 后，Worker 日志显示 mock agent 5 步执行
- 数据库 agent_events 表有 5 条记录，agent_runs 状态为 completed

---

- [ ] **Unit 3: SSE 事件流 & Redis Pub/Sub**

**Goal:** 实现 Redis pub/sub 事件总线，Worker 发布实时事件，SSE 端点订阅并推送给前端。

**Requirements:** R4

**Dependencies:** Unit 1（SSE 路由注册在 runs router 中）, Unit 2（Worker 发布事件到 Redis）

**Files:**
- Create: `apps/api/app/core/event_bus.py`（Redis pub/sub 封装：publish/subscribe）
- Modify: `apps/api/app/worker/tasks.py`（Worker 每步事件 publish 到 Redis）
- Modify: `apps/api/app/agents/mock_agent.py`（接受 event_bus 参数，发布事件）
- Modify: `apps/api/app/api/runs.py`（添加 SSE 端点）
- Test: `apps/api/tests/test_event_bus.py`
- Test: `apps/api/tests/test_api_sse.py`

**Approach:**
- **EventBus 封装**：`core/event_bus.py` 提供两个核心方法：
  - `publish(run_id, event_data)` — 使用同步 `redis-py` 客户端序列化为 JSON，PUBLISH 到 `run:{run_id}:events` 频道（Worker 是同步的）
  - `subscribe(run_id)` — 返回 `redis.asyncio` pubsub 的 async 迭代器，在 async generator 中直接 await，无需 `run_in_executor`
- **Worker 集成**：在 mock agent 的每一步，除了写入数据库外，同时调用 `event_bus.publish()` 发布事件
- **SSE 端点**：`GET /api/runs/{run_id}/events` 返回 `StreamingResponse`：
  1. 先订阅 Redis 频道（开始缓冲实时消息，避免竞态窗口）
  2. 查询数据库中已有的历史事件（按 sequence 排序），逐条发送（数据库查询通过 `run_in_executor` 包装同步 SQLAlchemy）
  3. 消费 Redis 缓冲的新事件并实时转发（直接 await async Redis pubsub，无需 executor）
  4. 客户端断开连接时清理 Redis pubsub 连接
  - 重连时通过 `Last-Event-ID`（sequence）仅发送该 ID 之后的事件，避免重复
- **SSE 数据格式**：每个事件以 `data: {json}\n\n` 格式发送，包含 `id`（用 sequence 作为 SSE event ID）和 `data` 字段
- **Redis 客户端双轨**：Worker（同步）使用 `redis-py` 同步客户端 publish；SSE 端点（async）使用 `redis.asyncio` 客户端 subscribe。两者连接到同一个 Redis 实例

**Patterns to follow:**
- Starlette StreamingResponse + text/event-stream content type
- Redis pub/sub 频道命名：`run:{run_id}:events`
- P1 的同步 SQLAlchemy 约定——SSE 端点中数据库查询通过 `run_in_executor` 包装，但 Redis pub/sub 使用 `redis.asyncio` 直接 await

**Test scenarios:**
- Happy path: EventBus.publish 后 subscribe 能收到事件
- Happy path: SSE 端点先发送历史事件，再发送实时事件
- Edge case: SSE 连接时 run 已完成（没有实时事件），仅返回历史事件后关闭
- Edge case: 客户端断开连接，Redis pubsub 正确清理
- Integration: Worker 发布事件 → SSE 端点接收到格式正确的事件

**Verification:**
- `curl -N http://localhost:8000/api/runs/{run_id}/events` 能看到实时事件流
- SSE 事件格式符合标准（`data:` 前缀，`\n\n` 分隔）

---

- [ ] **Unit 4: Cancel 端点 & 状态机**

**Goal:** 实现 Run 取消功能，包括 API 端点、Celery 任务撤销和状态验证。

**Requirements:** R5

**Dependencies:** Unit 1（路由注册）, Unit 2（Celery 任务管理）

**Files:**
- Modify: `apps/api/app/api/runs.py`（添加 cancel 端点 + 内联状态验证）
- Test: `apps/api/tests/test_api_cancel.py`

**Approach:**
- **状态验证**：在 `runs.py` 内定义 `VALID_TRANSITIONS` 字典，验证合法状态转换：`{created: {running, cancelled}, running: {completed, failed, cancelled}}`。P2 不使用 `planning` 状态（P3 ReAct 编排阶段再定义 planning 的转换规则）。不创建独立的 `state_machine.py` 模块——P2 的转换逻辑足够简单，直接内联即可
- **Cancel 端点**：`POST /api/runs/{run_id}/cancel`：
  1. 查询 run，验证状态为 created 或 running（否则返回 409 Conflict）
  2. 如果 run 有 `celery_task_id`（非空），调用 `app.control.revoke(task_id, terminate=True)`；如果 `celery_task_id` 为空（Run 尚未被 Worker 拾取，或任务已完成清理），跳过 revoke 调用，仅更新数据库状态
  3. 更新 run 状态为 cancelled，设置 completed_at
  4. 写入一条 cancel 事件到 agent_events
- **错误处理**：取消已完成的 run 返回 409，取消不存在的 run 返回 404

**Patterns to follow:**
- HTTP 409 Conflict 用于非法状态操作
- Celery `app.control.revoke()` 用于强制终止

**Test scenarios:**
- Happy path: 取消 running 状态的 run，状态变为 cancelled
- Happy path: 取消 created 状态的 run（celery_task_id 为空，跳过 revoke）
- Happy path: 取消 running 状态的 run（celery_task_id 非空，调用 revoke）
- Error path: 取消已完成的 run 返回 409
- Error path: 取消不存在的 run 返回 404
- Integration: 取消操作写入 agent_events（event_type=run.cancelled）

**Verification:**
- 运行中的 run 可通过 API 取消，Worker 停止执行
- 数据库中 run 状态为 cancelled

---

- [ ] **Unit 5: Next.js Run 列表与详情页**

**Goal:** 创建前端 Run 列表页和详情页，展示实时事件流。

**Requirements:** R9

**Dependencies:** Unit 1（API 端点）, Unit 3（SSE 端点）

**Files:**
- Modify: `apps/web/package.json`（可能需要安装依赖）
- Modify: `apps/web/next.config.ts`（配置 API proxy 到 FastAPI）
- Create: `apps/web/src/app/runs/page.tsx`（Run 列表页）
- Create: `apps/web/src/app/runs/[id]/page.tsx`（Run 详情页 + 实时日志）
- Create: `apps/web/src/lib/api.ts`（API 客户端封装）

**Approach:**
- **API 代理策略**：非 SSE 的 REST API 请求通过 `next.config.ts` rewrites 代理到 `http://localhost:8000/api/**`。SSE 连接（EventSource）直接连接 `http://localhost:8000/api/runs/{id}/events`，利用 P1 已配置的 CORS（允许 localhost:3000），避免 Next.js 中间件对 SSE 流的缓冲问题。后续如有需要可切换到 Next.js Route Handler 做流式代理
- **Run 列表页**（`/runs`）：调用 `GET /api/runs` 获取列表，展示 run_id（截断显示）、goal、status（带颜色标签）、created_at。点击进入详情页
- **Run 详情页**（`/runs/[id]`）：展示 run 完整信息 + 实时事件日志。使用 `EventSource` API 直接连接 FastAPI SSE 端点，实时追加事件到列表
- **SSE 客户端**：使用浏览器原生 `EventSource` API（自动重连）。事件到达时追加到事件列表，页面自动滚动到底部
- **样式**：使用 Tailwind CSS 4 + 暗色主题，保持科技感。列表使用卡片布局，状态用颜色标签（created=灰、running=蓝脉冲、completed=绿、failed=红、cancelled=黄）
- **Cancel 按钮**：详情页展示 running 状态时显示 Cancel 按钮，点击后确认提示，调用 `POST /api/runs/{id}/cancel`，成功后状态标签切换
- **新建 Run**：列表页顶部有输入框 + 提交按钮，调用 `POST /api/runs` 创建新 run，提交期间按钮禁用+加载态
- **交互状态**：(1) 列表页仅页面加载时获取数据，不实时更新；(2) 详情页 SSE 连接中显示加载指示器，空事件时显示"等待 Worker 启动..."提示；(3) SSE 连接断开时显示重连提示；(4) Run 到达终态（completed/failed/cancelled）后 SSE 关闭，前端关闭 EventSource；(5) Worker 未启动导致 Run 长时间停留在 created 时，显示提示文案
- **事件日志样式**：使用 monospace 终端风格（深色背景 + 按行显示事件），每条显示时间戳、event_type、agent_name，data 字段默认折叠
- **导航**：首页 `/` 重定向到 `/runs`，详情页有返回列表的导航链接

**Patterns to follow:**
- Next.js App Router 模式（`page.tsx` per route）
- Tailwind CSS 4 实用类
- 客户端 `EventSource` API

**Test scenarios:**
- Test expectation: none — 前端页面通过手动 Demo 验证（参见 Verification 部分）

**Verification:**
- 打开 `http://localhost:3000/runs` 可看到 run 列表
- 输入目标后创建新 run，自动跳转到详情页
- 详情页实时显示 mock agent 的 5 步事件，无需刷新
- Cancel 按钮可取消 running 状态的 run

## System-Wide Impact

- **Interaction graph:** `POST /api/runs` 触发 Celery 任务派发；Worker 写入 `agent_events` 并发布 Redis 消息；SSE 端点订阅 Redis 频道读取事件。`main.py` 需注册新 router。
- **Error propagation:** Celery Worker 连接失败（Redis 或 PostgreSQL 不可达）导致任务状态为 PENDING/RETRY，Run 停留在 created 状态。SSE 端点连接失败时客户端自动重连（EventSource 内置行为）。
- **State lifecycle risks:** Worker 在更新 Run 状态前崩溃会导致 Run 停留在 running 状态。P2 手动修复方法：`UPDATE agent_runs SET status='failed', error_message='Worker crash — manual cleanup' WHERE id='<run_id>'`。后续阶段可添加 stale-run 自动检测（超过 N 分钟仍在 running 的 run 标记为 failed），P2 不实现。
- **API surface parity:** P3 的 Tool Registry 将通过同一个 event_bus 发布 tool.call/tool.result 事件。P4 的 Supervisor 将替换 mock agent。
- **Unchanged invariants:** P1 的 11 张表 schema 不变；P0 的 Docker Compose 配置不变；`/health` 和 `/` 端点不变。

## Risks & Dependencies

| Risk | Mitigation |
|------|------------|
| Celery Worker 未启动时 POST /api/runs 仍成功，但任务永远不会执行 | 任务状态可通过 `GET /api/runs/{id}` 查询；前端列表页展示 created 状态的 run 提示用户检查 Worker |
| Redis pub/sub 消息丢失（SSE 端点未连接时 Worker 发布的事件） | SSE 连接时先查询数据库历史事件补发，不依赖 pub/sub 的可靠性 |
| SSE 端点使用 `redis.asyncio` 进行 pub/sub，使用 `run_in_executor` 包装数据库查询 | P2 阶段并发量极低（单个用户开发测试），不需要优化 |
| Mock agent 的 sleep 模拟导致测试缓慢 | 测试中使用 mock 替换 sleep，或使用极短延迟（0.1s） |
| Next.js API proxy 与 SSE 不兼容（中间件缓冲流式响应） | SSE 连接直接请求 FastAPI localhost:8000（P1 已配置 CORS），仅非 SSE API 请求走 Next.js rewrites |

## Documentation / Operational Notes

- P2 完成后需验证完整 Demo 流程：`make infra-up` → `make migrate` → `make worker &` → `make api &` → `make web` → 浏览器操作
- Celery Worker 启动命令：`make worker`（已定义在 Makefile）
- 前端代理配置在 `next.config.ts` 的 rewrites 中，SSE 连接直接请求 FastAPI
- **R10 回归验证**：实施完成后运行 `apps/api/tests/test_migration_and_seed.py`，确保 P1 迁移和 seed 测试仍通过
- **Next.js 16 文档**：实施 Unit 5 时查阅 Next.js 16 官方文档确认 App Router、rewrites、EventSource 的最新用法
- **Worker 崩溃恢复**：如 Worker 崩溃导致 Run 卡在 running 状态，手动执行 SQL：`UPDATE agent_runs SET status='failed', error_message='Worker crash — manual cleanup' WHERE id='<run_id>'`

## Sources & References

- **Origin document:** [docs/分阶段执行文档.md](docs/分阶段执行文档.md) (Section 4: P2)
- **PRD:** [docs/Study-PRD.md](docs/Study-PRD.md) (Section 4.1 AR-1, Section 4.9)
- **P1 Plan:** [docs/plans/2026-05-23-002-feat-p1-infrastructure-database-plan.md](docs/plans/2026-05-23-002-feat-p1-infrastructure-database-plan.md)
- Existing code: `apps/api/app/db/session.py` (SessionLocal), `apps/api/app/models/` (11 models)
