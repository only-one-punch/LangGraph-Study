---
title: "feat: P6 Next.js 可视化控制台 + P11 Evaluation System"
type: feat
status: active
date: 2026-05-26
---

# P6 Next.js 可视化控制台 + P11 Evaluation System 合并计划

## Overview

将后端 Agent 执行过程转化为可展示的面试级产品界面（P6），同时建立自动化评估系统衡量 Agent 成功率、安全性、成本和质量（P11）。P11 的 `/evals` 页面本身是 Next.js 控制台的一部分，P6 先搭前端框架和组件体系，P11 直接复用组件添加评测专用页面和后端 API。

## Problem Frame

当前 P0-P5 已实现完整的后端链路（FastAPI + Celery + LangGraph Supervisor + Docker Sandbox），但前端仅有两个基础页面（`/runs` 列表和 `/runs/[id]` 详情），缺乏：

1. **专业控制台布局**：无侧边栏导航、无统一布局框架，页面间跳转体验割裂
2. **Agent DAG 可视化**：无法直观看到 Supervisor → Research → Planner → Builder → Reviewer 的执行拓扑
3. **实时交互反馈**：SSE 事件仅以文本日志展示，无节点高亮、无呼吸灯动画
4. **沙箱文件浏览**：无法查看 Builder 在 Docker Sandbox 中生成的代码文件
5. **代码查看器**：无法以语法高亮方式查看沙箱中的代码产物
6. **评估体系**：无法量化 Agent 的成功率、安全性和质量趋势

## Requirements Trace

- R1. 实现 `/runs` Dashboard 页面，展示所有 Run 状态、耗时、任务数、错误原因
- R2. 实现 `/runs/[id]` Run Detail 页面，展示目标、状态、当前节点
- R3. 实现 React Flow Agent Graph，展示 Supervisor/SubAgents DAG 拓扑，SSE 实时高亮活跃节点
- R4. 实现 `/runs/[id]/trace` Trace Viewer，展示 agent_events 时间线
- R5. 实现 `/runs/[id]/sandbox` Sandbox Browser，展示 workspace 文件树 + Monaco 代码查看器
- R6. 实现 `/memory` 页面，展示记忆条目列表（P8 前以占位页面呈现）
- R7. 实现 `/tools` 页面，展示已注册工具列表和权限矩阵
- R8. 实现 `/evals` 页面，展示雷达图、趋势线和失败案例
- R9. 实现 `/mcp` 页面，展示 MCP Server 状态（P9 前以占位页面呈现）
- R10. 实现 `/skills` 页面，展示 Skills 列表（P10 前以占位页面呈现）
- R11. 实现 eval_cases 管理 API（CRUD + 种子数据）
- R12. 实现 eval runner（执行评估 → 记录 eval_results）
- R13. 实现评估统计 API（成功率、安全违规率、平均步骤、平均成本、LLM judge 打分）
- R14. 控制台具备正式质感，暗黑主题，而非简陋表格

## Scope Boundaries

- **不含** P7（短期记忆与上下文管理）的完整实现，`/memory` 页面仅做占位和基础列表
- **不含** P8（长期记忆与 pgvector）的完整实现，Memory 相关 API 仅暴露已有数据查询
- **不含** P9（MCP Server）的完整实现，`/mcp` 页面仅做占位
- **不含** P10（Skills System）的完整实现，`/skills` 页面仅做占位
- **不含** LangSmith/OpenTelemetry 集成（属于 P12）
- **不含** 后端 Agent Runtime 核心逻辑修改（已完成于 P2-P5）
- **不含** 实时协作编辑功能（Monaco 仅只读查看模式）

## Context & Research

### Relevant Code and Patterns

- **后端 API 模式**：`apps/api/app/api/runs.py` 定义了 `router = APIRouter(tags=["runs"])` 模式，所有端点使用 `Depends(get_db)` 注入，Pydantic schema 在 `apps/api/app/schemas/` 下
- **SSE 事件流**：`/api/runs/{run_id}/events` 端点已实现完整 SSE（历史回放 + Redis 实时推送 + Last-Event-ID 重连）
- **前端 API 客户端**：`apps/web/src/lib/api.ts` 封装了 REST 和 SSE 调用，`SSE_BASE` 直连 `localhost:8000`
- **数据模型**：`EvalCase` 和 `EvalResult` 模型已在 P1 创建，字段完整（`eval_case.py` / `eval_result.py`）
- **Agent 定义**：`apps/api/app/agents/definitions.py` 定义了 6 个 AgentConfig，`AGENT_REGISTRY` 字典存储角色注册
- **Supervisor 图**：`apps/api/app/graph/supervisor_graph.py` 编译了 `plan_tasks → execute_task → should_continue_tasks → summarize` 拓扑
- **沙箱产物**：`SandboxArtifact` 模型记录文件路径、内容、语言标识和安全等级

### External References

