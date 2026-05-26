---
title: "feat: P5 Docker Sandbox 与安全执行"
type: feat
status: active
date: 2026-05-26
origin: docs/分阶段执行文档.md (Section 7: P5 Docker Sandbox 与安全执行)
---

# P5: Docker Sandbox 与安全执行

## Overview

将 P4 Builder Agent 的模拟 Sandbox 工具替换为真实 Docker 容器执行。Builder 在隔离容器中写文件、运行测试，Reviewer 以只读方式检查沙箱产物。实现结构化命令校验、路径守卫、资源限制（CPU 0.5 核/内存 512MB/超时 30s）和完整审计链。

## Problem Frame

P4 的 Builder Agent 使用 `sandbox.write_file` 和 `sandbox.execute_command` 两个 stub 工具返回模拟成功字符串。Demo 中 Builder "写文件"和"跑测试"都是假的。P5 要让这些操作变成真实的 Docker 容器内执行，同时通过命令过滤、路径校验、资源限制和权限隔离确保安全性。Reviewer 在 P4 只能读 docs 文件，P5 让它能审查 Builder 在沙箱中生成的代码和测试结果（参见 origin Section 7.1-7.7）。

## Requirements Trace

### 沙箱执行
- R1. 使用 Docker SDK for Python 创建隔离容器执行命令（参见 origin Section 7.4 "使用 Docker SDK for Python 创建容器"）
- R2. 限制 CPU 0.5 核、内存 512MB、超时 30s（参见 origin Section 7.4 "限制 CPU、内存、timeout"；PRD SANDBOX-3）
- R3. 容器禁止网络访问，丢弃所有 Linux capabilities，以非 root 用户运行（参见 PRD SANDBOX-1）
- R4. 每次 sandbox 操作都有 tool_calls 和 agent_events 审计记录（参见 origin Section 7.5 验收项"审计"）

### 安全防护
- R5. 危险命令拦截：`rm -rf`、`curl`、`wget`、`ssh`、`..` 被阻止（参见 origin Section 7.5 验收项"危险命令"；PRD SANDBOX-2）
- R6. 路径越界防护：Builder 只能写当前 run 的 workspace 目录（参见 origin Section 7.5 验收项"文件写入"）
- R7. 禁止注入宿主机 secrets（环境变量）到容器（参见 origin Section 7.4 "禁止注入宿主机 secrets"）

### 工具集
- R8. 实现 `sandbox.write_file`（真实写入容器/宿主机 workspace）（参见 origin Section 7.4）
- R9. 实现 `sandbox.execute_command`（真实 Docker 容器内执行）（参见 origin Section 7.4）
- R10. 新增 `sandbox.read_file`（读取 workspace 文件内容）
- R11. 新增 `sandbox.list_files`（列出 workspace 文件树）

### 权限与产物
- R12. Reviewer 只能通过 sandbox.read_file 和 sandbox.list_files 读取沙箱产物，不能写或执行（参见 origin Section 7.5 验收项"Reviewer"）
- R13. 写入文件后自动记录 SandboxArtifact，包含 file_path、content、language、security_level（参见 origin Section 7.4 "产物写入 sandbox_artifacts"）

### 兼容性
- R14. P4 回归测试全部通过，P4 Demo（SUPERVISOR_MODE=enabled 的多 Agent 流程）仍正常工作
- R15. Docker 不可用时 graceful fallback 到 stub 模式，不影响非 Builder Agent

## Scope Boundaries

- **不做**：前端 Sandbox Browser UI（属于 P6）
- **不做**：SSE 事件数据脱敏（P4 已标记为延后项，P5 实现后需评估但不在本阶段实现过滤）
- **不做**：Docker-in-Docker 或远程 Docker host（P5 使用本地 Docker daemon）
- **不做**：容器镜像自动构建流水线（手动构建并推送，或使用 python:3.11-slim 公共镜像）
- **不做**：并行容器执行（同一时间只执行一个容器命令，简化状态管理）
- **不做**：Human-in-the-loop 中断恢复（延后到 P8/P9）

## Context & Research

### Relevant Code and Patterns

