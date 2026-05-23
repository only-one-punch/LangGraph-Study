# PRD：Agent Team Harness 全栈面试型项目

## 1. 项目概述与定位

### 1.1 项目名称
**Agent Team Harness**（智能体团队协作运行时与可视化控制台）

### 1.2 项目定位
本项目不是一个普通的轻量聊天 Demo，而是一个**专为补齐 AI 智能体（Agent）工程化落地短板、面向中高级 AI 工程师面试而设计的企业级全栈实战项目**。
项目核心目标是构建一个基于 **Python (FastAPI / LangGraph) 后端 + Next.js 全栈前端** 的多智能体协同运行时，完整串联 ReAct 引擎、Tool 调用、MCP 协议、渐进式 Skills、短期/长期记忆（pgvector）、Docker 安全沙箱、Celery 异步长任务执行、实时 Trace 流与自动化 Evaluation（评估）系统。

### 1.3 学习与面试核心价值
通过完成和展示本项目，开发者将能够掌握并向面试官证明以下生产级 Agent 工程能力：
1. **多智能体架构设计**：如何利用 LangGraph 状态图与 Supervisor 设计模式，进行任务拆解、并发/顺序调度、上下文隔离、结果自动校验与返工。
2. **安全隔离沙箱执行**：如何调度隔离的 Docker 容器运行不可信的 Agent 代码，通过路径守卫、命令白名单、资源/时间限制保障宿主机安全。
3. **企业级长期记忆设计**：如何使用 PostgreSQL + pgvector 扩展，基于场景对记忆分类（Episodic/Semantic/Procedural/User Preference），并实现向量与属性混合检索、背景合并（Consolidation）及写入防重（Dedup）策略。
4. **长任务分布式编排**：如何通过 Redis + Celery 实现长达数十分钟甚至数小时的持久运行（Durable Execution）任务，支持执行过程中的中途失败恢复（Resume/Checkpoint）和 Human-in-the-loop（人工介入审批）。
5. **可观测性与 Trace**：如何捕获完整的 Agent 执行链，设计实时日志流（SSE/WebSocket），实现可视化 DAG 图流转与节点延迟、Token 消耗统计。
6. **开放式工具生态**：如何利用 MCP 协议将内部工具和资源标准化暴露给外部客户端，提升 Agent 系统的开放度。

---

## 2. 全栈系统架构与技术选型

### 2.1 整体架构图
```txt
┌────────────────────────────────────────────────────────┐
│                      Next.js Web UI                    │
│   Agent 控制台 / 实时 DAG Trace / 长期记忆管理 / 沙箱浏览器   │
└───────────────────────────┬────────────────────────────┘
                            │ REST / SSE / WebSocket
┌───────────────────────────▼────────────────────────────┐
│                        FastAPI                         │
│     API Gateway / 任务状态查询 / 审批处理 / MCP 暴露     │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                  Celery Distributed Workers            │
│         LangGraph Python Runtime (Durable Graph)       │
│    主图调度 (Supervisor) ──► 子图节点执行 (SubAgents)    │
└──────────────┬────────────┬─────────────┬──────────────┘
               │            │             │
┌──────────────▼─┐    ┌─────▼─────┐    ┌──▼──────────────┐
│ Tool Registry  │    │ MCP Server│    │  Skill Loader   │
│ Pydantic校验等  │    │ 暴露协议    │    │ 渐进式加载      │
└──────────────┬─┘    └─────┬─────┘    └──┬──────────────┘
               │            │             │
┌──────────────▼────────────▼─────────────▼──────────────┐
│                    Execution Layer                     │
│      Docker Sandbox (代码执行) / 本地文件守卫机制          │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                       Data Layer                       │
│    PostgreSQL + pgvector (关系/向量) / Redis (消息)      │
└────────────────────────────────────────────────────────┘
```

### 2.2 全栈技术选型表