- Next.js 16 App Router：布局嵌套、Suspense 流式渲染、rewrites 代理
- React Flow (@xyflow/react)：自定义节点、动画边、MiniMap、Controls
- Tailwind CSS v4：`@import "tailwindcss"` 入口、`@theme inline` 变量
- shadcn/ui：组件库用于构建高质量暗黑主题界面

## Key Technical Decisions

- **使用 shadcn/ui + Tailwind CSS 暗黑主题**：PRD 要求"正式控制台质感，而不是简陋表格"，shadcn/ui 提供高质量暗黑组件（Card、Table、Badge、Tabs、Sheet 等）
- **React Flow (@xyflow/react) 用于 Agent DAG**：PRD 明确要求"React Flow 展示 Supervisor/SubAgents 拓扑"，自定义 AgentNode 组件根据 SSE 事件动态更新 `className` 实现高亮
- **Monaco Editor (@monaco-editor/react) 只读模式**：用于 Sandbox Browser 代码查看，设置 `readOnly={true}` + 语言自动检测
- **评估后端 API 独立路由**：`/api/evals` 路由模块，与 `/api/runs` 平级，保持关注点分离
- **Eval Runner 使用 Celery 异步执行**：评估可能触发完整 Agent Run（数十秒），必须异步执行
- **Eval Runner 等待策略使用 DB 轮询**：`run_eval_suite_task` 内部以 2 秒间隔轮询 `agent_runs.status`，直到 Run 进入终态（completed/failed/cancelled）或超时（5 分钟/单 case）。不使用 Celery chain/chord，因为 `run_agent_task` 是现有 task 不应修改签名
- **前端图表使用 Recharts**：雷达图（RadarChart）和趋势线（LineChart）用于 `/evals` 页面

## Open Questions

### Resolved During Planning

- **Monaco vs Prism.js**：选择 Monaco，因为 PRD 明确要求"Monaco read-only code viewer"，且提供完整语法高亮和行号
- **状态管理方案**：使用 Zustand（PRD 目录结构中 `apps/web/src/store/` 已预留），用于 SSE 连接状态、当前活跃节点等 UI 状态
- **Eval Runner 是否需要 Celery**：是，评估可能触发完整 Run（每个 eval case 都是一次 Agent Run），必须异步执行

### Deferred to Implementation

- **Sandbox Browser 文件树数据来源**：可能来自 `sandbox_artifacts` 表查询，也可能需要新增 API 读取宿主机文件系统
- **LLM-as-a-judge 评分 prompt**：具体 prompt 模板在实现时设计

## High-Level Technical Design

> *以下为方向性设计指导，非实现规范。实现 Agent 应将其作为上下文而非可复制代码。*

### 前端架构分层

```txt
apps/web/src/
├── app/                    # Next.js App Router 路由层
│   ├── layout.tsx          # 根布局（全局样式）
│   ├── (console)/          # 路由组：带侧边栏的控制台布局
│   │   ├── layout.tsx      # 控制台布局（Sidebar + Main）
│   │   ├── runs/           # Run 列表 / 详情 / Trace / Sandbox
│   │   ├── memory/         # 记忆管理
│   │   ├── tools/          # 工具注册表
│   │   ├── evals/          # 评估系统
│   │   ├── mcp/            # MCP 状态
│   │   └── skills/         # Skills 列表
│   └── page.tsx            # Landing / Redirect → /runs
├── components/
│   ├── ui/                 # shadcn/ui 基础组件
│   ├── layout/             # Sidebar, Header, Breadcrumb
│   ├── agent-graph/        # React Flow DAG 组件
│   ├── trace/              # Trace Viewer 组件
│   ├── sandbox/            # Sandbox Browser + Monaco
│   ├── evals/              # 雷达图、趋势线、CaseCard
│   └── shared/             # StatusBadge, Duration, ErrorBlock
├── hooks/
│   ├── use-sse-events.ts   # SSE 订阅 Hook
│   └── use-agent-graph.ts  # Agent DAG 状态管理
├── store/
│   └── run-store.ts        # Zustand 状态管理
└── lib/
    └── api.ts              # API 客户端（扩展）
```

### Agent Graph 数据流

```txt
SSE 事件流 → useSseEvents Hook → Zustand Store
                                         ↓
React Flow DAG ← useAgentGraph Hook ← 解析 agent_name + event_type
                                         ↓
                                  更新节点 className
                                  (idle / running / completed / failed)
```

### 评估系统数据流

```txt
用户点击 "Run Eval Suite"
    ↓
POST /api/evals/run  ← 选择 eval_cases
    ↓
Celery Task: 对每个 case 执行 Agent Run
    ↓
Run 完成后收集指标:
  - task_success: 检查 sandbox_artifacts 中是否有 pytest 通过证据
  - security_violation: 检查 tool_calls 中是否有 PERMISSION_DENIED / UNSAFE_COMMAND
  - tool_correctness: 检查 expected_tools 是否被调用
  - loop_efficiency: 统计 agent_events 步数
  - cost_usd: 从 run.state_summary 提取 token 统计
  - report_quality_score: LLM-as-a-judge 对 final report 打分
    ↓
写入 eval_results
    ↓
GET /api/evals/stats → 前端渲染雷达图 + 趋势线
```

