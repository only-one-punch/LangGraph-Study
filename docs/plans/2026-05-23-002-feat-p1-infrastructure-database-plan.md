---
title: "feat: P1 基础设施与数据库层"
type: feat
status: active
date: 2026-05-23
origin: docs/分阶段执行文档.md (Section 3: P1 基础设施与数据库)
---

# P1: 基础设施与数据库层

## Overview

建立完整的数据库基础设施：SQLAlchemy 2.0 ORM 模型、Alembic 迁移管理、pgvector 向量列支持，以及 11 张核心业务表的 schema 定义。P1 是所有后续阶段（P2 Run 生命周期、P3 ReAct、P8 长期记忆等）的数据基础。

## Problem Frame

P0 完成了 Monorepo 脚手架和空包结构，但 `db/`、`models/`、`schemas/` 目录下没有任何实现代码。Agent 系统的核心价值之一是结构化持久化——运行状态、任务分解、消息流、工具调用审计、事件追踪、记忆向量、评估结果都需要可靠的数据库支撑。P1 要把这层基础打牢。

## Requirements Trace

- R1. PostgreSQL 16 + pgvector 在 Docker Compose 启动后可连接，`CREATE EXTENSION vector` 成功（已由 P0 完成，P1 需验证）
- R2. SQLAlchemy 2.0 引擎与会话管理可用于 FastAPI 依赖注入；SessionLocal 同时导出供 Celery Worker 直接使用（Worker 集成本身属于 P2）
- R3. Alembic 初始化完成，`alembic upgrade head` 成功创建所有 P1 表
- R4. 11 张核心表全部创建：users、agent_runs、agent_tasks、agent_messages、tool_calls、agent_events、sandbox_artifacts、memory_items、memory_embeddings、eval_cases、eval_results
- R5. `memory_embeddings.embedding` 列使用 pgvector `vector(1536)` 类型
- R6. `agent_events` 设计为 append-only event log
- R7. `tool_calls` 包含审计字段：caller、tool_name、input_json、output_json、status、duration_ms、error_code
- R8. `agent_runs` 保存业务状态摘要
- R9. 可通过 seed 脚本插入 demo user 和 demo run
- R10. 所有表使用 UUID 主键，统一 created_at 时间戳；可变表（users、agent_runs、agent_tasks、memory_items、eval_cases）同时包含 updated_at；append-only 表（agent_events、tool_calls）和一次写入表（sandbox_artifacts、memory_embeddings、eval_results、agent_messages）仅保留 created_at

## Scope Boundaries

- **不做**：Pydantic schema/DTO 定义（属于 schemas/ 层，P2 按需添加）
- **不做**：API 路由或端点（属于 P2）
- **不做**：Celery Worker 配置（属于 P2）
- **不做**：向量索引 HNSW/IVFFlat（数据量达到阈值后再添加，P1 仅定义列类型）
- **不做**：前端页面变更

## Context & Research

### Relevant Code and Patterns

- `apps/api/app/core/config.py` — Pydantic Settings，已包含 `database_url` 和 `redis_url`
- `apps/api/app/main.py` — FastAPI 入口，pgvector 类型注册在 `db/session.py` 的引擎 connect 事件中完成
- `infra/docker-compose.yml` — PostgreSQL (pgvector:pg16) + Redis，已配置健康检查
- `infra/postgres/init.sql` — `CREATE EXTENSION IF NOT EXISTS vector`，已由 P0 创建
- `apps/api/requirements.txt` — SQLAlchemy 2.0.49、Alembic 1.18.4、psycopg 3.3.4 已列出，缺 `pgvector` 和 `pytest`

### External References

- pgvector-python: SQLAlchemy 集成需 `from pgvector.sqlalchemy import VECTOR`，psycopg 3 需在引擎连接事件中注册 `register_vector`
- SQLAlchemy 2.0: 使用 `DeclarativeBase` + `Mapped[T]` + `mapped_column()` 模式
- Alembic: `env.py` 通过 `config.set_main_option("sqlalchemy.url", settings.database_url)` 从 Pydantic Settings 读取连接字符串