- `apps/api/app/tools/sandbox_tools.py` — P4 stub 工具，接口签名已稳定（file_path/content、program/args），P5 替换函数体
- `apps/api/app/tools/docs_tools.py` — 路径遍历防护模式（`..` 检查 + `realpath` + `is_relative_to`），P5 复用此模式
- `apps/api/app/tools/registry.py` — `execute_tool()` 已提供 ACL、Pydantic 验证、线程池超时和 ToolError 返回
- `apps/api/app/tools/base.py` — `ToolError(error_code, message, tool_name)` 结构化错误
- `apps/api/app/models/sandbox_artifact.py` — SandboxArtifact 模型已存在（run_id、task_id、file_path、content、language、security_level），尚未有代码写入
- `apps/api/app/models/agent_run.py` — AgentRun 已有 `sandbox_path` 字段，用于存储 workspace 路径
- `apps/api/app/agents/definitions.py` — BUILDER_CONFIG.allowed_tools 已包含 sandbox 工具名；REVIEWER_CONFIG 需扩展
- `apps/api/app/graph/nodes.py` — `call_tools` 节点处理 ToolError → ToolCall 审计 + 事件发布
- `apps/api/app/graph/supervisor_nodes.py` — `execute_task` 调用子 Agent，通过 `registry.get_tools_for_caller(caller)` 过滤工具
- `apps/api/app/core/config.py` — Pydantic Settings，P5 新增 Docker 相关配置
- `sandbox/workspaces/` — 已有占位目录（.gitkeep），P5 在此下为每个 run 创建子目录
- `infra/docker-compose.yml` — 已有 postgres 和 redis 服务，P5 不修改（沙箱容器由 SDK 动态创建）
- `apps/api/requirements.txt` — 已声明 `docker>=7.0.0`，无需新增依赖

### Institutional Learnings

- 路径防护三步法（docs_tools.py 实践）：检查 `..` → `realpath` 解析 → `is_relative_to` 验证边界
- 工具返回值模式：成功返回 str，失败由 registry 包装为 ToolError（error_code: PERMISSION_DENIED / TOOL_VALIDATION_ERROR / TIMEOUT / INTERNAL_ERROR）
- call_tools 的"尽力而为审计"模式：DB 写入失败不阻断推理，try/except + log warning + rollback
- 全局 sequence 计数器确保事件序列号唯一（P3 bug 修复经验）
- lazy import 避免循环依赖（tasks.py 模式）
- 模块级单例导出模式（event_bus、registry、react_graph）
- 中文 Docstring 和注释规范（CLAUDE.md 要求）

### External References

- Docker SDK for Python 7.x：`containers.create()` → `start()` → `wait()` → `remove()` 显式生命周期
- 资源限制参数：`nano_cpus=int(0.5e9)`、`mem_limit="512m"`、`pids_limit=64`
- 安全加固：`network_mode="none"`、`cap_drop=["ALL"]`、`security_opt=["no-new-privileges"]`、`read_only=True`、`user="1000:1000"`
- PRD 安全约束：SANDBOX-1（Docker 边界）、SANDBOX-2（命令过滤 allowlist/blocklist）、SANDBOX-3（资源限制）

## Key Technical Decisions

- **沙箱执行方式：宿主机文件 + Docker 容器执行**：文件写入直接写宿主机 `sandbox/workspaces/{run_id}/` 目录（Python 文件 I/O），命令执行在 Docker 容器中将该目录挂载为 `/workspace` 执行。这避免了在容器内做文件管理（需要 exec_run 复杂度），同时利用 Docker 做命令隔离。写文件走宿主机 I/O（快速、可靠），跑命令走 Docker（安全、隔离）
- **命令校验：allowlist + blocklist 双层**：program 必须在 allowlist 中（python、pip、node、npm、ls、cat、pytest），args 中不能包含 blocklist 模式（rm -rf、curl、wget、sudo、ssh、..）。校验失败返回 ToolError(error_code="UNSAFE_COMMAND")，不给 LLM 重试机会
- **容器生命周期：每次 execute_command 创建新容器**：不使用长驻容器（避免状态累积和清理复杂度）。每次命令创建新容器 → 挂载 workspace → 执行 → 获取输出 → 移除。容器以 `sandbox-{run_id}-{uuid8}` 命名，带 label 便于清理孤儿
- **Docker 不可用时 fallback 到 stub**：sandbox 模块初始化时检测 Docker daemon 可达性。不可达时 log warning 并使用 stub 函数，确保非 Builder Agent 和无 Docker 环境不受影响
- **SandboxArtifact 写入时机：write_file 成功后**：sandbox.write_file 成功写入文件后，自动创建 SandboxArtifact 记录（含 file_path、file_name、content、language 从扩展名推断、security_level 默认 safe）。使用 call_tools 的 session 从 config.configurable 获取
- **Reviewer 权限扩展：只读沙箱访问**：sandbox.read_file 和 sandbox.list_files 的 allowed_callers 新增 `reviewer`。sandbox.write_file 和 sandbox.execute_command 保持 `{"builder"}` 不变。同时更新 REVIEWER_CONFIG.allowed_tools 以包含这两个工具
- **超时双层设计**：Docker 容器超时 30s（container.wait(timeout=30)），ToolRegistry 层面 timeout_ms=35000（略大于容器超时，确保容器先被终止）
- **workspace 路径管理**：首次 sandbox 操作时创建 `sandbox/workspaces/{run_id}/` 目录，并将路径写入 AgentRun.sandbox_path 字段。后续操作通过 run_id 定位 workspace