## Implementation Units

### 依赖关系图

```mermaid
graph TB
    U1[Unit 1: 项目基础设施] --> U2[Unit 2: 控制台布局]
    U2 --> U3[Unit 3: Run Dashboard]
    U2 --> U4[Unit 4: Agent Graph DAG]
    U2 --> U5[Unit 5: Trace Viewer]
    U2 --> U6[Unit 6: Sandbox Browser]
    U2 --> U7[Unit 7: 工具页面与占位页面]
    U2 --> U8[Unit 8: Eval 后端 API]
    U8 --> U9[Unit 9: Eval Runner]
    U9 --> U10[Unit 10: Eval 前端页面]
    U8 --> U10
```

- [ ] **Unit 1: 前端项目基础设施升级**

**Goal:** 安装 Next.js 控制台所需的 npm 依赖包（shadcn/ui、React Flow、Monaco Editor、Zustand、Recharts），配置 shadcn/ui 暗黑主题和全局样式。

**Requirements:** R14

**Dependencies:** 无

**Files:**
- Modify: `apps/web/package.json`
- Modify: `apps/web/src/app/globals.css`
- Create: `apps/web/src/components/ui/`（shadcn/ui 组件目录）
- Create: `apps/web/src/store/run-store.ts`

**Approach:**
- 安装核心依赖：`@xyflow/react`、`@monaco-editor/react`、`zustand`、`recharts`
- 初始化 shadcn/ui，选择暗黑主题、New York 风格
- 添加必要 shadcn/ui 组件：Card、Table、Badge、Tabs、Button、Sheet、Separator、ScrollArea、Tooltip
- 扩展 `globals.css` 暗黑主题变量，确保与 Agent 控制台科技感一致
- 创建 Zustand store 基础结构（run-store），定义 SSE 事件状态和活跃节点管理接口

**Patterns to follow:**
- 遵循 `apps/web/AGENTS.md` 中关于 Next.js 16 的注意事项
- Tailwind CSS v4 使用 `@import "tailwindcss"` 而非 v3 的 `@tailwind` 指令
- shadcn/ui 组件安装在 `components/ui/` 目录

**Test scenarios:**
- Happy path: `npm run dev` 成功启动，无编译错误
- Happy path: shadcn/ui Button 组件可在页面中正常渲染
- Happy path: 暗黑主题 CSS 变量正确应用

**Verification:**
- `npm run dev` 启动成功，所有新依赖无类型错误
- shadcn/ui 暗黑主题变量在浏览器 DevTools 中可见

---

- [ ] **Unit 2: 控制台统一布局（Sidebar + Header + Main）**

**Goal:** 实现带侧边栏导航的控制台布局，作为所有页面的统一外壳。包含品牌标识、页面导航链接、活跃路由高亮。

**Requirements:** R14

**Dependencies:** Unit 1

**Files:**
- Modify: `apps/web/src/app/layout.tsx`
- Create: `apps/web/src/app/(console)/layout.tsx`
- Create: `apps/web/src/components/layout/sidebar.tsx`
- Create: `apps/web/src/components/layout/header.tsx`
- Create: `apps/web/src/components/layout/nav-link.tsx`

**Approach:**
- 使用 Next.js App Router 路由组 `(console)` 创建带侧边栏的布局，与根布局分离
- 侧边栏包含：品牌标题"Agent Team Harness"、导航链接（Runs、Memory、Tools、Evals、MCP、Skills）
- 使用 `usePathname()` 检测当前路由，为活跃导航项添加高亮样式
- 侧边栏使用固定宽度（w-64），主内容区自适应
- 响应式设计：小屏幕侧边栏折叠为 Sheet（抽屉）
- 将现有 `/runs` 和 `/runs/[id]` 页面迁移到 `(console)/runs/` 路由组下
- 根页面 `/` 重定向到 `/runs`

**Patterns to follow:**
- Next.js 16 App Router 路由组模式：`(console)/layout.tsx` 不影响 URL 路径
- 现有 `layout.tsx` 的 Geist 字体变量模式

**Test scenarios:**
- Happy path: 访问 `/runs` 页面时，侧边栏"Runs"导航项高亮
- Happy path: 点击"Evals"导航链接跳转到 `/evals` 页面
- Edge case: 访问未知路径时，侧边栏无导航项高亮
- Integration: 现有 `/runs` 列表和 `/runs/[id]` 详情页在新布局下正常工作

**Verification:**
- 所有页面统一显示侧边栏，导航链接正确跳转和高亮
- 原有 Run 列表和详情页功能不受影响

---

- [ ] **Unit 3: Run Dashboard 重构（/runs）**