## Key Technical Decisions

- **同步 SQLAlchemy**: 使用 `postgresql+psycopg://` 同步驱动。Celery Worker 是同步阻塞模型，FastAPI 路由也可使用同步数据库访问。异步驱动（asyncpg）增加复杂度但 P1 阶段无性能需求。如果后续 P2 SSE 端点需要异步，可通过 `run_in_executor` 处理。**回退成本评估**：如果 P2 证明 `run_in_executor` 的 session 生命周期管理不可行，需要切换到 async SQLAlchemy，此时需重写 `db/session.py` 和所有使用 `get_db` 的路由。由于 P1 阶段没有大量路由代码，回退成本可控。
- **UUID 主键**: 所有表使用 PostgreSQL 原生 `uuid` 类型 + `gen_random_uuid()` 服务端默认值，避免整数 ID 在分布式场景下的冲突风险。
- **pgvector 类型注册**: 在 SQLAlchemy 引擎的 `connect` 事件中注册 `pgvector.psycopg.register_vector`，确保 psycopg 3 正确序列化/反序列化向量数据。
- **Alembic URL 配置**: `alembic.ini` 中不硬编码连接字符串，而是由 `env.py` 从 `app.core.config.settings` 动态读取。
- **模型拆分策略**: 每张表一个模型文件，`models/__init__.py` 统一 re-export，便于 Alembic autogenerate 发现所有表。11 张表虽有强关联的表组，但一表一文件在后续阶段（P3-P12）持续添加新表时更易维护，且 Alembic autogenerate 要求每个模型模块都被显式导入。
- **append-only event log**: `agent_events` 表不提供 UPDATE/DELETE，通过应用层约束（无 onupdate）和文档约定实现。P2 阶段可考虑添加 PostgreSQL trigger 或 role-based REVOKE 来强制执行此约束。
- **agent_events.sequence 并发**: P1 阶段使用 `created_at` 时间戳作为主要排序手段，`sequence` 作为辅助字段。P4 多 Agent 并发场景下，具体并发安全策略（PostgreSQL SEQUENCE、advisory lock 等）在 P4 实施时确定。
- **JSONB 审计字段**: `tool_calls` 的 `input_json` 和 `output_json` 使用 PostgreSQL `JSONB` 类型，支持索引和查询。

## Open Questions

### Resolved During Planning

- **同步 vs 异步**: 选择同步，理由见上方 Key Technical Decisions。
- **UUID vs 自增 ID**: 选择 UUID，与 PRD 中 memory_items/memory_embeddings 的设计一致，且适合分布式 Agent 系统。
- **HNSW 索引时机**: P1 不添加向量索引，数据量不足时索引反而降低写入性能。P8 长期记忆阶段再按需添加。

### Deferred to Implementation

- **连接池参数**: `pool_size` 和 `max_overflow` 的具体数值，在 P2 引入实际负载后根据性能表现调整。
- **Enum 命名规范**: Python enum 类名与 PostgreSQL enum 类型名的映射，实施时根据实际表名确定。

## Implementation Units

```mermaid
graph TB
    U1[Unit 1: DB 基础设施与 Alembic] --> U2[Unit 2: 核心业务模型]
    U1 --> U3[Unit 3: Trace 与审计模型]
    U1 --> U4[Unit 4: 记忆与评估模型]
    U2 --> U5[Unit 5: 迁移与 Seed]
    U3 --> U5
    U4 --> U5
```

- [ ] **Unit 1: 数据库基础设施与 Alembic 初始化**

**Goal:** 建立数据库连接、会话管理、ORM 基类，初始化 Alembic 迁移框架。

**Requirements:** R2

**Dependencies:** P0 完成