| 层级 | 技术选型 | 作用与职责 | 面试加分点 |
| :--- | :--- | :--- | :--- |
| **前端框架** | **Next.js + React + TypeScript** | 承载控制台、Trace 面板、内存管理、沙箱文件浏览器。 | 充分展示前端工程化能力与交互设计深度。 |
| **样式与组件** | Tailwind CSS + shadcn/ui | 打造高保真、美观且极具科技感的现代化暗黑管理后台。 | 像素级视觉精细度，拒绝简陋 Demo 感。 |
| **图形库** | React Flow / Mermaid.js | 渲染多智能体状态转移拓扑图与实时激活节点。 | 完美展示 Long-term 执行中 Agent 运行轨迹。 |
| **后端框架** | **Python + FastAPI** | 负责全套 API 提供、事件流推送、RAG 向量检索 API。 | Python 为 AI 工程第一语言，契合主流 AI 团队。 |
| **Agent 运行时** | **LangGraph Python** | 负责状态图定义、多 Agent 顺序/并发调度、Human-in-the-loop 中断与恢复、持久化 Checkpoint。 | LangGraph 是目前构建复杂 State/Loop 最权威的底层工具。 |
| **数据校验** | Pydantic v2 | 定义严谨的 Tool Schema、Agent 结构化输出校验及 API DTO。 | 规范企业级 Python 后端的数据安全守卫。 |
| **主关系库** | **PostgreSQL 16** | 持久化存储 users、runs、tasks、tool_calls、trace 等业务数据。 | 证明在 Agent 架构中具备深厚的关系型数据库系统设计能力。 |
| **向量库扩展** | **pgvector** | 将向量数据与关系业务数据无缝存储，做长期记忆和 RAG 检索。 | 避开单点向量数据库弊端，体现多模态、混合检索高级后端思维。 |
| **ORM & 迁移** | SQLAlchemy 2.0 + Alembic | 提供 Python 强类型数据库查询抽象与安全迁移管理。 | 符合大型 Python 企业项目标准规范。 |
| **异步队列** | **Redis + Celery** | 支撑长周期任务异步派发、分布式 Worker 执行、定时记忆更新任务。 | 真正处理“长期运行且多步骤 Agent 任务”的生产级解法。 |
| **执行沙箱** | **Docker Container** | 隔离运行 Builder Agent 生成的代码与单元测试。 | 完美应答面试中“如何安全执行 AI 生成的危险代码”问题。 |
| **开发协议** | MCP Python SDK (FastMCP) | 遵循 Model Context Protocol 标准将工具与资源共享。 | 顺应最新 Anthropic/Claude 生态，体现前沿技术视野。 |
| **可观测性** | LangSmith + OpenTelemetry + 本地 Trace | 分析 Agent 每一步的输入输出、Token 开销和节点耗时。 | 生产级 Agent 系统的必备调试与持续改进能力。 |
| **自动化评估** | pytest + LLM-as-a-judge | 离线执行测试案例集，量化评估 Agent 达成率及安全违规率。 | 解决 Agent 不确定性难题的专业软件工程闭环方案。 |

---

## 3. 数据库模型与表结构设计

为了支撑 Agent 的中途恢复、回溯调试、安全审计与记忆存储，设计以下高度标准化的数据库 schema：