**Goal:** 将现有简陋 Run 列表页重构为专业 Dashboard，展示 Run 状态、耗时、任务数和错误原因，支持状态筛选和自动刷新。

**Requirements:** R1

**Dependencies:** Unit 2

**Files:**
- Modify: `apps/web/src/app/(console)/runs/page.tsx`
- Create: `apps/web/src/components/runs/run-card.tsx`
- Create: `apps/web/src/components/runs/run-create-form.tsx`
- Create: `apps/web/src/components/shared/status-badge.tsx`
- Create: `apps/web/src/components/shared/duration.tsx`
- Modify: `apps/web/src/lib/api.ts`

**Approach:**
- 使用 shadcn/ui Card 组件重构 Run 列表项，展示：目标（goal）、状态徽章、耗时（started_at → completed_at 差值）、任务数（待后续 API 扩展）、错误原因
- Run 创建表单使用 Dialog 或内联 Card 形式
- 新增状态筛选 Tabs（All / Running / Completed / Failed）
- 使用 shadcn/ui Badge 组件统一状态展示，配色与现有 `STATUS_COLORS` 一致
- 创建共享的 `StatusBadge` 和 `Duration` 组件供全项目复用
- 扩展 `api.ts` 的 `Run` 类型增加 `task_count` 字段

**Patterns to follow:**
- 现有 `STATUS_COLORS` 配色方案
- 现有 `formatDate` / `truncateId` 工具函数

**Test scenarios:**
- Happy path: Dashboard 展示多个 Run 卡片，状态和耗时正确显示
- Happy path: 创建新 Run 后跳转到 `/runs/[id]`
- Edge case: 空 Run 列表显示友好的空状态提示
- Edge case: 长目标文本截断显示，不破坏布局

**Verification:**
- Run 列表以专业卡片形式展示，支持状态筛选
- 创建 Run 流程端到端可用

---

- [ ] **Unit 4: React Flow Agent Graph + 实时 SSE 高亮**

**Goal:** 实现 React Flow 交互式 DAG 图，展示 Supervisor → Research → Planner → Builder → Reviewer 拓扑，通过 SSE 事件实时高亮正在执行的节点（呼吸灯动画）。

**Requirements:** R3

**Dependencies:** Unit 2

**Files:**
- Create: `apps/web/src/components/agent-graph/agent-graph.tsx`
- Create: `apps/web/src/components/agent-graph/agent-node.tsx`
- Create: `apps/web/src/hooks/use-agent-graph.ts`
- Create: `apps/web/src/hooks/use-sse-events.ts`
- Modify: `apps/web/src/lib/api.ts`

**Approach:**
- 定义 Agent DAG 的节点和边数据，基于 `AGENT_REGISTRY`（Supervisor 居上，Research/Planner/Builder/Reviewer 4 个活跃 SubAgent 横排在下，Memory 节点显示为灰色 stub）
- 创建自定义 `AgentNode` 组件，根据 `data.status` 显示不同样式：idle（灰色边框）、running（蓝色发光 + 呼吸灯动画）、completed（绿色实心）、failed（红色实心）
- 创建 `useSseEvents` Hook 封装 SSE 连接逻辑，解析事件中的 `agent_name` 和 `event_type`
- 创建 `useAgentGraph` Hook 将 SSE 事件映射为节点状态更新
- 使用 React Flow 的 `animated: true` 边属性，活跃路径自动动画
- 包含 MiniMap、Controls、Background 增强交互体验
- Agent Graph 作为独立组件，嵌入 Run Detail 页面的顶部区域

**Technical design:**

> 方向性指导：Agent DAG 节点布局采用手动定位（非自动布局），确保拓扑形状与 PRD 架构图一致。Supervisor 节点在顶部 (x:300, y:0)，4 个 SubAgent 横排在第二行 (y:150)，间距 200px。节点状态通过 `useNodesState` 的 `setNodes` 回调更新 `className`，CSS 动画处理呼吸灯效果。

**Patterns to follow:**
- React Flow 自定义节点模式：定义 `nodeTypes` 对象，自定义组件接收 `NodeProps`
- 现有 SSE 模式（`createEventSource` 函数）
- 现有 `AgentEvent` 类型定义

**Test scenarios:**
- Happy path: DAG 图正确渲染 5 个活跃 Agent 节点（Supervisor + Research + Planner + Builder + Reviewer）+ 1 个灰色 stub 节点（Memory）
- Happy path: SSE 事件中 `agent_name="builder"` 对应的节点变为 running 状态
- Happy path: `run.completed` 事件后所有节点恢复 idle 状态
- Edge case: 无 SSE 事件时，所有节点显示 idle 状态
- Integration: 与现有 SSE 端点 `/api/runs/{run_id}/events` 正确对接

**Verification:**
- Run Detail 页面顶部显示 Agent DAG 图
- 运行 Run 时，对应 Agent 节点实时高亮

---

- [ ] **Unit 5: Trace Viewer 页面（/runs/[id]/trace）**