## Open Questions

### Resolved During Planning

- **文件写入方式**：选择宿主机直接写 + Docker 挂载执行，而非容器内 exec_run。理由：文件操作无需隔离（只涉及 workspace 目录），Docker 执行才需要隔离
- **命令格式**：保持 P4 的结构化命令（program + args），不做 shell 拼接。从架构上消除 shell 注入
- **Reviewer 权限范围**：Reviewer 只读（read_file + list_files），不能写文件或执行命令

### Resolved During Review

- **run_id 传递（P0）**：使用 `contextvars.ContextVar[str]`，在 supervisor_nodes.py 的 execute_task 入口设置。修改 registry.py 的 execute_tool 使用 `contextvars.copy_context().run` 包装工具调用——兼容 Python 3.7+（项目当前 3.11），无需等 3.12 的 ThreadPoolExecutor 自动传播
- **SandboxArtifact 写入时机（P1）**：在 call_tools 节点中检测 tool_name=="sandbox.write_file" 时写入 SandboxArtifact，而非在 tool_fn 内部。保持工具函数纯净（无 DB 依赖），集中 DB 写入逻辑
- **Docker read_only=True + tmpfs（P1）**：tmpfs 挂载 `/tmp`（size=64m）和 `/home/sandbox`（size=64m）。Python 需要 `/tmp` 做 `.pyc` 编译缓存，pytest 需要临时目录
- **args blocklist 匹配语义（P1）**：先将 args join 为空格分隔字符串，再检查 blocklist 模式子串匹配；同时逐元素检查。捕获 `["rm", "-rf"]`（join 匹配 "rm -rf"）和 `["curl"]`（单元素匹配）。`python -c "import os; os.system('rm /')"` 由容器隔离兜底，blocklist 不做 AST 级防护
- **Docker socket 特权升级（P1）**：文档记录信任边界——Docker daemon 可达意味着 Worker 进程有 Docker socket 权限。容器隔离是纵深防御层，非对抗 Docker socket 访问者的安全边界。生产部署时 Worker 应以受限用户运行
- **Fallback 可区分性（P1）**：stub 模式返回 `"[sandbox stub] ..."` 前缀，审计日志和 SSE 事件可区分真实执行和 stub。sandbox.read_file/list_files 始终走宿主机 I/O，不涉及 Docker fallback
- **Turing-complete 程序说明（P1）**：allowlist（python/node 等）是运营便利，非安全边界。python/node 是图灵完备的，允许它们意味着信任容器隔离做真正的安全防护。文档和代码注释明确标注这一设计意图

### Deferred to Implementation

- **SandboxArtifact 的 content 字段是否存储完整文件内容**：大文件可能需要截断或只存摘要，实现时根据实际文件大小决定策略
- **Docker 镜像选择**：默认 python:3.11-slim，实现时可按需定制添加 pytest/node 等工具
- **容器并发限制**：是否限制同时运行的沙箱容器数量，实现时根据资源情况决定

## High-Level Technical Design

> *This illustrates the intended approach and is directional guidance for review, not implementation specification. The implementing agent should treat it as context, not code to reproduce.*

**Sandbox 架构：**