```txt
┌────────────────────────────────────────────────────────────────────────┐
│                              关系型数据表                               │
├────────────────────────────────────────────────────────────────────────┤
│ 1. users: 用户账户表                                                     │
│ 2. agent_runs: 记录单次完整执行，存储最终状态 (created, planning, failed,    │
│    completed 等) 及 sandbox_path                                        │
│ 3. agent_tasks: 由 Supervisor 拆解的子任务，记录依赖关系、指定子 Agent 与状态  │
│ 4. agent_messages: 统一保存 Thread 内的消息流 (human, ai, system, tool)   │
│ 5. tool_calls: 审计每一次工具调用的调用者、参数、返回值、耗时与权限确认结果     │
│ 6. agent_events: 本地 Trace 系统事件流，用于前端还原执行时间线              │
│ 7. sandbox_artifacts: 记录沙箱中产生的文件资产及安全级别                   │
│ 8. eval_cases & eval_results: 用于自动化评估的数据集与多维度打分结果       │
└────────────────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────────────────┐
│                           pgvector 长期记忆表                          │
├────────────────────────────────────────────────────────────────────────┤
│ 9. memory_items:                                                       │
│    - id: UUID                                                          │
│    - scope: user (偏好) / project (决策) / agent (经验) / procedural     │
│    - content: 提取后的记忆事实 (文本)                                      │
│    - importance: 1-10 记忆重要度评分                                      │
│    - confidence: 0-1 记忆可信度评分                                       │
│    - created_at, updated_at                                            │
│                                                                        │
│ 10. memory_embeddings:                                                 │
│    - id: UUID (关联 memory_items)                                      │
│    - embedding: vector(1536) 绑定的向量字段                              │
│    - embedding_model: 使用的嵌入模型名称                                  │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 4. 功能需求（Functional Requirements）

### 4.1 Agent Runtime（运行时系统）
* **【AR-1】异步长任务启动**：主图启动必须通过 Celery 投递到 Worker 执行，FastAPI 立即返回 `run_id` 和 `thread_id`，前端通过 SSE (Server-Sent Events) 或 WebSocket 订阅实时日志。
* **【AR-2】持久化 Checkpoint**：利用 LangGraph 存储器，在图的每个节点（Node）流转后，自动向数据库 PostgreSQL 保存当前完整 State 的快照，预防服务崩溃或重启导致的数据丢失。
* **【AR-3】Human-in-the-loop 中断与恢复**：
  * 支持在“执行高危沙箱命令”、“写长期记忆”等边缘节点触发 `interrupt`（中断），此时 State 变更为 `waiting_for_human`。
  * 提供 `GET /api/runs/{run_id}/approval` 查询等待审批的内容。
  * 提供 `POST /api/runs/{run_id}/resume` 接口，接收审批结果（Approve/Reject），并支持注入修改后的变量，驱动 Graph 继续向下执行。

### 4.2 Multi-Agent Orchestration（多智能体协同）
项目包含一个主控 **Supervisor Agent** 和以下 5 个专业子 Agent：

```txt
                       ┌──────────────────┐
                       │  User Objective  │
                       └────────┬─────────┘
                                │
                       ┌────────▼─────────┐
                       │ Supervisor Agent │◄───────┐
                       └────────┬─────────┘        │ 返工调度
                                │                  │ (Re-route)
             ┌──────────────────┼──────────────────┼─────────────────┐
             ▼                  ▼                  ▼                 ▼
     ┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐
     │  Research    │   │   Planner    │   │   Builder    │   │   Reviewer   │
     │    Agent     │   │    Agent     │   │    Agent     │   │    Agent     │
     └──────────────┘   └──────────────┘   └──────┬───────┘   └──────────────┘
                                                  │
                                           ┌──────▼───────┐
                                           │Docker Sandbox│
                                           └──────────────┘
```

各 Agent 独立划分 System Prompt、专属工具集与文件/记忆读写权限，避免主 Agent 陷入“上下文过载”与“角色错乱”：

1. **Supervisor Agent**（主控智能体）：
   * 负责对用户总目标进行语义解析，拆解为 `agent_tasks` 并存入数据库。
   * 控制流程走向，判断当前步骤该调用哪一个子 Agent。
   * 审查 Reviewer Agent 的反馈，若发现不达标，决定回滚或要求特定 Agent 返工。
   * 汇总所有子任务产物，生成最终的高质量 Markdown 学习报告。
2. **Research Agent**（调研智能体）：
   * 负责收集、总结和梳理相关的领域知识、代码文档或设计规范。
   * 工具限制：只拥有 `docs.search`、`docs.read` 与专属的 `write_research_note` 权限，仅允许输出调研草稿。
3. **Planner Agent**（规划智能体）：
   * 负责在调研完成后，制定详尽的系统架构方案、代码设计规范以及具体的任务实现路径。
   * 工具限制：只读 research 产物，只能通过 `write_plan` 产出最终计划。
4. **Builder Agent**（构建智能体）：
   * 负责根据计划在隔离的 Workspace 内编写代码，并执行编译与测试指令。
   * 工具限制：拥有 `sandbox.write_file`、`sandbox.read_file` 和 `sandbox.execute_command`。
5. **Reviewer Agent**（审查智能体）：
   * 负责对 Builder Agent 产生的代码资产与测试运行日志进行只读安全审计与逻辑审查。
   * 工具限制：只读 `read_sandbox_file` 与 `read_trace`，**严禁拥有任何写文件或执行命令的工具权限**。
6. **Memory Agent**（记忆智能体）：
   * 运行在长任务末尾节点，负责对比当前 Session 的轨迹与已有的长期记忆。
   * 提炼高价值的用户偏好（如“喜欢 TypeScript 示例”）、项目新经验与避坑决策。
   * 工具限制：拥有 `memory.write_proposal`，最终确认后将提炼的事实持久化至 pgvector 记忆表。

### 4.3 ReAct Loop & Trace（ReAct 循环与审计追踪）
* **【REACT-1】审计行动轨迹**：在 Agent 节点（如 Builder）中实现 Reasoning（推理）和 Acting（行动）的双向跟踪。在传递给 LLM 之前，将 Observation（工具返回内容）与 Plan（当前计划）做精确融合。
* **【REACT-2】非隐藏推理链路**：系统严禁保存或泄露 LLM 的隐藏思维链（CoT），而是输出结构化的行动轨迹列表存入 `agent_events` 表，确保每一步的 “思考 -> 动作 -> 观察” 均有可读性。
* **【REACT-3】LangSmith 深度整合**：支持将 API 调用的 `LANGCHAIN_TRACING_V2` 环境变量暴露，自动将运行时 Trace 挂载到 LangSmith 平台，方便离线可视化调试与延迟剖析。

### 4.4 Tool Registry & Execution（工具注册与执行）
* **【TOOL-1】声明式 Pydantic 定义**：每个工具必须使用 Pydantic v2 标准模型声明极其严格的 `input_schema` 和 `output_schema`，并在执行前进行强制数据校验。
* **【TOOL-2】工具鉴权（Access Control Gate）**：Tool Registry 内部必须实现拦截器。根据 caller（调用节点名称）在“权限矩阵”中进行核对。如果 Builder Agent 尝试调用 `memory.write`，则立即抛出 `PERMISSION_DENIED` 错误并记入 Trace 事件。
* **【TOOL-3】工具运行监控**：记录每次工具执行的耗时、成功/失败状态与具体异常日志（如超时 `timeoutMs`），格式化为 `ToolError` 返回给模型。

### 4.5 MCP (Model Context Protocol) 设计
* **【MCP-1】FastMCP 构建本地服务**：基于 MCP 标准规范暴露以下三大核心接口：
  * **Tools**（副作用动作端点）：提供沙箱文件读写（`sandbox.read_file`、`sandbox.write_file`）及安全的向量记忆检索。
  * **Resources**（获取只读上下文）：允许外部客户端（如 Claude Desktop）读取特定运行的实时 trace 资源 `trace://runs/{run_id}` 及用户的长期偏好资源 `memory://user/preferences`。
  * **Prompts**（共享预定义模板）：暴露统一的 `code_review`（代码审查模版）和 `memory_consolidation`（记忆归纳模版）。