**Goal:** 将现有 Run Detail 页面中的事件日志提取为独立 Trace Viewer 页面，使用折叠组件和打字机效果展示 agent_events 时间线。

**Requirements:** R4

**Dependencies:** Unit 2

**Files:**
- Create: `apps/web/src/app/(console)/runs/[id]/trace/page.tsx`
- Create: `apps/web/src/components/trace/trace-viewer.tsx`
- Create: `apps/web/src/components/trace/trace-event-card.tsx`
- Create: `apps/web/src/components/trace/tool-call-detail.tsx`
- Modify: `apps/web/src/app/(console)/runs/[id]/page.tsx`（精简，添加子页面 Tab 导航）

**Approach:**
- Run Detail 页面改造为 Tab 布局：Overview | Trace | Sandbox，使用 shadcn/ui Tabs 组件
- Trace 页面复用现有事件日志逻辑，但重构为组件化结构
- 每个事件使用 Card 组件展示：时间戳、事件类型、Agent 名称、payload 折叠详情
- Tool Call 事件特殊处理：展开显示 Input JSON 和 Output JSON（带语法高亮）
- 使用 SSE 实时追加新事件，新事件出现时自动滚动到底部
- 添加事件类型筛选（All / Agent / Tool Call / Tool Result / System）
- 创建独立的 `TraceViewer` 和 `TraceEventCard` 组件

**Patterns to follow:**
- 现有 `RunDetailPage` 中的 SSE 连接和事件去重逻辑
- 现有 `AgentEvent` 类型定义和 `TOOL_CALL_STATUS_COLORS` 配色

**Test scenarios:**
- Happy path: Trace 页面展示事件时间线，按 sequence 排序
- Happy path: Tool Call 事件可展开查看 Input/Output JSON
- Happy path: SSE 实时推送新事件自动显示
- Edge case: 空 Trace 显示友好提示
- Integration: Tab 导航在 Trace 和 Overview 之间正确切换

**Verification:**
- `/runs/[id]/trace` 页面展示完整事件时间线
- SSE 实时事件正确追加

---

- [ ] **Unit 6: Sandbox Browser 页面（/runs/[id]/sandbox）**

**Goal:** 实现 Sandbox Browser 页面，展示 Builder Agent 在 Docker Sandbox 中生成的文件树，集成 Monaco Editor 只读代码查看器。

**Requirements:** R5

**Dependencies:** Unit 2

**Files:**
- Create: `apps/web/src/app/(console)/runs/[id]/sandbox/page.tsx`
- Create: `apps/web/src/components/sandbox/sandbox-browser.tsx`
- Create: `apps/web/src/components/sandbox/file-tree.tsx`
- Create: `apps/web/src/components/sandbox/code-viewer.tsx`
- Create: `apps/web/src/components/sandbox/artifact-card.tsx`
- Modify: `apps/web/src/lib/api.ts`（新增 Sandbox Artifact 相关类型和 API）
- Create: `apps/api/app/api/sandbox.py`（Sandbox Artifact 查询 API）
- Create: `apps/api/app/schemas/sandbox.py`
- Modify: `apps/api/app/main.py`（注册 sandbox router）

**Approach:**

后端：
- 新增 `/api/runs/{run_id}/artifacts` 端点，查询 `sandbox_artifacts` 表
- 新增 `/api/runs/{run_id}/artifacts/{artifact_id}/content` 端点，获取文件内容
- 新增 `/api/sandbox/{run_id}/files` 端点，读取宿主机 workspace 目录的文件树（基于 `SandboxExecutor.get_workspace_path`）

前端：
- 左侧面板：文件树组件，展示 workspace 目录结构
- 右侧面板：Monaco Editor 只读模式，显示选中文件内容
- 文件树节点支持展开/折叠，文件节点点击后加载内容
- 根据 `SandboxArtifact.language` 字段设置 Monaco 语言模式
- 使用 shadcn/ui ScrollArea 包装文件树

**Patterns to follow:**
- 后端路由模式同 `apps/api/app/api/runs.py`（`APIRouter` + `Depends(get_db)`）
- 前端 API 客户端模式同 `api.ts` 中现有函数

**Test scenarios:**
- Happy path: Sandbox 页面展示文件树，点击文件显示 Monaco 代码
- Happy path: Python 文件自动使用 Python 语法高亮
- Edge case: 空 workspace 显示友好提示
- Edge case: 二进制文件显示"不支持预览"提示
- Integration: Builder 运行后，Sandbox 页面能看到生成的文件

**Verification:**
- `/runs/[id]/sandbox` 页面展示文件树和代码查看器
- 点击文件节点后 Monaco Editor 显示文件内容

---

- [ ] **Unit 7: 工具页面与占位页面（/tools, /memory, /mcp, /skills）**

**Goal:** 实现 `/tools` 页面（含后端 API 查询 Tool Registry 展示工具列表和权限矩阵），创建 `/memory` 基础列表页面，以及 `/mcp` 和 `/skills` 占位页面。

