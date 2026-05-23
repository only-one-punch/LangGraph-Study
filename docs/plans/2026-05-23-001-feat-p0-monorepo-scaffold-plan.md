---
title: "P0: 项目启动与工程规范 — Monorepo 骨架搭建"
type: feat
status: active
date: 2026-05-23
---

# P0: 项目启动与工程规范 — Monorepo 骨架搭建

## Overview

将当前 langgraph-study 学习项目重构为企业级 Monorepo 结构，建立 Agent Team Harness 的工程基础。P0 的目标是：跑通前后端本地启动、建立基础设施骨架、为后续 P1-P12 的功能开发提供标准化的目录和命令。

## Problem Frame

当前项目只有单个 `src/index.ts` LangGraph 学习代码，无 Git、无 Monorepo、无前后端分离、无基础设施。P0 需要从零搭建完整工程骨架，使新开发者可以一键启动所有服务。

## Requirements Trace

- R1. 建立符合 PRD Section 5 定义的 Monorepo 目录结构
- R2. `apps/web` Next.js 项目可启动 (`npm run dev` 成功)
- R3. `apps/api` FastAPI 项目可启动 (`uvicorn app.main:app --reload` 成功)
- R4. Docker Compose 可启动 PostgreSQL (pgvector) 和 Redis
- R5. `.env.example` 覆盖所有必要环境变量
- R6. Makefile 提供标准化开发命令
- R7. README 指导新开发者完成本地启动

## Scope Boundaries

- **不做**: 不实现任何业务逻辑、不写 API 路由、不写数据库模型、不配置 CI/CD
- **不做**: 不配置 ESLint/Prettier/Ruff/Black (留到后续阶段按需添加)
- **保留**: 现有 `Study-PRD.md` 和 `分阶段执行文档.md` 移入 `docs/` 保留作为参考
- **丢弃**: 当前 `src/index.ts` 及其 `node_modules/` 是 TypeScript 学习代码，PRD 明确要求 Python LangGraph，这些将被替换

## Key Technical Decisions

- **Monorepo 管理方式**: 使用 Makefile + Docker Compose，不引入 pnpm workspaces 或 Turborepo 等工具。项目前端和后端语言不同 (TS vs Python)，传统 JS monorepo 工具不适用，Makefile 是跨语言项目的通用方案
- **Python 版本**: 使用 Python 3.11+，与宿主机 Python 3.11.6 对齐
- **Next.js 初始化**: 使用 `create-next-app` 最新版，启用 TypeScript + Tailwind CSS + App Router + src 目录
- **Docker Compose 服务**: P0 仅包含 postgres (pgvector) 和 redis，api/web/worker 服务留到后续阶段
- **现有 TS 学习代码处理**: 在 `.gitignore` 中排除 `node_modules/`，重构后原 TS 依赖不再需要

## Implementation Units

### Unit 依赖关系

```mermaid
graph TB
    U1[Unit 1: Git + 目录骨架] --> U2[Unit 2: FastAPI 初始化]
    U1 --> U3[Unit 3: Next.js 初始化]
    U1 --> U4[Unit 4: Docker Compose]
    U1 --> U5[Unit 5: 环境变量 + gitignore]
    U2 --> U6[Unit 6: Makefile]
    U3 --> U6
    U4 --> U6
    U5 --> U7[Unit 7: README + 文档整理]
    U6 --> U7
```

---

- [ ] **Unit 1: Git 初始化与 Monorepo 目录骨架**

**Goal:** 建立版本控制和完整的目录结构

**Requirements:** R1

**Dependencies:** None

**Files:**
- Create: `apps/web/` (目录)
- Create: `apps/api/` (目录)
- Create: `infra/postgres/` (目录)
- Create: `infra/redis/` (目录)
- Create: `skills/langgraph-project/templates/` (目录)
- Create: `skills/code-review/` (目录)
- Create: `skills/memory-consolidation/` (目录)
- Create: `sandbox/workspaces/.gitkeep`
- Create: `runs/.gitkeep`

**Approach:**
- 在项目根目录执行 `git init`
- 按 PRD Section 5 创建完整目录树
- 用 `.gitkeep` 保持空目录可被 Git 追踪
- 移动 `Study-PRD.md` 和 `分阶段执行文档.md` 到 `docs/`

**Test expectation:** none — 纯目录和 Git 初始化