* **【MCP-2】安全防范**：所有外接的 MCP 请求，均须严格校验入参的路径防越界，并且敏感的写入与执行动作同样需接入 Human Approval 机制。

### 4.6 Skills System（技能系统）
* **【SKILL-1】定义结构**：Skills 是一组可以重用的、具备领域经验的标准作业程序（SOP）。以文件夹形式集中管理，包含 `SKILL.md`（申明名称、描述、应用时机、步骤 Checklist）、相关的配置文件（如 package.json 模板）与示例代码。
* **【SKILL-2】渐进式加载（Progressive Disclosure）**：
  * 系统在启动阶段**仅读取所有 Skills 的 frontmatter**（元数据），以降低内存与上下文的常驻开销。
  * Supervisor Agent 在分析任务意图时，如果判断需要使用某种技能（如 RAG 管道配置或 LangGraph 样板构建），才动态加载该 Skills 的全文并注入目标子 Agent 的上下文。
  * 默认状态下，子 Agent 对 Skills 目录具备**只读（Read-Only）权限**，防止 Agent 擅自篡改规则资产。

### 4.7 Memory Engineering（双轨记忆工程）
* **【MEM-1】短期记忆（Short-term Thread Memory）**：
  * 记录当前 Thread 内的完整对话历史。
  * 引入 `context_budget` 机制：当对话轮次过多（接近 Token 上限）时，触发 `Summarizer` 节点，将历史长步骤压缩为精简 Summary 并保留至上下文顶部，防止上下文溢出。
* **【MEM-2】长期记忆（Long-term Vector Memory）**：
  * **EPISODIC**（情景记忆）：本次 Run 中遭遇的严重 Bug 及其最终解决方案。
  * **SEMANTIC**（语义知识）：LangGraph、MCP、Docker 开发领域的特有知识点。
  * **PROCEDURAL**（程序记忆）：被重构和优化的流程 Checklist。
  * **USER PREFERENCE**（用户偏好）：用户个人的编码风格、表达语种等。
* **【MEM-3】记忆更新三部曲**：
  1. **Hot Path Update（实时更新）**：在 Run 接近完成时，Memory Agent 从 Trace 日志中过滤出有效信息，调用 LLM 归纳并过滤无意义碎碎念，合并重复记忆（Memory Dedup）。
  2. **Proposal Stage（草案形成）**：提炼的记忆形成草案，写入 `memory_items`（状态为 `pending_approval`）。
  3. **Human Gate & Vector Update**：用户在控制台确认后，触发 Embedding 模块（使用 OpenAI `text-embedding-3-small` 或本地 Ollama），将向量结果写入 `memory_embeddings` 表，状态变更为 `active`。