```
Builder Agent (LLM)
  → call_model (bind_tools: sandbox.write_file, sandbox.read_file, sandbox.list_files, sandbox.execute_command)
  → call_tools
    → registry.execute_tool("sandbox.write_file", "builder", {...})
      → sandbox_write_file(file_path, content, run_id)
        → 路径校验（workspace 边界）
        → 写入宿主机 sandbox/workspaces/{run_id}/{file_path}
        → 记录 SandboxArtifact
        → 返回 "file written: {file_path}"
    → registry.execute_tool("sandbox.execute_command", "builder", {...})
      → sandbox_execute_command(program, args, run_id)
        → 命令校验（allowlist + blocklist）
        → Docker 容器创建（挂载 workspace，资源限制，安全加固）
        → 容器执行 + 等待
        → 捕获 stdout/stderr/exit_code
        → 容器清理
        → 返回 "exit_code: {code}\n{stdout}\n{stderr}"

Reviewer Agent (LLM)
  → call_model (bind_tools: sandbox.read_file, sandbox.list_files, docs.read)
  → call_tools
    → registry.execute_tool("sandbox.read_file", "reviewer", {...})
      → sandbox_read_file(file_path, run_id)
        → 路径校验
        → 读取宿主机 workspace 文件
        → 返回文件内容
    → registry.execute_tool("sandbox.list_files", "reviewer", {...})
      → sandbox_list_files(run_id)
        → 列出 workspace 目录树
        → 返回文件列表
```

**安全纵深防御：**

```
Layer 1: 结构化命令 — program + args 不经过 shell 解释
Layer 2: 命令校验 — program allowlist + args blocklist
Layer 3: Docker 容器 — network=none, cap_drop=ALL, read_only, user=1000
Layer 4: 资源限制 — CPU 0.5核, 内存 512MB, 超时 30s, PIDs 64
Layer 5: 路径守卫 — ..检查 + realpath + is_relative_to(workspace)
Layer 6: 审计链 — tool_calls + agent_events + sandbox_artifacts
```

## Implementation Units

- [ ] **Unit 1: Sandbox Executor Core**

**Goal:** 创建沙箱执行器模块，封装 Docker 容器生命周期、命令校验、路径守卫和资源限制。

**Requirements:** R1, R2, R3, R5, R6, R7

**Dependencies:** None

**Files:**
- Modify: `apps/api/app/sandbox/__init__.py`（已存在空占位文件）
- Create: `apps/api/app/sandbox/executor.py`
- Create: `apps/api/app/sandbox/validators.py`
- Modify: `apps/api/app/core/config.py`
- Test: `apps/api/tests/test_sandbox_executor.py`

**Approach:**
- `config.py`：新增 sandbox 相关配置项
  - `sandbox_enabled: bool = True` — 是否启用 Docker 沙箱
  - `sandbox_docker_image: str = "python:3.11-slim"` — 容器镜像
  - `sandbox_timeout_seconds: int = 30` — 容器执行超时
  - `sandbox_max_memory_mb: int = 512` — 内存限制
  - `sandbox_cpu_cores: float = 0.5` — CPU 核心数限制
  - `sandbox_workspace_base: str = "sandbox/workspaces"` — workspace 基础路径
- `executor.py`：`SandboxExecutor` 类
  - `__init__`：初始化 Docker client，检测 Docker daemon 可达性，不可达时标记 `available=False`
  - `get_workspace_path(run_id: uuid.UUID) -> Path`：返回 `sandbox_workspace_base/{run_id}/` 路径，首次调用时创建目录（使用 `exist_ok=True` 防止并发创建冲突）
  - `execute(program: str, args: list[str], run_id: uuid.UUID, cwd: str = ".") -> SandboxResult`：核心执行方法
    - 命令校验（调用 validators）
    - 创建容器（挂载 workspace、资源限制、安全加固）
    - 启动 → 等待（带超时）→ 获取输出 → 清理
    - 返回 `SandboxResult(exit_code, stdout, stderr)`
  - `cleanup_workspace(run_id: uuid.UUID)`：清理 workspace 目录
  - `cleanup_orphan_containers()`：清理遗留的沙箱容器
  - Docker 不可达时 execute 返回 stub 结果（与 P4 行为一致）。**fallback 粒度细化**：sandbox.read_file 和 sandbox.list_files 只读宿主机文件系统，不依赖 Docker，始终正常工作。只有 sandbox.execute_command 需要回退到 stub。sandbox.write_file 也直接写宿主机，不需要 Docker
- **workspace 路径解析**：`sandbox_workspace_base` 默认值 `"sandbox/workspaces"` 是相对路径，SandboxExecutor 初始化时通过 `Path(__file__).resolve().parents[N]` 模式（类似 docs_tools.py 的 `_DOCS_BASE_DIR`）将其解析为绝对路径，确保不依赖进程工作目录
- `validators.py`：
  - `validate_command(program: str, args: list[str]) -> str | None`：校验命令安全性，返回错误信息或 None
    - program allowlist：`{"python", "pip", "node", "npm", "npx", "ls", "cat", "head", "tail", "pytest"}`
    - args blocklist 模式：`rm -rf`、`curl`、`wget`、`sudo`、`ssh`、`..`、`/etc`、`/var`
  - `validate_path(file_path: str, workspace: Path) -> Path`：校验路径安全性（复用 docs_tools 模式）
    - 检查 `..`
    - `realpath` 解析
    - `is_relative_to(workspace)` 验证