**Verification:**
- `git status` 显示正确的目录结构
- 所有目录存在且层级正确

---

- [ ] **Unit 2: FastAPI 后端项目初始化**

**Goal:** `apps/api` 可通过 uvicorn 启动，返回 health check 响应

**Requirements:** R3

**Dependencies:** Unit 1

**Files:**
- Create: `apps/api/requirements.txt`
- Create: `apps/api/app/__init__.py`
- Create: `apps/api/app/main.py`
- Create: `apps/api/app/core/__init__.py`
- Create: `apps/api/app/core/config.py`
- Create: `apps/api/app/api/__init__.py`
- Create: `apps/api/app/db/__init__.py`
- Create: `apps/api/app/models/__init__.py`
- Create: `apps/api/app/schemas/__init__.py`
- Create: `apps/api/app/agents/__init__.py`
- Create: `apps/api/app/graph/__init__.py`
- Create: `apps/api/app/tools/__init__.py`
- Create: `apps/api/app/mcp/__init__.py`
- Create: `apps/api/app/memory/__init__.py`
- Create: `apps/api/app/sandbox/__init__.py`
- Create: `apps/api/app/skills/__init__.py`
- Create: `apps/api/app/worker/__init__.py`

**Approach:**
- `requirements.txt` 包含核心依赖：fastapi, uvicorn[standard], pydantic>=2.0, sqlalchemy>=2.0, alembic, celery[redis], redis, langchain-core, langgraph, langchain-openai, python-dotenv, psycopg[binary], mcp, docker
- `app/main.py` 创建 FastAPI 实例，包含 `GET /health` 和 CORS middleware
- `app/core/config.py` 使用 Pydantic Settings 从环境变量加载配置
- 创建 PRD 要求的所有子目录作为 Python 包 (`__init__.py`)，为后续阶段做准备

**Test expectation:** none — P0 只验证启动成功，不要求 pytest 配置

**Verification:**
- `cd apps/api && pip install -r requirements.txt` 成功
- `uvicorn app.main:app --reload` 启动无报错
- `curl http://localhost:8000/health` 返回 `{"status": "ok"}`
- `curl http://localhost:8000/docs` 返回 Swagger UI

---

- [ ] **Unit 3: Next.js 前端项目初始化**

**Goal:** `apps/web` 可通过 npm 启动开发服务器

**Requirements:** R2

**Dependencies:** Unit 1

**Files:**
- Create: `apps/web/` (由 create-next-app 生成)
- Modify: `apps/web/next.config.ts` (如有需要)

**Approach:**
- 使用 `npx create-next-app@latest` 初始化，选项：TypeScript + Tailwind CSS + App Router + src 目录 + 无 src 目录外 import alias
- 项目名使用 `web`
- 初始化后清理默认页面内容，保留最小可运行状态
- 无需额外页面路由 — P6 阶段再实现

**Test expectation:** none — P0 只验证启动成功

**Verification:**
- `cd apps/web && npm run dev` 启动无报错
- `open http://localhost:3000` 显示 Next.js 默认页面

---

- [ ] **Unit 4: Docker Compose 基础设施**

**Goal:** 一键启动 PostgreSQL (pgvector) 和 Redis

**Requirements:** R4

**Dependencies:** Unit 1

**Files:**
- Create: `infra/docker-compose.yml`
- Create: `infra/postgres/init.sql`

**Approach:**
- postgres 服务使用 `pgvector/pgvector:pg16` 镜像，暴露 5432 端口，配置数据卷持久化
- redis 服务使用 `redis:7-alpine` 镜像，暴露 6379 端口
- `init.sql` 执行 `CREATE EXTENSION IF NOT EXISTS vector`，确保 pgvector 可用
- 通过环境变量配置数据库用户名/密码/库名，默认值与 `.env.example` 对齐
- api/web/worker 服务暂不加入 compose (留到 P2 配置 Celery 后再添加)

**Test expectation:** none — 基础设施验证通过手动连接确认

**Verification:**
- `cd infra && docker compose up -d` 成功
- `docker compose exec postgres psql -U postgres -c "SELECT extname FROM pg_extension WHERE extname='vector'"` 返回 `vector`
- `docker compose exec redis redis-cli ping` 返回 `PONG`

---

- [ ] **Unit 5: 环境变量与 .gitignore**

**Goal:** 规范环境变量模板，防止敏感信息泄露

**Requirements:** R5

**Dependencies:** Unit 1