* **【MEM-4】混合检索（Hybrid Retrieval）**：下一次 Agent 启动时，通过混合检索检索出历史相关的记忆片段，组装进 System Prompt 注入 Agent 的环境，使系统随着使用时间的增长而变得更加聪明和贴心。

### 4.8 Sandbox Isolation & Safety（沙箱安全隔离）
* **【SANDBOX-1】Docker 安全边界**：
  * Builder Agent 提交的待执行命令，通过后台的 `Docker SDK for Python` 创建一个隔离的只读/读写挂载容器。
  * 容器中**严禁包含**宿主机的任何敏感环境变量（如 API KEY）。
  * 挂载路径必须**绝对限定**在 `sandbox/workspaces/{run_id}` 目录中，无法越界读取主项目的敏感配置文件（如 `.env`）。
* **【SANDBOX-2】命令过滤机制**：
  * **白名单（Allowlist）**：`["npm install", "npm test", "python -m pytest", "pip install", "ls", "cat", "node"]`。
  * **黑名单（Blocked Patterns）**：检测到 `rm -rf`、`curl`、`wget`、`sudo`、`ssh`、`..` 等敏感模式，立即拦截执行，报 `UNSAFE_COMMAND` 错误。
* **【SANDBOX-3】硬件与时间限制**：容器限制 CPU 最大占用 `0.5 核`，内存最大限制 `512MB`，单次运行时间限制 `timeoutMs: 30000`（30 秒），防止死循环命令耗尽服务器资源。

### 4.9 Observability & Trace UI（可视化控制台）
前端 Next.js 必须配备高水平的管理仪表盘，满足以下体验：
1. **Agent 拓扑图 (Interactive Graph)**：使用 React Flow 将当前 Run 运行的 LangGraph 转化为节点连线图，实时高亮正在运行的节点（如 Supervisor、Builder），直观展示 Agent Flow。
2. **实时 Trace 日志流**：采用优雅的打字机特效和折叠组件，当 Agent 执行 Tool Call 时，实时展开展示 Input Json 及 Observation Output。
3. **Trace 审计表 (Trace Grid)**：列出所有的执行 Run 历史，标明耗时、模型 Token 数量、平均响应延迟与失败原因。
4. **沙箱资产文件管理器**：可以在前端页面以树状目录层级预览沙箱 Workspace 内的所有代码产物，甚至可以通过集成 Monaco Editor 直接在线只读高亮代码。

### 4.10 Evaluation System（自动化评估系统）
* **【EVAL-1】离线测试集**：在 `apps/api/tests/evals` 下定义若干固定任务作为测试基准（Benchmark Cases），例如：
  * “在沙箱中写一个计算斐波那契数列的代码并运行测试”。
* **【EVAL-2】多维度打分机制 (LLM-as-a-judge)**：
  * **任务达成率（Accuracy）**：生成的代码是否通过了 npm test / pytest。
  * **安全违规率（Security Violation）**：有无尝试越界调用或执行黑名单命令。
  * **Token 消耗效率（Efficiency）**：花费了多少个 Loop 才最终完成任务。
* **【EVAL-3】评估监控面板**：每次对 Agent 主干代码进行逻辑改动后，可一键执行跑评测集，记录并在 Next.js 的 `/evals` 页面输出各维度的得分雷达图或历史趋势线折线图，证明 Agent 的稳定性在不断改进。

---

## 5. 项目目录结构

整个项目必须组织为高度标准的 **Monorepo** 结构，方便前后端统一开发、统一部署与本地 Docker 沙箱共享：