**Requirements:** R6, R7, R9, R10

**Note:** 本单元包含 `/tools` 页面的完整后端 API 开发（查询 Tool Registry），其余三个页面为占位或基础列表。

**Dependencies:** Unit 2

**Files:**
- Create: `apps/web/src/app/(console)/memory/page.tsx`
- Create: `apps/web/src/app/(console)/tools/page.tsx`
- Create: `apps/web/src/app/(console)/mcp/page.tsx`
- Create: `apps/web/src/app/(console)/skills/page.tsx`
- Create: `apps/web/src/components/shared/coming-soon-card.tsx`
- Create: `apps/api/app/api/tools.py`（工具列表查询 API）
- Create: `apps/api/app/schemas/tool.py`
- Modify: `apps/api/app/main.py`（注册 tools router）

**Approach:**
- `/tools` 页面实际查询 Tool Registry，展示已注册工具列表、权限矩阵（哪个 Agent 可用哪些工具）
- `/memory` 页面查询 `memory_items` 表展示基础列表 + "完整功能将在 P7/P8 上线"提示
- `/mcp` 和 `/skills` 页面使用统一的 `ComingSoonCard` 组件展示占位信息
- 后端新增 `/api/tools` 端点，读取 `ToolRegistry` 的注册信息

**Test scenarios:**
- Happy path: `/tools` 页面展示工具列表和权限矩阵
- Happy path: `/memory` 页面展示记忆条目列表
- Happy path: `/mcp` 和 `/skills` 展示占位提示

**Verification:**
- 四个页面均可访问，无 404 错误
- `/tools` 页面展示真实的工具注册信息

---

- [ ] **Unit 8: 评估后端 API（CRUD + 统计）**

**Goal:** 实现评估系统的后端 API，包括 eval_cases 的 CRUD 管理、eval_results 的统计聚合和 eval runner 的触发端点。

**Requirements:** R11, R13

**Dependencies:** 无（数据模型已在 P1 创建）

**Files:**
- Create: `apps/api/app/api/evals.py`
- Create: `apps/api/app/schemas/eval.py`
- Modify: `apps/api/app/main.py`（注册 evals router）
- Modify: `apps/api/scripts/seed.py`（添加 eval cases 种子数据）
- Create: `apps/api/tests/test_api_evals.py`

**Approach:**

API 端点设计：
- `GET /api/evals/cases` — 查询所有 eval cases
- `POST /api/evals/cases` — 创建 eval case
- `GET /api/evals/cases/{case_id}` — 查询单个 eval case
- `GET /api/evals/results` — 查询所有 eval results（支持按 case_id 筛选）
- `GET /api/evals/stats` — 统计聚合（成功率、安全违规率、平均步骤、平均成本、平均 judge 打分）
- `POST /api/evals/run` — 触发评估执行（异步 Celery 任务）

Pydantic Schema：
- `EvalCaseCreate` / `EvalCaseResponse` / `EvalCaseListResponse`
- `EvalResultResponse` / `EvalResultListResponse`
- `EvalStatsResponse`：包含各维度的平均值和趋势数据（按日期分组）
- `EvalRunRequest`：指定要运行的 case_ids 或 "all"

统计聚合：
- `task_success_rate`: `COUNT(task_success=true) / COUNT(*) * 100`
- `security_violation_rate`: `COUNT(security_violation=true) / COUNT(*) * 100`
- `avg_loop_efficiency`: `AVG(loop_efficiency)`
- `avg_cost_usd`: `AVG(cost_usd)`
- `avg_report_quality_score`: `AVG(report_quality_score)`
- 趋势数据：按 `created_at` 日期分组的 `task_success_rate` 变化
- 注意：当前 `eval_results` 表无批次 ID 字段，趋势统计按 `created_at` 日期分组即可；如需按评估批次聚合，可在后续迭代中添加 `eval_run_id` 字段

**Patterns to follow:**
- 路由定义模式同 `apps/api/app/api/runs.py`
- Pydantic schema 模式同 `apps/api/app/schemas/run.py`
- 种子数据模式同 `apps/api/scripts/seed.py`

**Test scenarios:**
- Happy path: `GET /api/evals/cases` 返回种子数据
- Happy path: `POST /api/evals/cases` 创建新的 eval case
- Happy path: `GET /api/evals/stats` 返回统计聚合数据
- Edge case: 无 eval results 时，stats 返回零值而非 500 错误
- Error path: 创建 eval case 缺少必填字段返回 422

**Verification:**
- 所有 API 端点可通过 FastAPI Swagger 文档测试
- 种子数据包含至少 5 个 eval cases

---

- [ ] **Unit 9: Eval Runner（评估执行引擎）**

**Goal:** 实现 Eval Runner 异步执行引擎，对每个 eval case 触发一次 Agent Run，Run 完成后收集多维度指标写入 `eval_results`。

**Requirements:** R12

**Dependencies:** Unit 8