**Files:**
- Modify: `apps/api/requirements.txt`（添加 `pgvector>=0.3.0`、`pytest>=8.0`）
- Create: `apps/api/app/db/session.py`（引擎、SessionLocal、get_db 依赖、pgvector 注册）
- Create: `apps/api/app/db/base.py`（DeclarativeBase + 通用 Annotated 类型别名）
- Create: `apps/api/alembic.ini`（Alembic 配置，不硬编码 URL）
- Create: `apps/api/alembic/env.py`（从 Settings 读取 URL，导入所有模型）
- Create: `apps/api/alembic/script.py.mako`（迁移脚本模板）
- Create: `apps/api/alembic/versions/.gitkeep`
- Create: `apps/api/tests/__init__.py`（测试包初始化）
- Create: `apps/api/tests/conftest.py`（pytest fixtures：测试数据库引擎、session、表创建/清理）
- Test: `apps/api/tests/test_db_session.py`

**Approach:**
- `db/base.py` 定义 `Base` 类（`DeclarativeBase` 子类）和可复用的 `Annotated` 类型别名：`uuid_pk`（UUID 主键 + gen_random_uuid）、`timestamp_default`（created_at）、`timestamp_updated`（updated_at + onupdate）
- `db/session.py` 创建同步引擎（`create_engine`，`pool_pre_ping=True`），注册 pgvector 类型（`@event.listens_for(engine, "connect")` 中调用 `register_vector(dbapi_connection)`——注意 connect 事件的第一个参数是原始 DBAPI 连接），导出 `SessionLocal` 和 `get_db` 生成器依赖
- Alembic 初始化：`alembic.ini` 中 `script_location = alembic`，注释掉 `sqlalchemy.url`；`env.py` 中 `sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))` 确保 `from app.core.config import settings` 可用，`config.set_main_option("sqlalchemy.url", settings.database_url)` 动态设置 URL，`target_metadata = Base.metadata` 启用 autogenerate；同时在 `env.py` 中注册 pgvector 自定义渲染器 `@renderers.dispatch_for(VECTOR)` 以支持 autogenerate 正确输出 `VECTOR(N)` 类型
- 测试基础设施：`conftest.py` 提供测试用的数据库引擎和 session fixture，使用 `settings.database_url + "_test"` 或环境变量 `TEST_DATABASE_URL` 连接独立的测试数据库，每个测试会话创建/清理表结构。测试依赖本地 Docker PostgreSQL。

**Patterns to follow:**
- SQLAlchemy 2.0 `DeclarativeBase` + `Mapped[T]` + `mapped_column()` 模式
- FastAPI `yield` 依赖注入模式用于 `get_db()`

**Test scenarios:**
- Happy path: `get_db()` 生成器能创建 Session 对象，yield 后正确关闭
- Happy path: 引擎 `connect` 事件触发后，pgvector 类型已注册（可执行 `SELECT '[1,2,3]'::vector`）
- Integration: `alembic upgrade head` 在无迁移文件时成功执行（无操作）

**Verification:**
- `pip install pgvector pytest` 成功
- Python 可 `from app.db.session import engine, get_db` 无报错
- `alembic upgrade head` 不报错

---

- [ ] **Unit 2: 核心业务模型（users, agent_runs, agent_tasks, agent_messages）**

**Goal:** 定义 Agent 运行时核心业务表的 SQLAlchemy 模型。

**Requirements:** R4, R8, R10

**Dependencies:** Unit 1

**Files:**
- Create: `apps/api/app/models/user.py`
- Create: `apps/api/app/models/agent_run.py`
- Create: `apps/api/app/models/agent_task.py`
- Create: `apps/api/app/models/agent_message.py`
- Modify: `apps/api/app/models/__init__.py`（re-export 所有模型）
- Test: `apps/api/tests/test_models_core.py`

**Approach:**

**users 表:**
- `id` (UUID PK), `username` (str, unique), `email` (str, unique, nullable), `created_at`, `updated_at`