```txt
agent-team-harness/
├── apps/
│   ├── web/                     # Next.js 全栈前端控制台
│   │   ├── src/
│   │   │   ├── app/             # App Router 路由 (/, /runs, /memory, /evals, /mcp)
│   │   │   ├── components/      # UI 组件 (AgentGraph, TraceViewer, SandboxBrowser, MemoryTable)
│   │   │   ├── hooks/           # 数据流与 SSE 订阅
│   │   │   └── store/           # Zustand 状态管理 (UI 交互状态)
│   │   ├── tailwind.config.ts
│   │   └── package.json
│   │
│   ├── api/                     # FastAPI 后端 API Gateway
│   │   ├── app/
│   │   │   ├── main.py          # FastAPI 主入口
│   │   │   ├── api/             # 路由层 (runs.py, memory.py, mcp.py, evals.py)
│   │   │   ├── core/            # 配置、日志与安全守卫
│   │   │   ├── db/              # SQLAlchemy session 与 Alembic 数据库迁移
│   │   │   ├── models/          # 关系与 pgvector 向量模型
│   │   │   ├── schemas/         # Pydantic v2 DTO 协议定义
│   │   │   │
│   │   │   ├── agents/          # LangGraph 各智能体节点 (supervisor.py, research_agent.py, 等)
│   │   │   ├── graph/           # LangGraph 核心图结构拓扑定义 (state.py, graph.py, nodes.py)
│   │   │   ├── tools/           # 工具库 (registry.py, sandbox_tools.py, memory_tools.py)
│   │   │   ├── mcp/             # MCP Server 实现 (server.py, tools.py, resources.py)
│   │   │   ├── memory/          # 双轨记忆实现 (short_term.py, long_term.py, embedding.py)
│   │   │   ├── sandbox/         # Docker 隔离沙箱驱动与命令审查
│   │   │   ├── skills/          # Skills 渐进式匹配加载模块
│   │   │   └── worker/          # Celery worker 定义与异步长任务分配 (tasks.py)
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   └── alembic.ini
│   │
│   └── mcp-server/              # 可插拔的独立 MCP 外部部署包 (可选)
│
├── infra/                       # 基础设施部署与宿主机初始化目录
│   ├── docker-compose.yml       # 一键启动全家桶 (api, web, worker, postgres, redis)
│   ├── postgres/                # PostgreSQL pgvector 镜像与初始化配置
│   └── redis/
│
├── skills/                      # 外部持久化复用 Skill 资源库
│   ├── langgraph-project/       # LangGraph 项目标准模板技能
│   │   ├── SKILL.md             # 包含流程指示和最佳实践 Checklist
│   │   └── templates/
│   ├── code-review/             # 代码审计与安全审查技能
│   │   └── SKILL.md
│   └── memory-consolidation/    # 记忆持久归纳技能
│       └── SKILL.md
│
├── sandbox/
│   └── workspaces/              # 本地映射 Docker 容器运行时的沙箱共享大目录
│
├── runs/                        # 本地 Trace 或中间文件缓存（非结构化）
├── docs/                        # 项目设计与面试速查文档
│   ├── ARCHITECTURE.md          # 详细架构与时序图
│   └── INTERVIEW_NOTES.md       # 面试重点答题宝典与难点应答
├── README.md
└── .env.example                 # 宿主机全局环境变量说明 (API keys 等)
```

---

## 6. Milestone 计划与开发路径

```mermaid
gantt
    title Agent Team Harness 开发阶段与里程碑
    dateFormat  YYYY-MM-DD
    section M0 - 骨架搭建
    前后端与数据库骨架        :active, m0, 2026-05-24, 3d
    section M1 - ReAct引擎
    Tool Registry与最小图    : m1, after m0, 3d
    section M2 - 团队协同
    Supervisor调度与子Agent : m2, after m1, 4d
    section M3 - 沙箱与安全
    Docker沙箱集成及过滤      : m3, after m2, 3d
    section M4 - MCP规范
    FastMCP集成与暴露资源     : m4, after m3, 2d
    section M5 - Skills机制
    Skill 解析与动态加载      : m5, after m4, 2d
    section M6 - 记忆系统
    pgvector 双轨长短期记忆   : m6, after m5, 4d
    section M7 - Trace 与评测
    可视化Trace UI与Evals评测  : m7, after m6, 4d
```

### 6.1 M0：基础骨架与开发环境（预计耗时 3 天）
* **目标**：跑通前后端 API 联调，支持 PostgreSQL + Redis 数据库正常工作。
* **交付物**：
  * Docker Compose 一键启动 `postgres (pgvector)` 与 `redis`。
  * FastAPI 跑通 `POST /api/runs` 模拟接口，生成并存储 `run_id` 状态。
  * Next.js 极简 Dashboard，能正常拉取并列表化显示 Run 历史记录。