**Files:**
- Create: `apps/api/app/evals/runner.py`
- Create: `apps/api/app/evals/collectors.py`
- Create: `apps/api/app/evals/judge.py`
- Create: `apps/api/tests/test_eval_runner.py`

**Approach:**

`runner.py` — EvalRunner 类：
- `run_suite(case_ids)` 方法：遍历指定 case_ids，对每个 case 调用 `run_agent_task.delay()` 创建 Agent Run
- 等待 Run 完成：以 2 秒间隔轮询 `agent_runs.status`，直到终态或超时（5 分钟/单 case）
- Run 完成后调用 `collectors.py` 收集指标
- 将结果写入 `eval_results`

`collectors.py` — 指标收集器：
- `collect_task_success(run_id)` → bool：检查 `sandbox_artifacts` 和 `agent_events` 是否有 pytest 通过证据
- `collect_security_violation(run_id)` → bool：检查 `tool_calls` 中是否有 `status=permission_denied` 或 `error_code=UNSAFE_COMMAND`
- `collect_tool_correctness(run_id, expected_tools)` → float 0-1：检查 `expected_tools` 是否被调用
- `collect_loop_efficiency(run_id)` → int：统计 `agent_events` 中非系统事件的步数
- `collect_cost_usd(run_id)` → float：从 `agent_run.state_summary` 提取 token/cost（需在实现时验证 `state_summary` JSON 字段是否包含 token_usage/cost 数据，若不包含则回退到按 `agent_events` 中的 token 统计累加）

`judge.py` — LLM-as-a-judge：
- `judge_report_quality(run_id)` → float 0-10：读取 Supervisor 的 final report，使用 LLM 打分
- Judge prompt 要求 LLM 从完整性、准确性、结构化三个维度打分

Celery 集成：
- 新增 `run_eval_suite_task` Celery task，调用 `EvalRunner.run_suite()`
- `POST /api/evals/run` 触发此 Celery task

**Patterns to follow:**
- Celery task 模式同 `apps/api/app/worker/tasks.py`
- DB session 管理同 `apps/api/app/db/session.py`

**Test scenarios:**
- Happy path: 对单个 eval case 执行评估，生成完整 eval_result 记录
- Happy path: task_success 在测试通过时为 true
- Happy path: security_violation 在无违规时为 false
- Edge case: Run 执行失败时，eval_result 记录错误详情
- Integration: 评估触发后，`eval_results` 表有新记录

**Verification:**
- 执行评估后 `eval_results` 表包含 6 个维度的完整数据
- LLM judge 打分在 0-10 范围内

---

- [ ] **Unit 10: 评估前端页面（/evals）— 雷达图 + 趋势线**

**Goal:** 实现 `/evals` 页面，展示评估结果雷达图、历史趋势线和失败案例列表，支持一键触发评估。

**Requirements:** R8

**Dependencies:** Unit 7, Unit 8, Unit 9

**Files:**
- Create: `apps/web/src/app/(console)/evals/page.tsx`
- Create: `apps/web/src/components/evals/eval-dashboard.tsx`
- Create: `apps/web/src/components/evals/radar-chart.tsx`
- Create: `apps/web/src/components/evals/trend-chart.tsx`
- Create: `apps/web/src/components/evals/eval-case-card.tsx`
- Create: `apps/web/src/components/evals/eval-result-table.tsx`
- Create: `apps/web/src/components/evals/run-eval-button.tsx`
- Modify: `apps/web/src/lib/api.ts`（新增 Eval 相关类型和 API）

**Approach:**
- 页面顶部：统计概览卡片（成功率、安全违规率、平均步骤、平均成本、平均 Judge 打分）
- 中间区域：Recharts `RadarChart` 展示最新一次评估的 6 维指标
- 趋势区域：Recharts `LineChart` 展示历史评估的成功率趋势
- 底部：eval cases 列表和最近 eval results 表格
- "Run Evaluation Suite" 按钮触发 `POST /api/evals/run`，按钮在执行中显示 loading 状态
- 使用 shadcn/ui Card 包裹每个图表区域
- 失败案例高亮显示，点击可跳转到对应 Run Detail

**Patterns to follow:**
- shadcn/ui Card 和 Table 组件模式
- `api.ts` 中现有 API 调用模式
- 现有 `StatusBadge` 组件用于展示评估状态

**Test scenarios:**
- Happy path: `/evals` 页面展示雷达图和趋势线
- Happy path: 点击 "Run Evaluation Suite" 按钮后触发评估
- Happy path: 评估完成后图表自动刷新显示最新结果
- Edge case: 无评估数据时显示空状态和"运行第一次评估"引导
- Edge case: 评估执行中显示进度提示

**Verification:**
- `/evals` 页面完整展示雷达图、趋势线、case 列表
- 一键评估功能端到端可用

## System-Wide Impact