**agent_runs 表:**
- `id` (UUID PK), `user_id` (FK → users), `thread_id` (UUID, 用于 LangGraph 检查点恢复)
- `goal` (Text, 用户输入目标), `status` (Enum: created/planning/running/completed/failed/cancelled)
- `sandbox_path` (str, nullable, 沙箱工作目录路径)
- `state_summary` (JSONB, nullable, 业务状态摘要——Supervisor 每步更新，保存任务进度、当前阶段、关键产物引用)
- `error_message` (Text, nullable), `started_at` (datetime, nullable), `completed_at` (datetime, nullable)
- `created_at`, `updated_at`

**agent_tasks 表:**
- `id` (UUID PK), `run_id` (FK → agent_runs), `parent_task_id` (FK → agent_tasks, nullable, 支持子任务嵌套)
- `agent_name` (str, 指定执行此任务的 Agent 名称)
- `description` (Text, 任务描述), `status` (Enum: pending/running/completed/failed/skipped)
- `output_summary` (Text, nullable, 子 Agent 返回的摘要)
- `order_index` (int, 任务在 plan 中的顺序), `depends_on` (JSONB, nullable, 依赖的任务 ID 列表)
- `created_at`, `updated_at`

**agent_messages 表:**
- `id` (UUID PK), `run_id` (FK → agent_runs), `task_id` (FK → agent_tasks, nullable)
- `role` (Enum: human/ai/system/tool), `content` (Text)
- `agent_name` (str, nullable, 产生此消息的 Agent)
- `metadata_json` (JSONB, nullable, 额外元数据如 tool_call_id 等)
- `created_at`

**Patterns to follow:**
- 所有模型继承 `db.base.Base`
- UUID 主键使用 `Annotated` 类型别名 `uuid_pk`
- Enum 使用 `class Status(str, enum.Enum)` 模式

**Test scenarios:**
- Happy path: 创建 User 实例并写入数据库，查询返回正确
- Happy path: 创建 AgentRun 并关联 User，状态枚举正确映射
- Edge case: AgentRun 的 state_summary 可存储嵌套 JSONB 结构
- Integration: AgentTask 的 run_id 外键约束正确（插入不存在的 run_id 会失败）
- Integration: AgentMessage 的 run_id 和 task_id 外键约束正确

**Verification:**
- 所有 4 个模型可导入且 `Base.metadata.tables` 包含对应表名
- 外键关系正确（可通过 `inspect` 验证）

---

- [ ] **Unit 3: Trace 与审计模型（tool_calls, agent_events, sandbox_artifacts）**

**Goal:** 定义工具调用审计、事件流追踪和沙箱产物的模型。

**Requirements:** R4, R6, R7, R10

**Dependencies:** Unit 1

**Files:**
- Create: `apps/api/app/models/tool_call.py`
- Create: `apps/api/app/models/agent_event.py`
- Create: `apps/api/app/models/sandbox_artifact.py`
- Modify: `apps/api/app/models/__init__.py`（追加 re-export）
- Test: `apps/api/tests/test_models_trace.py`

**Approach:**

**tool_calls 表（审计设计）:**
- `id` (UUID PK), `run_id` (FK → agent_runs), `task_id` (FK → agent_tasks, nullable)
- `caller` (str, 调用方 Agent 名称，用于 ACL 校验)
- `tool_name` (str, 工具标识，如 `sandbox.execute_command`)
- `input_json` (JSONB, 工具输入参数), `output_json` (JSONB, nullable, 工具返回结果)
- `status` (Enum: pending/success/error/timeout/permission_denied)
- `duration_ms` (int, nullable, 执行耗时毫秒)
- `error_code` (str, nullable, 错误分类如 TOOL_VALIDATION_ERROR)
- `created_at`

**agent_events 表（append-only event log）:**
- `id` (UUID PK), `run_id` (FK → agent_runs), `task_id` (FK → agent_tasks, nullable)
- `event_type` (str, 事件类型如 run.created / agent.step / tool.call / tool.result)
- `agent_name` (str, nullable, 产生事件的 Agent)
- `data` (JSONB, nullable, 事件负载，结构因 event_type 而异)
- `sequence` (int, 事件在 run 内的顺序号，用于前端时间线排序)
- `created_at`
- 不设置 `updated_at`，应用层不执行 UPDATE/DELETE 操作