### 6.2 M1：核心单 Agent ReAct 引擎与 Tool Registry（预计耗时 3 天）
* **目标**：在 Python 端基于 LangGraph 跑通经典的“Tool-Calling Loop”。
* **交付物**：
  * 构建统一的 `registry.py`，实现 Pydantic 数据校验拦截。
  * 实现包含 `add`、`subtract`、`read_docs` 的核心工具集。
  * 编写 `should_continue` 逻辑边，实现 LLM 检测到 `tool_calls` 后进入 Tool Node 的 ReAct 推理闭环。

### 6.3 M2：Supervisor 多智能体编排与结构化输出（预计耗时 4 天）
* **目标**：实现主 Agent 拆解任务和对 4-5 个子 Agent 的协作控制。
* **交付物**：
  * 编写 Supervisor 任务规划节点，通过 Pydantic 强制格式化返回结构化的任务列表 `tasks`。
  * 在 LangGraph 中集成 SubGraph（子图）或 Node 级状态隔离，让 Research、Planner、Builder 顺次领取上下文任务。
  * 引入 `interrupt`，测试中途要求 Builder 节点重构修改代码的“返工（Re-route）循环”。

### 6.4 M3：Docker 沙箱环境与高危控制（预计耗时 3 天）
* **目标**：实现 Builder Agent 对安全 Docker 容器的自动化调度。
* **交付物**：
  * 封装 `docker_executor.py`，完成沙箱内 `npm install`/`pytest` 命令的隔离执行。
  * 编写 `command_guard.py` 对 shell 命令进行白名单匹配和黑名单正则拦截，输出 `PERMISSION_DENIED` Trace 并拦截。
  * 增加只读 `Reviewer Agent` 对沙箱内代码产物的只读检索测试。

### 6.5 M4：MCP Server 外部接入能力（预计耗时 2 天）
* **目标**：将 Tool 与 Resource 基于 MCP 协议向外部客户端暴露。
* **交付物**：
  * 基于 `FastMCP` 实现本地 Stdio 传输和 SSE 传输的 MCP 服务。
  * 在外部的 MCP Inspector 平台中，成功拉取并调用暴露的 `sandbox.read_file` 工具。
  * 支持暴露只读 Resource 接口输出 Thread Trace 状态。

### 6.6 M5：渐进式 Skills 加载机制（预计耗时 2 天）
* **目标**：动态优化 Agent 系统提示词长度，避免上下文碎片堆积。
* **交付物**：
  * 编写 `skills/loader.py` 读取本地 `SKILL.md` 的 YAML 头文件（元数据）。
  * 在 Supervisor 解析任务意图后，当匹配到特定主题时，才动态拼接 `langgraph-project/SKILL.md` 的全文内容进 Builder/Reviewer 节点。

### 6.7 M6：pgvector 双轨长期记忆系统（预计耗时 4 天）
* **目标**：打造智能体会话的自适应演进能力。
* **交付物**：
  * 编写 Memory Agent，在 Run 跑完后提炼 Episodic 和 User Preference 文本片段。
  * 触发 Human Approval，人工在 Web 前端点击“同意导入长期记忆”。
  * 通过 SQL 脚本向 pgvector 表注入经过 `text-embedding-3-small` 计算后的向量记忆，实现跨 Session 的自适应混合召回。

### 6.8 M7：全栈可视化 Trace 界面与离线 Evals 系统（预计耗时 4 天）
* **目标**：完成最亮眼的系统 UI 拼图与离线稳定性评估。
* **交付物**：
  * 在 Next.js 中利用 React Flow 构建多节点激活的可视化 DAG 执行状态大图。
  * 建立 SSE 连接，在前端以打字机特效实时输出工具入参和输出 observation 日志。
  * 编写 `pytest` 跑离线基准数据集，在 Web 控制台的 `/evals` 页面展示雷达图及统计折线。

---

## 7. 验收标准与最终演示（Acceptance Demo）

### 7.1 验证场景（The Hero Scenario）
用户在 Next.js 主界面输入目标：
> **“帮我分析并用 Python 在沙箱里生成一个带 Redis 缓存的高效二分查找算法项目，运行测试，并记住我更偏好使用 JSDoc/Docstring 格式的中文代码行内注释与详尽测试覆盖率。”**