- `SandboxResult` dataclass：`exit_code: int`、`stdout: str`、`stderr: str`
- 容器安全配置：`network_mode="none"`、`cap_drop=["ALL"]`、`security_opt=["no-new-privileges"]`、`read_only=True`、`user="1000:1000"`、`pids_limit=64`、`tmpfs` 临时目录。**环境变量隔离**：容器创建时显式设置 `environment={}`（空字典），不传递任何宿主机环境变量到容器中（R7 密钥注入防护）。如果需要传递配置，只传递安全白名单变量
- 容器标签：`{"sandbox": "true", "run_id": str(run_id)}`，便于清理和排查
- **容器生命周期异常处理**：execute() 方法使用 try/finally 块，finally 中确保 `container.remove(force=True, v=True)`。超时异常处理中先调用 `container.kill()` 再 remove()。所有异常路径都保证容器被清理，防止泄漏

**Patterns to follow:**
- `apps/api/app/tools/docs_tools.py` — 路径遍历防护（`..` 检查 + `realpath` + `is_relative_to`）
- `apps/api/app/tools/registry.py` — 结构化错误返回模式（ToolError）
- `apps/api/app/core/config.py` — Pydantic Settings 模式

**Test scenarios:**
- Happy path: `validate_command("python", ["-m", "pytest"])` 返回 None（允许）
- Happy path: `validate_command("python", ["script.py"])` 返回 None
- Error path: `validate_command("rm", ["-rf", "/"])` 返回错误信息（blocklist）
- Error path: `validate_command("curl", ["http://example.com"])` 返回错误信息（blocklist）
- Error path: `validate_command("unknown_program", [])` 返回错误信息（不在 allowlist）
- Happy path: `validate_path("test.py", workspace)` 返回合法的 Path 对象
- Error path: `validate_path("../../etc/passwd", workspace)` 拒绝（路径越界）
- Error path: `validate_path("subdir/../../../etc/shadow", workspace)` 拒绝
- Happy path: SandboxExecutor.execute() 在 mock Docker client 下返回正确结果
- Error path: 容器非零退出码时 SandboxResult 包含 stderr
- Error path: 容器超时时返回超时错误
- Edge case: Docker daemon 不可达时 fallback 到 stub 模式

**Verification:**
- `pytest tests/test_sandbox_executor.py` 全部通过
- 命令校验拦截所有 origin 文档列出的危险命令
- 路径校验拒绝所有越界路径

- [ ] **Unit 2: 真实 Sandbox 工具实现**

**Goal:** 替换 P4 stub 工具为真实 Docker 执行，新增 read_file 和 list_files 工具，写入 SandboxArtifact。

**Requirements:** R4, R8, R9, R10, R11, R13, R15

**Dependencies:** Unit 1

**Files:**
- Modify: `apps/api/app/tools/sandbox_tools.py`（替换 stub、新增工具、更新 timeout_ms 从 5000 改为 35000）
- Modify: `apps/api/app/tools/__init__.py`
- Modify: `apps/api/app/graph/nodes.py`（call_tools 中写入 SandboxArtifact）
- Modify: `apps/api/app/graph/supervisor_nodes.py`（execute_task 入口处设置 contextvars run_id）
- Test: `apps/api/tests/test_sandbox_tools.py`
- Test: `apps/api/tests/test_tools_impl.py`（更新现有 stub 测试）