**sandbox_artifacts 表:**
- `id` (UUID PK), `run_id` (FK → agent_runs), `task_id` (FK → agent_tasks, nullable)
- `file_path` (str, 沙箱内相对路径), `file_name` (str)
- `content` (Text, nullable, 文件内容或摘要)
- `language` (str, nullable, 编程语言标识，用于前端语法高亮)
- `security_level` (Enum: safe/reviewed/blocked, 默认 safe)
- `created_at`

**Patterns to follow:**
- 与 Unit 2 相同的 UUID 主键、Enum、时间戳模式
- agent_events 的 `sequence` 字段确保事件顺序，即使写入时间有微小差异

**Test scenarios:**
- Happy path: ToolCall 写入包含完整审计字段（caller, tool_name, input_json, output_json, status, duration_ms, error_code）
- Edge case: ToolCall 的 input_json 可存储复杂嵌套 JSON（如 sandbox 命令结构体）
- Happy path: AgentEvent 的 sequence 字段正确排序
- Integration: AgentEvent 外键到 AgentRun 正确

**Verification:**
- 所有 3 个模型可导入且 `Base.metadata.tables` 包含对应表名
- tool_calls 包含 PRD 要求的全部审计字段

---

- [ ] **Unit 4: 记忆与评估模型（memory_items, memory_embeddings, eval_cases, eval_results）**

**Goal:** 定义 pgvector 向量记忆和自动化评估的模型。

**Requirements:** R4, R5, R10

**Dependencies:** Unit 1

**Files:**
- Create: `apps/api/app/models/memory_item.py`
- Create: `apps/api/app/models/memory_embedding.py`
- Create: `apps/api/app/models/eval_case.py`
- Create: `apps/api/app/models/eval_result.py`
- Modify: `apps/api/app/models/__init__.py`（追加 re-export）
- Test: `apps/api/tests/test_models_memory.py`
- Test: `apps/api/tests/test_models_eval.py`

**Approach:**

**memory_items 表:**
- `id` (UUID PK), `user_id` (FK → users, nullable, 用户偏好类型关联用户)
- `run_id` (FK → agent_runs, nullable, 情景记忆来源 run)
- `scope` (Enum: user/project/agent/procedural, 记忆作用域)
- `memory_type` (Enum: episodic/semantic/procedural/user_preference, 记忆类型)
- `content` (Text, 提炼后的记忆事实文本)
- `importance` (int, 1-10 评分), `confidence` (float, 0-1 评分)
- `status` (Enum: pending_approval/active/disabled)
- `source_summary` (Text, nullable, 记忆来源摘要)
- `created_at`, `updated_at`

**memory_embeddings 表:**
- `id` (UUID PK), `memory_item_id` (FK → memory_items, unique, 一对一)
- `embedding` (VECTOR(1536), pgvector 向量列，用于 OpenAI text-embedding-3-small)
- `embedding_model` (str, 使用的嵌入模型名称)
- `created_at`
- 注意：`embedding` 列使用 `mapped_column(VECTOR(1536))`，不使用 `Mapped[]` 注解因为 VECTOR 不是标准 Python 类型。**维度锁定风险**：1536 是 OpenAI text-embedding-3-small 的维度。如果后续需要支持不同维度的嵌入模型，需创建新表或做数据迁移。P1 选择 1536 是因为 OpenAI 模型是当前首选，且 `embedding_model` 字段可记录使用的具体模型。若需多模型支持，可在 P8 实施时评估是否需要 `memory_embeddings_v2` 表。
- Alembic env.py 中需注册 `VECTOR` 类型的自定义渲染器：`@renderers.dispatch_for(VECTOR)`