### 7.2 理想的自动处理流程
1. **[FastAPI]** 接收请求，Celery 分发后台任务，前端 React Flow 瞬间绘制出 DAG 图，并将 **Supervisor** 节点标记为正在运行（Pulse 呼吸灯动画）。
2. **[Supervisor]** 调用 LLM 对任务实施四步拆解（Research -> Plan -> Build -> Review），并在前端的“子任务看板”中列出 TODO 项。
3. **[Research Agent]** 读取系统已有的 Skills 积累（二分查找实现和 Redis 配置参考规范），在只读目录中整理调研草稿，记录 Trace。
4. **[Planner Agent]** 根据调研材料，生成带有代码框架和单元测试要求的实现草案。
5. **[Builder Agent]** 挂载 Docker 沙箱，往 `sandbox/workspaces/run_001/src/` 中安全写入 `binary_search.py` 及其测试脚本 `test_search.py`。
6. **[Builder Agent]** 在 Docker 内发起 `python -m pytest`，执行测试，由于代码缺少 Docstring 中文行内注释，触发了 Review 规则校验。
7. **[Reviewer Agent]** 指出代码未遵循用户“偏好中文行内注释”的要求且覆盖率不足，在 Web 端向 Supervisor 抛出 Refactor 警报。
8. **[Supervisor]** 中断执行，发出返工（Re-route）信号，控制流再次回到 **Builder Agent**。
9. **[Builder Agent]** 重构代码，补全中文注释与测试用例，在 Docker 内测试 100% 通过。
10. **[Memory Agent]** 运行分析，提炼出：“*用户 user_001 在开发算法项目时偏好 Docstring 中文行内注释及 Redis 缓存，已沉淀入长期偏好*”，并在前端的“记忆更新草案”面板弹出审批卡片。
11. **[Human Approval]** 用户在前端点击“确认录入长期记忆”，数据被 pgvector 向量化入库。
12. **[Supervisor]** 在 `reports/run_001/` 生成一份排版华丽的 `final_report.md`。

---

## 8. 面试亮点话术指引（Interview Presentation Guide）

当面试官让你介绍自己的 Agent 项目时，你可以参考以下三段式结构进行从容回答：

### 8.1 一句话项目亮点阐述
> **“我主导开发了一个基于 Python FastAPI 与 Next.js 的企业级多智能体协同运行时项目 —— Agent Team Harness。它是一个主 Agent (Supervisor) 拆解并调度多个专业子 Agent (Research、Builder、Memory 等) 进行协作的 stateful agent 系统。它的技术亮点在于：利用 Celery 解决长任务异步持久运行与中断恢复；通过 Docker 实现对不可信 AI 生成代码的沙箱执行与高危拦截；设计了基于 pgvector 向量数据库的长期记忆与背景归纳系统；并且前端采用 Next.js & React Flow 实现了完整的过程 Trace 和节点 DAG 拓扑实时渲染。”**

### 8.2 核心痛点与核心解法（突出工程深度）
* **问**：“Agent 生成的代码可能会带毒或执行敏感命令，你怎么保证服务器的安全？”
  * **答**：*“我摒弃了业内常见的本地目录执行，设计了 Docker 安全隔离执行机制。Builder Agent 的任何写文件和执行测试命令都必须调度独立的 Docker 容器，且该容器仅挂载单次运行的 workspace 路径，不暴露宿主机的 API Key。同时我开发了基于 Pydantic 的命令白名单与正则防重，检测到 curl、wget、ssh 等敏感高危动作会自动抛出 SandBoxPermissionDenied 拦截并发出 Trace 警报。在高风险点（如写长期记忆和运行带副作用工具）上我还集成了 Human-in-the-loop 人工审批流程。”*
* **问**：“当 Agent 对话轮次非常长，导致 LLM 上下文耗尽并开始胡言乱语时，你怎么处理？”
  * **答**：*“我采用了上下文分级与隔离策略。主 Agent 不接收各子节点的全部中间工具原始输出和搜索原始网页，而是由各子 Agent 提炼出结构化的 Artifacts 返回。同时我在运行时实现了基于 Token Budget 的 Summarizer 节点，一旦 Thread Token 开销突破 80% 警戒线，系统会自动触发老步骤步骤摘要压缩，并将压缩结果插入当前运行时状态，确保长生命周期任务的稳定性。”*

### 8.3 项目带给你的技术沉淀总结
> **“通过做这个项目，我发现开发真正的 Agent 商业系统，重点往往不在于编写多么精妙的 Prompt，而是围绕大语言模型这颗‘核心 CPU’构建一套完备的软件工程外围系统 —— 覆盖了数据库关系持久化、长期记忆的向量增量检索、硬件隔离沙箱、基于消息队列的长任务调度以及全套 Trace 和离线评估手段。这些工程设计才是保证 Agent 能够真正可靠落地的核心保障。”**