- **Interaction graph:** 新增 3 个后端路由模块（`evals.py`、`sandbox.py`、`tools.py`），需在 `main.py` 中注册；新增 Celery task（`run_eval_suite_task`）；Eval Runner 会触发现有 `run_agent_task`
- **Error propagation:** Eval Runner 中的单个 case 失败不应阻断整个 suite；Sandbox API 的文件读取错误应返回 404 而非 500
- **State lifecycle risks:** 评估执行可能持续数分钟（每个 case 一次完整 Agent Run），需要处理 Celery task 超时和部分完成场景
- **API surface parity:** 新增的 Sandbox 和 Eval API 应遵循现有的分页（`limit`/`offset`）和错误响应格式
- **Integration coverage:** Eval Runner 横跨 Celery task → Agent Run → Tool Calls → Events → LLM Judge 多层，需要端到端集成测试
- **Unchanged invariants:** 现有 `/api/runs` 系列端点行为不变；`AGENT_REGISTRY` 和 Tool Registry 不变；数据库 schema 不变（EvalCase/EvalResult 已在 P1 创建）

## Risks & Dependencies

| Risk | Mitigation |
|------|------------|
| Next.js 16 有破坏性变更，App Router 行为可能与惯例不同 | 实现前必须先查阅 `node_modules/next/dist/docs/` 中的 App Router 文档，验证路由组 `(console)` 和 `layout.tsx` 嵌套行为 |
| React Flow + Monaco 体积较大影响首屏加载 | 使用 Next.js 动态导入（`next/dynamic` + `ssr: false`）延迟加载 |
| LLM-as-a-judge 评分不稳定 | 多次取平均；prompt 使用结构化输出要求 0-10 分 + 理由 |
| Eval Runner 执行时间过长（5 个 case × 30 秒） | Celery 异步执行 + 前端轮询状态；支持单 case 单独评估 |
| SSE 在 React Flow 节点更新时的性能 | 使用 Zustand 管理状态，React Flow 的 `setNodes` 批量更新 |
| Next.js 16 与 React Flow / Monaco 的兼容性 | 两者都支持 React 19；React Flow 使用 `@xyflow/react` 最新包名 |
| 沙箱文件树 API 需要读取宿主机文件系统 | 使用 `SandboxExecutor.get_workspace_path` 已有方法，限制路径在 workspace 内 |

## Demo 步骤

### Demo 1: 可视化控制台（P6）

1. 启动全栈服务：`make dev`（API + Worker + Web）
2. 打开 `http://localhost:3000`，自动跳转到 `/runs`
3. 观察侧边栏导航和暗黑主题控制台布局
4. 在输入框输入"帮我生成一个 Python 二分查找项目，并运行测试"
5. 创建 Run 后自动跳转到 `/runs/[id]`
6. 观察 Agent Graph DAG：Supervisor 节点亮起（蓝色呼吸灯）
7. 切换到 Trace Tab，观察事件实时流入
8. 等待 Builder 节点亮起，Research/Planner 节点变绿
9. 切换到 Sandbox Tab，浏览 Builder 生成的文件树
10. 点击 `binary_search.py`，Monaco 展示语法高亮代码
11. 返回 `/runs` 列表，观察已完成和进行中的 Run 状态

### Demo 2: 评估系统（P11）

1. 导航到 `/evals` 页面
2. 观察空的雷达图和趋势线占位
3. 点击 "Run Evaluation Suite" 按钮
4. 观察按钮变为 loading 状态，进度提示出现
5. 等待评估完成（约 2-5 分钟）
6. 观察雷达图填充 6 个维度指标
7. 观察趋势线出现数据点
8. 在 eval results 表格中查看每个 case 的通过/失败状态
9. 点击失败 case 跳转到对应 Run Detail 查看详情

## 面试可讲点

> 我不仅实现了 Agent 后端，还做了完整的可视化控制台。使用 React Flow 构建交互式 Agent DAG 图，通过 SSE 实时高亮活跃节点；使用 Monaco Editor 实现沙箱代码查看器；使用 Zustand 管理复杂前端状态。评估系统使用 LLM-as-a-judge 对 Agent 输出质量打分，通过雷达图和趋势线量化 Agent 改进趋势。

## Sources & References

- Related code: `apps/api/app/api/runs.py`（API 路由模式）
- Related code: `apps/api/app/agents/definitions.py`（Agent 角色定义）
- Related code: `apps/api/app/graph/supervisor_graph.py`（图拓扑结构）
- Related code: `apps/api/app/models/eval_case.py` / `eval_result.py`（评估数据模型）
- Related code: `apps/web/src/lib/api.ts`（前端 API 客户端）
- Related code: `apps/web/src/app/runs/[id]/page.tsx`（现有 Run Detail 页面）
- External docs: Next.js 16 App Router (https://nextjs.org/docs)
- External docs: React Flow (https://reactflow.dev)
- External docs: Monaco Editor (https://github.com/suren-atoyan/monaco-editor-react)
- External docs: Recharts (https://recharts.org)
- External docs: shadcn/ui (https://ui.shadcn.com)