**eval_cases 表（P11 预定义 schema）:**
- P1 即创建 eval 表的原因：P1 的核心目标之一是建立完整的数据库 schema，eval 表是 PRD 规划的 11 张表的一部分。即使 P11 才使用，早期建表确保后续阶段不会因 schema 缺失而阻塞。字段设计基于 PRD 明确的评估维度（task_success、security_violation、tool_correctness 等），不依赖 P11 的实现细节。如果 P11 实际需求变化，通过 Alembic migration 调整即可。
- `id` (UUID PK), `name` (str, 用例名称), `description` (Text, 任务描述)
- `difficulty` (str, nullable, 如 easy/medium/hard)
- `expected_tools` (JSONB, nullable, 预期调用的工具列表)
- `assertions` (JSONB, nullable, 断言规则)
- `is_active` (bool, 默认 True), `created_at`, `updated_at`

**eval_results 表:**
- `id` (UUID PK), `eval_case_id` (FK → eval_cases), `run_id` (FK → agent_runs, nullable)
- `task_success` (bool, nullable), `security_violation` (bool, nullable)
- `tool_correctness` (float, nullable, 0-1)
- `loop_efficiency` (int, nullable, 完成步骤数)
- `cost_usd` (float, nullable), `token_count` (int, nullable)
- `report_quality_score` (float, nullable, LLM judge 打分 0-10)
- `error_details` (JSONB, nullable)
- `created_at`

**Patterns to follow:**
- `embedding` 列使用 `mapped_column(VECTOR(1536))` 裸声明（无 Mapped[] 注解）
- Alembic env.py 需 `@renderers.dispatch_for(VECTOR)` 注册自定义渲染器，使 autogenerate 正确输出 `VECTOR(N)` 类型

**Test scenarios:**
- Happy path: MemoryItem 写入并查询，scope/memory_type 枚举正确映射
- Happy path: MemoryEmbedding 写入向量数据（Python list），读取时返回正确维度
- Edge case: MemoryEmbedding.embedding 接受 None（nullable）和 list 输入
- Happy path: EvalCase 写入 expected_tools JSONB，查询返回正确结构
- Integration: MemoryEmbedding 的 memory_item_id 唯一约束正确（一对一关系）

**Verification:**
- 所有 4 个模型可导入，`Base.metadata.tables` 包含对应表名
- `memory_embeddings` 表的 `embedding` 列类型为 `vector(1536)`（通过 migration DDL 验证）

---

- [ ] **Unit 5: 初始迁移、Seed 数据与验证**

**Goal:** 生成 Alembic 初始迁移，创建 seed 脚本，更新 Makefile，端到端验证。

**Requirements:** R1, R3, R4, R9

**Dependencies:** Unit 2, Unit 3, Unit 4

**Files:**
- Create: `apps/api/alembic/versions/001_initial_schema.py`（通过 `alembic revision --autogenerate` 生成）
- Create: `apps/api/scripts/seed.py`（demo user + demo run + demo events）
- Create: `apps/api/scripts/__init__.py`
- Modify: `apps/api/Makefile` 或根 `Makefile`（添加 `db-seed` 目标）
- Test: `apps/api/tests/test_migration_and_seed.py`

**Approach:**
- 运行 `alembic revision --autogenerate -m "initial schema"` 生成初始迁移，检查生成的 DDL 是否正确
- 初始迁移中显式包含 `CREATE EXTENSION IF NOT EXISTS vector`（即使 Docker init.sql 已创建，作为非 Docker 环境的安全保障）
- Seed 脚本：插入 1 个 demo user、1 个 demo run（状态 completed）、2 个 demo events（run.created + run.completed）、1 个 demo task
- Makefile 添加 `db-seed` 目标：`cd $(API_DIR) && $(PYTHON) scripts/seed.py`
- 验证流程：`make infra-up` → `make migrate` → `make db-seed`，然后查询 `agent_runs` 和 `agent_events` 确认数据

**Patterns to follow:**
- Seed 脚本使用 `get_db()` 或直接 `SessionLocal()` 获取会话
- Seed 数据使用固定 UUID（`uuid.UUID(...)`）确保可重复执行（先 DELETE 再 INSERT）