**Approach:**
- `sandbox_tools.py`：替换 stub 函数体，保持工具名和 input_schema 不变
  - `sandbox_write_file(file_path, content, run_id)`：
    - 调用 `validate_path(file_path, workspace)` 校验路径
    - 写入宿主机 workspace 目录
    - 通过 registry 的 session 参数（从 config 传入）写入 SandboxArtifact
    - 返回 `"file written: {file_path}"`
  - `sandbox_execute_command(program, args, run_id)`：
    - 调用 `validate_command(program, args)` 校验命令
    - 调用 `executor.execute(program, args, run_id)` 在容器中执行
    - 返回 `"exit_code: {code}\n{stdout}\n{stderr}"`
  - 新增 `sandbox_read_file(file_path, run_id)`：
    - 调用 `validate_path(file_path, workspace)` 校验路径
    - 读取宿主机 workspace 文件内容
    - 返回文件内容字符串
  - 新增 `sandbox_list_files(run_id)`：
    - 列出 workspace 目录下所有文件（递归）
    - 返回格式化文件列表字符串
  - 注册新工具：`sandbox.read_file`（allowed_callers={"builder", "reviewer"}）、`sandbox.list_files`（allowed_callers={"builder", "reviewer"}）
  - 更新 description：去掉"P4 stub"字样，描述真实功能
  - 工具函数需要获取 `run_id`：通过 registry 的 execute_tool 机制传递，或从工具函数的调用上下文获取。最简方案：sandbox 工具函数从 config.configurable 获取 run_id（与 session/caller 同级注入）。但如果 registry.execute_tool 不支持 config 传递，则需要替代方案——使用 module-level `_current_run_id` context variable（`contextvars.ContextVar`）在 execute_task 进入子 Agent 时设置
- **run_id 传递机制**：使用 `contextvars.ContextVar[str]`（存储 str 类型，与现有 configurable 中的 run_id 一致）在 supervisor_nodes.py 的 execute_task 中设置当前 run_id，sandbox 工具函数读取。需要时通过 `uuid.UUID(run_id_str)` 转换。这避免了修改 registry 的 execute_tool 接口
- **sandbox.read_file 和 sandbox.list_files 不依赖 Docker**：这两个工具只读取宿主机文件系统，即使 Docker 不可用也应正常工作。只有 sandbox.execute_command 在 Docker 不可用时回退到 stub
- **ACL 双层同步**：`allowed_callers`（工具注册）和 `AgentConfig.allowed_tools`（Agent 定义）必须保持同步——两者是纵深防御关系，修改一处必须同步更新另一处
- SandboxArtifact 写入：sandbox_write_file 成功后，通过 contextvars 获取 session（或在 call_tools 中检测 sandbox.write_file 调用后写入）。最简方案：在 call_tools 节点中，检测 tool_name 以 "sandbox.write_file" 开头时，自动写入 SandboxArtifact（与 tool_call 记录同一事务）
- `__init__.py`：确保 sandbox_tools 导入触发注册（可能已有）

**Patterns to follow:**
- `apps/api/app/tools/docs_tools.py` — 工具定义和注册模式
- `apps/api/app/tools/sandbox_tools.py` — 现有 stub 接口签名（保持一致）
- `apps/api/app/graph/nodes.py` — call_tools 中的 DB 持久化模式

**Test scenarios:**
- Happy path: sandbox_write_file("test.py", "print('hello')") 在 workspace 中创建文件
- Happy path: sandbox_execute_command("python", ["--version"]) 返回 exit_code 和 stdout
- Happy path: sandbox_read_file("test.py") 返回文件内容
- Happy path: sandbox_list_files() 返回 workspace 文件列表
- Error path: sandbox_write_file("../../etc/passwd", "hack") 路径越界被拦截
- Error path: sandbox_execute_command("rm", ["-rf", "/"]) 危险命令被拦截
- Error path: 非法 caller 调用 sandbox 工具返回 PERMISSION_DENIED
- Integration: write_file + read_file 往返测试（写入后能读取相同内容）
- Integration: SandboxArtifact 在 write_file 后正确写入 DB

**Verification:**
- `pytest tests/test_sandbox_tools.py tests/test_tools_impl.py` 全部通过
- `registry.get_tools_for_caller("builder")` 返回 4 个 sandbox 工具
- `registry.get_tools_for_caller("reviewer")` 返回 sandbox.read_file + sandbox.list_files

- [ ] **Unit 3: Agent 权限更新与 Docker 镜像**

**Goal:** 扩展 Reviewer Agent 工具权限，创建沙箱 Docker 镜像，更新 Agent 定义。

**Requirements:** R12, R14

**Dependencies:** Unit 2

**Files:**
- Modify: `apps/api/app/agents/definitions.py`（REVIEWER_CONFIG、BUILDER_CONFIG）
- Create: `infra/sandbox/Dockerfile`（构建命令作为注释写在 Dockerfile 内）
- Test: `apps/api/tests/test_agent_definitions.py`（更新权限断言）

**Approach:**
- `definitions.py`：
  - BUILDER_CONFIG.allowed_tools 更新为 `{"sandbox.write_file", "sandbox.execute_command", "sandbox.read_file", "sandbox.list_files"}`
  - REVIEWER_CONFIG.allowed_tools 更新为 `{"docs.read", "sandbox.read_file", "sandbox.list_files"}`
  - REVIEWER_CONFIG.system_prompt 更新：添加"使用 sandbox.read_file 和 sandbox.list_files 检查 Builder 在沙箱中生成的代码和测试结果"
