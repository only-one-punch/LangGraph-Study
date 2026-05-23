# Agent Team Harness

企业级多智能体协同运行时与可视化控制台。基于 Python (FastAPI / LangGraph) 后端 + Next.js 全栈前端构建。

## 技术栈

| 层级 | 技术 |
|---|---|
| 前端 | Next.js + React + TypeScript + Tailwind CSS |
| 后端 | Python + FastAPI + Pydantic v2 |
| Agent 运行时 | LangGraph Python |
| 数据库 | PostgreSQL 16 + pgvector |
| 异步队列 | Redis + Celery |
| 沙箱 | Docker Container |
| ORM | SQLAlchemy 2.0 + Alembic |

## 前置要求

- Python 3.11+
- Node.js 20+
- Docker & Docker Compose
- Make

## 快速开始

### 1. 克隆项目并安装依赖

```bash
git clone <repo-url>
cd agent-team-harness
make install
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填入你的 OpenAI API Key 等配置
```

### 3. 启动基础设施

```bash
make infra-up
```

### 4. 启动开发服务器

```bash
# 分别启动（推荐，方便查看日志）
make api    # FastAPI: http://localhost:8000
make web    # Next.js: http://localhost:3000
```

## 开发命令

| 命令 | 作用 |
|---|---|
| `make install` | 安装前后端依赖 |
| `make api` | 启动 FastAPI 开发服务器 |
| `make web` | 启动 Next.js 开发服务器 |
| `make worker` | 启动 Celery Worker |
| `make infra-up` | 启动 PostgreSQL + Redis |
| `make infra-down` | 停止基础设施 |
| `make migrate` | 执行数据库迁移 |
| `make test` | 运行测试 |
| `make dev` | 一键启动所有服务 |

## 项目结构

```
agent-team-harness/
├── apps/
│   ├── web/              # Next.js 前端控制台
│   └── api/              # FastAPI 后端
│       └── app/
│           ├── api/       # API 路由
│           ├── core/      # 配置与安全
│           ├── db/        # 数据库连接
│           ├── models/    # SQLAlchemy 模型
│           ├── schemas/   # Pydantic DTO
│           ├── agents/    # LangGraph Agent 节点
│           ├── graph/     # LangGraph 图定义
│           ├── tools/     # 工具注册
│           ├── mcp/       # MCP Server
│           ├── memory/    # 记忆系统
│           ├── sandbox/   # Docker 沙箱
│           ├── skills/    # Skills 加载
│           └── worker/    # Celery Worker
├── infra/
│   ├── docker-compose.yml
│   └── postgres/
├── skills/               # 可复用 Skill 资源
├── sandbox/workspaces/   # Docker 沙箱挂载目录
├── docs/                 # 项目文档
├── Makefile
└── .env.example
```

## 访问地址

- 前端控制台: http://localhost:3000
- API 文档: http://localhost:8000/docs
- API 健康检查: http://localhost:8000/health