**Test scenarios:**
- Integration: `alembic upgrade head` 成功创建 11 张表
- Integration: `alembic downgrade base` 成功删除所有表
- Integration: `alembic upgrade head` 可重复执行（幂等）
- Happy path: seed 脚本执行后，`users` 表有 1 条记录，`agent_runs` 表有 1 条记录
- Happy path: seed 脚本可重复执行不报错（覆盖写入）
- Happy path: 查询 `SELECT id, status FROM agent_runs` 返回正确数据
- Happy path: 查询 `SELECT id, scope, status FROM memory_items` 返回空（seed 不创建记忆数据）

**Verification:**
- `make infra-up && make migrate && make db-seed` 三条命令全部成功
- `psql` 查询 `information_schema.tables` 确认 11 张表存在
- `psql` 查询 `agent_runs` 和 `agent_events` 确认 seed 数据正确
- `SELECT extname FROM pg_extension WHERE extname = 'vector'` 返回 `vector`

## System-Wide Impact

- **Interaction graph:** P2 的 Run API 将直接读写 `agent_runs`、`agent_events`、`agent_tasks`、`agent_messages`；P3 的 Tool Registry 将写入 `tool_calls`；P8 的 Memory Agent 将读写 `memory_items` 和 `memory_embeddings`。
- **Error propagation:** 数据库连接失败应阻止应用启动（FastAPI lifespan 或 Alembic 迁移时暴露）。
- **State lifecycle risks:** `agent_events` 的 append-only 设计需要应用层遵守——未来实现时不能有 UPDATE/DELETE 操作。
- **API surface parity:** 所有后续阶段的 API 端点将依赖此 schema，表结构变更必须通过 Alembic 迁移管理。
- **Unchanged invariants:** P0 已有的 FastAPI 入口、Docker Compose 配置、Pydantic Settings 不受 P1 影响（仅扩展，不修改核心行为）。

## Risks & Dependencies

| Risk | Mitigation |
|------|------------|
| pgvector Python 包与 psycopg 3 版本兼容性 | 使用 `pgvector>=0.3.0`，已验证与 psycopg 3 兼容 |
| Alembic autogenerate 无法检测 VECTOR 列类型 | 在 env.py 注册自定义 `@renderers.dispatch_for(VECTOR)` 渲染器 |
| UUID 主键在大量数据时索引性能 | PostgreSQL UUID 列默认使用 B-tree 索引，P1 阶段数据量无需担忧 |
| Docker Compose 未启动时迁移失败 | Makefile 中 `make migrate` 前应有 `make infra-up` 的提示或前置检查 |
| pgvector register_vector 在扩展未安装时抛出 ProgrammingError | 应用启动前必须先运行迁移（`make migrate`），开发文档中明确启动顺序：infra-up → migrate → api。register_vector 事件处理器捕获异常并记录清晰的错误提示 |
| 模型文件过多导致 `models/__init__.py` 导入遗漏 | 使用 `__all__` 列表明确导出，Alembic env.py 中显式导入每个模型模块 |

## Documentation / Operational Notes

- P1 完成后需验证 `make infra-up && make migrate && make db-seed` 完整流程
- `apps/api/alembic.ini` 中的 `sqlalchemy.url` 被注释掉是正确行为（由 env.py 动态设置）
- 后续阶段添加新表时，运行 `alembic revision --autogenerate` 即可生成新迁移

## Sources & References

- **Origin document:** [docs/分阶段执行文档.md](docs/分阶段执行文档.md) (Section 3: P1)
- **PRD:** [docs/Study-PRD.md](docs/Study-PRD.md) (Section 3: 数据库模型与表结构设计)
- **P0 Plan:** [docs/plans/2026-05-23-001-feat-p0-monorepo-scaffold-plan.md](docs/plans/2026-05-23-001-feat-p0-monorepo-scaffold-plan.md)
- External: pgvector-python SQLAlchemy integration patterns
- External: SQLAlchemy 2.0 DeclarativeBase + Mapped patterns
- External: Alembic autogenerate with external type renderers