- `infra/sandbox/Dockerfile`：
  - 基于 `python:3.11-slim`
  - 安装 pytest、pip 常用包
  - 创建非 root 用户（UID 1000）
  - 创建 /workspace 目录
  - 顶部注释包含构建命令：`docker build -t agent-harness-sandbox:latest .`
- **镜像选择说明**：`config.py` 默认使用 `python:3.11-slim`（开箱即用，但不含 pytest）。自定义镜像 `agent-harness-sandbox:latest` 包含 pytest 等工具，通过 `sandbox_docker_image` 配置项切换。快速开始用公共镜像，正式 Demo 用自定义镜像

**Patterns to follow:**
- `apps/api/app/agents/definitions.py` — 现有 AgentConfig 定义模式

**Test scenarios:**
- Happy path: REVIEWER_CONFIG.allowed_tools 包含 sandbox.read_file 和 sandbox.list_files
- Happy path: REVIEWER_CONFIG.allowed_tools 不包含 sandbox.write_file 和 sandbox.execute_command
- Happy path: BUILDER_CONFIG.allowed_tools 包含全部 4 个 sandbox 工具
- Integration: registry.get_tools_for_caller("reviewer") 返回的 sandbox 工具只有 read_file 和 list_files
- Regression: P4 现有测试仍通过

**Verification:**
- `pytest tests/test_agent_definitions.py` 全部通过
- P4 回归测试（test_supervisor_graph.py、test_supervisor_integration.py）通过

- [ ] **Unit 4: 集成测试与 Demo 验证**

**Goal:** 端到端验证 Docker Sandbox 在 Supervisor 多 Agent 流程中的正确性，确保 P4 回归。

**Requirements:** R4, R6, R8, R9, R10, R12, R14, R15

**Dependencies:** Unit 1, Unit 2, Unit 3

**Files:**
- Test: `apps/api/tests/test_sandbox_integration.py`
- Test: `apps/api/tests/test_sandbox_executor.py`（补充集成级测试）

**Approach:**
- `test_sandbox_integration.py`：
  - 测试完整 Supervisor 图流程（mock LLM + mock Docker client）
  - Builder 子 Agent 调用 sandbox.write_file 和 sandbox.execute_command
  - Reviewer 子 Agent 调用 sandbox.read_file 和 sandbox.list_files
  - 验证 tool_calls 表有 sandbox 工具的审计记录
  - 验证 SandboxArtifact 表有 Builder 写入的文件记录
  - 验证 Reviewer ACL：不能调用 sandbox.write_file
  - P4 回归：SUPERVISOR_MODE="" 时仍使用 P3 单 ReAct 路径
  - Docker 不可达集成测试：mock Docker 不可达时，完整 Supervisor 流程仍正常运行（sandbox.write_file 和 sandbox.read_file 走宿主机 I/O 正常工作，sandbox.execute_command 回退到 stub）
- Mock Docker client 策略：在测试中 patch `docker.from_env()` 返回 mock client，模拟容器创建、启动、等待、日志获取

**Patterns to follow:**
- `apps/api/tests/test_supervisor_integration.py` — Worker 集成测试模式
- `apps/api/tests/test_supervisor_graph.py` — Supervisor 图 mock LLM 测试模式

**Test scenarios:**
- Integration: 完整 Supervisor 流程（plan → builder → reviewer），builder 写文件、执行命令，reviewer 读取文件
- Integration: tool_calls 表记录 sandbox 工具调用，包含 input_json（program、args）
- Integration: sandbox_artifacts 表记录写入的文件，包含 file_path、language
- Error path: Builder 尝试危险命令时 tool_calls 表记录 error_code="UNSAFE_COMMAND"
- Error path: Reviewer 尝试 sandbox.write_file 时返回 PERMISSION_DENIED
- Regression: P4 全部测试仍通过
- Regression: P3 单 ReAct 模式仍通过
- Integration: Docker daemon 不可达时完整 Supervisor 流程仍能正常运行（R15 验证）

**Verification:**
- `pytest tests/test_sandbox_integration.py` 全部通过
- `pytest apps/api/tests/` 全部通过（P3 + P4 + P5 回归）
- Demo：SUPERVISOR_MODE=enabled + Docker daemon 运行，输入 "帮我写一个 Python 二分查找"，Builder 在容器中生成文件并运行 pytest