**Files:**
- Create: `.env.example`
- Create: `.gitignore`

**Approach:**

`.env.example` 覆盖以下分类：
- OpenAI: `OPENAI_API_KEY`, `OPENAI_MODEL`
- PostgreSQL: `DATABASE_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`
- Redis: `REDIS_URL`
- LangSmith: `LANGCHAIN_TRACING_V2`, `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT`
- Docker: `DOCKER_HOST` (可选)
- App: `API_HOST`, `API_PORT`, `WEB_PORT`, `LOG_LEVEL`

`.gitignore` 覆盖：
- Python: `__pycache__/`, `*.pyc`, `.venv/`, `*.egg-info/`
- Node: `node_modules/`, `.next/`, `out/`
- 环境: `.env`, `.env.local`
- IDE: `.idea/`, `.vscode/`, `*.swp`
- 项目特定: `sandbox/workspaces/*` (保留 .gitkeep), `runs/*` (保留 .gitkeep)

**Test expectation:** none — 配置文件验证

**Verification:**
- `.env.example` 列出所有必要变量及注释说明
- `.gitignore` 覆盖 Python、Node、环境变量、IDE 文件

---

- [ ] **Unit 6: Makefile 开发命令**

**Goal:** 提供标准化的开发命令入口

**Requirements:** R6

**Dependencies:** Unit 2, Unit 3, Unit 4

**Files:**
- Create: `Makefile`

**Approach:**

Makefile 目标：

| 命令 | 作用 |
|---|---|
| `make dev` | 同时启动 api + web (使用后台进程或推荐 tmux) |
| `make api` | 启动 FastAPI 开发服务器 |
| `make web` | 启动 Next.js 开发服务器 |
| `make worker` | 启动 Celery worker (P0 阶段为占位命令) |
| `make infra-up` | 启动 Docker Compose (postgres + redis) |
| `make infra-down` | 停止 Docker Compose |
| `make migrate` | 执行 Alembic 迁移 (P0 阶段为占位命令) |
| `make test` | 运行全部测试 (P0 阶段为占位命令) |
| `make install` | 安装前后端依赖 |

**Test expectation:** none — Makefile 验证通过手动执行

**Verification:**
- `make api` 能启动 FastAPI
- `make web` 能启动 Next.js
- `make infra-up` 能启动 Docker 服务
- `make install` 能安装前后端依赖

---

- [ ] **Unit 7: README 与文档整理**

**Goal:** 完整的项目入口文档，新开发者可独立完成本地启动

**Requirements:** R7

**Dependencies:** Unit 5, Unit 6

**Files:**
- Create: `README.md`
- Move: `Study-PRD.md` → `docs/Study-PRD.md`
- Move: `分阶段执行文档.md` → `docs/分阶段执行文档.md`

**Approach:**
- README 包含：项目简介、技术栈、前置要求 (Python 3.11+, Node 20+, Docker)、快速开始步骤、目录结构说明、开发命令列表
- 将 PRD 和执行文档移入 `docs/` 保持项目根目录整洁
- 删除根目录下的旧 `src/` 目录和旧 `package.json`/`tsconfig.json`/`package-lock.json`/`node_modules/`

**Test expectation:** none — 文档验证通过人工审阅

**Verification:**
- README 包含完整的快速开始步骤
- 按照 README 步骤可在新环境完成启动

## System-Wide Impact

- **Interaction graph:** 无 — P0 是纯骨架，不涉及运行时交互
- **API surface:** 仅 `GET /health` 健康检查端点
- **Unchanged invariants:** 无已有系统需要保持

## Risks & Dependencies

| Risk | Mitigation |
|---|---|
| 宿主机 Python 版本不匹配 | 使用 Python 3.11.6，如需其他版本可用 pyenv |
| create-next-app 交互式提示 | 使用命令行参数跳过交互 |
| pgvector 镜像拉取慢 | 使用国内镜像或预拉取 |
| 旧 TS 代码误删 | Git 初始化后再删除，可随时恢复 |

## Open Questions

### Deferred to Implementation

- 是否需要 Python 虚拟环境管理 (venv/conda)? — 建议在 Makefile install 中自动创建 `.venv/`
- Next.js 是否需要 src 目录结构? — 建议使用，与 PRD 目录结构一致
- 是否需要 monorepo 级别的 package.json? — 建议不需要，前端和后端各自独立管理依赖