## System-Wide Impact

- **Interaction graph:** sandbox_tools.py 替换 stub 实现为真实 Docker 执行。definitions.py 扩展 Reviewer 和 Builder 工具权限。新增 `apps/api/app/sandbox/` 模块。不修改 Supervisor 图拓扑、Worker 分支逻辑或 API 端点
- **Error propagation:** Docker 执行失败（超时、非零退出码、容器不可达）返回 ToolError 给 LLM，LLM 可决定重试或调整策略。Docker daemon 不可达时 fallback 到 stub 模式。不传播到 Supervisor 图层面
- **State lifecycle risks:** sandbox 容器是临时的（create → execute → remove），不留长驻状态。workspace 目录在 run 完成后保留（供 Reviewer 和前端查看）。SandboxArtifact 在 write_file 后立即 commit
- **API surface parity:** 不新增 API 端点。现有 SSE 事件流自动包含 sandbox 工具事件（tool.call / tool.result）
- **Integration coverage:** test_sandbox_executor.py 测试执行器核心逻辑。test_sandbox_tools.py 测试工具函数。test_sandbox_integration.py 测试完整 Supervisor 图 + Docker 流程
- **Unchanged invariants:** P3 单 ReAct 路径、P4 Supervisor 图拓扑、mock_agent 回退、cancel 逻辑、Tasks API 均不变。ToolRegistry 的现有方法不变

## Risks & Dependencies

| Risk | Mitigation |
|------|------------|
| Docker daemon 不在开发机上运行 | fallback 到 stub 模式，log warning。CI 环境需安装 Docker |
| 沙箱容器泄露（异常退出未清理） | 容器带 label `sandbox=true`，启动时清理孤儿容器 |
| 容器执行超时导致 Worker 阻塞 | 双层超时：容器 30s + registry timeout_ms 35s |
| python:3.11-slim 镜像首次拉取慢 | 镜像预拉取或在 infra/sandbox/ 下提供自定义 Dockerfile |
| P4 回归被 P5 破坏 | sandbox_tools.py 保持相同工具名和 input_schema，只替换函数体 |
| SandboxArtifact 大文件 content 膨胀 | 实现时对 content 设置截断上限（如 100KB） |
| run_id 传递到 sandbox 工具的复杂度 | 使用 contextvars 模式，不修改 registry 接口 |

## Documentation / Operational Notes

- Docker daemon 必须在运行，否则 sandbox 工具自动 fallback 到 stub 模式（与 P4 行为一致）
- 首次运行前需拉取镜像：`docker pull python:3.11-slim`（开箱即用），或构建自定义镜像：`docker build -t agent-harness-sandbox:latest infra/sandbox/`（包含 pytest 等工具）。通过 `sandbox_docker_image` 配置项选择
- sandbox_enabled=False 时全局禁用 Docker 沙箱，使用 stub 模式
- workspace 目录位置：`sandbox/workspaces/{run_id}/`，run 完成后保留供查看
- 容器命名规范：`sandbox-{run_id}-{uuid8}`，可通过 `docker ps --filter label=sandbox` 查看活跃容器
- 清理所有沙箱容器：`docker ps -q --filter label=sandbox | xargs -r docker rm -f`
- Reviewer 权限：sandbox.read_file + sandbox.list_files（只读），sandbox.write_file 和 sandbox.execute_command 仅 builder 可用
- P5 不修改 docker-compose.yml，沙箱容器由 Docker SDK 动态创建和销毁
- Demo 验证：启动 Worker（SUPERVISOR_MODE=enabled + Docker daemon 运行），输入 "帮我写一个 Python 二分查找"，观察 Builder 在容器中写文件和运行测试

## Sources & References

- **Origin document:** [docs/分阶段执行文档.md](docs/分阶段执行文档.md) (Section 7)
- **P4 plan (completed):** [docs/plans/2026-05-26-005-feat-p4-supervisor-subagent-team-plan.md](docs/plans/2026-05-26-005-feat-p4-supervisor-subagent-team-plan.md)
- **PRD 安全约束:** [docs/Study-PRD.md](docs/Study-PRD.md) (SANDBOX-1/2/3)
- Existing stub tools: `apps/api/app/tools/sandbox_tools.py`
- Path guard reference: `apps/api/app/tools/docs_tools.py`
- SandboxArtifact model: `apps/api/app/models/sandbox_artifact.py`
- AgentRun.sandbox_path: `apps/api/app/models/agent_run.py`
