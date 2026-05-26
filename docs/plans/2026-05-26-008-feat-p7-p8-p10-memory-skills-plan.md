---
title: "feat: P7 短期记忆 + P8 长期记忆 + P10 Skills System"
type: feat
status: completed
date: 2026-05-26
origin: docs/分阶段执行文档.md (Section 9: P7, Section 10: P8, Section 12: P10)
---

# P7 + P8 + P10: 短期记忆与上下文管理 / 长期记忆与 pgvector / Skills System

## Overview

本计划合并 P7（短期记忆与上下文管理）、P8（长期记忆与 pgvector）、P10（Skills System）三个阶段。P8 依赖 P7 的 agent_messages 持久化和 context budget 机制，P10 独立但同属"Agent 智能能力"层。内部执行顺序为 P7 → P8（链式依赖），P10 可与 P8 并行开发。

P7 核心是将 ReAct 和 Supervisor 图中的消息流持久化到 agent_messages 表，实现 per-Agent scratchpad、token 估算的 context budget、80% 预算触发的 summarizer node、以及通过 thread_id 实现的 checkpoint resume。

P8 核心是实现 Memory Agent 提炼长期记忆提案（pending_approval）、用户审批后 embedding 写入 pgvector、下次 run 启动时的混合检索召回。

P10 核心是实现 skills 目录结构、SKILL.md frontmatter 元数据读取、渐进式加载（启动读元数据、匹配时加载全文）、Supervisor 意图匹配逻辑。

## Problem Frame

P0-P5 已建立的 Agent Runtime 能跑通"用户目标 → Supervisor 拆解 → 子 Agent 执行 → 结果汇总"的完整链路，但存在三个关键短板：

1. **消息不持久化**：子 Agent 的 messages 仅存在于内存中的 LangGraph state，run 结束后丢失。无法跨 run 恢复上下文，也无法为 Memory Agent 提供原始素材。
2. **无上下文管理**：长任务中子 Agent（尤其是 Research）可能产生大量文本，不断追加到 messages 列表中，最终超出 LLM context window 导致质量下降甚至失败。
3. **无长期记忆**：每次 run 都是"白纸一张"，用户的偏好（如中文 Docstring）、项目的经验教训无法跨 session 保留。
4. **无 Skill 注入**：Agent 的 system prompt 是硬编码的，无法根据任务类型动态加载领域经验（如 LangGraph 项目模板、代码审查规范）。

这三个问题形成递进关系：P7 持久化消息 → P8 基于 trace 提炼长期记忆 → P10 让 Agent 更聪明地匹配任务。合并计划可以确保数据流和接口设计的一致性（参见 origin Section 9.1-9.6, 10.1-10.7, 12.1-12.7）。

## Requirements Trace

### P7: 短期记忆与上下文管理
- R1. agent_messages 持久化：每轮 human/ai/system/tool 消息写入 agent_messages 表（参见 origin Section 9.4 验收项"消息持久化"）
- R2. per-Agent scratchpad：每个子 Agent 拥有独立的消息空间，Supervisor 只接收子 Agent 的 output_summary（参见 origin Section 9.4 验收项"上下文隔离"）
- R3. context_budget：基于 token 估算，当消息总量超过预算 80% 时触发 summarizer（参见 origin Section 9.4 验收项"budget"）
- R4. summarizer node：将旧消息压缩为摘要，摘要被后续节点读取（参见 origin Section 9.4 验收项"summary"）
- R5. checkpoint resume via thread_id：中断后使用同一 thread_id 恢复执行（参见 origin Section 9.4 验收项"resume"）

### P8: 长期记忆与 pgvector
- R6. Memory Agent 提炼记忆提案，状态为 pending_approval（参见 origin Section 10.5 验收项"proposal"）
- R7. 用户审批后才 active，前端可查看、审批、禁用记忆（参见 origin Section 10.5 验收项"approval"和"UI"）
- R8. embedding 写入 pgvector，memory_embeddings 有向量（参见 origin Section 10.5 验收项"embedding"）
- R9. 混合检索：下一次 run 启动时能召回相关记忆并注入 Supervisor context（参见 origin Section 10.5 验收项"retrieval"）
- R10. 记忆类型支持 EPISODIC/SEMANTIC/PROCEDURAL/USER_PREFERENCE（参见 origin Section 10.3 记忆类型表）
- R11. 去重：重复记忆不会无限写入（参见 origin Section 10.5 验收项"dedup"）

### P10: Skills System
- R12. SKILL.md frontmatter 元数据读取，启动时加载所有 Skill 元数据（参见 origin Section 12.5 验收项"metadata"）
- R13. 渐进式加载：未命中的 Skill 不进入 prompt（参见 origin Section 12.5 验收项"progressive loading"）
- R14. Supervisor 根据任务 intent 匹配 skill（参见 origin Section 12.5 验收项"match"）
- R15. Skills 目录只读，Agent 无法修改 SKILL.md（参见 origin Section 12.5 验收项"read-only"）
- R16. 记录本次 run 使用了哪些 skill（参见 origin Section 12.5 验收项"trace"）

## Scope Boundaries

- **不做**：Next.js 前端页面开发（Memory UI、Skills UI 属于 P6 范围，本计划仅提供后端 API）
- **不做**：LangSmith/OpenTelemetry 可观测性集成（属于 P12）
- **不做**：Evaluation System（属于 P11）
- **不做**：MCP Server 暴露记忆和 Skill 资源（属于 P9）
- **不做**：并行子 Agent 执行（继续沿用 P4 顺序执行模式）
- **延后**：跨用户记忆共享（当前仅支持 user scope）
- **延后**：记忆过期和自动清理策略
- **延后**：Skill 版本管理和热更新

## Context & Research

### Relevant Code and Patterns

- `apps/api/app/graph/supervisor_nodes.py` — Supervisor 图节点，`execute_task()` 中子 Agent 的消息流当前仅在内存 ReActState 中，P7 需在此处插入消息持久化和 context budget 检查
- `apps/api/app/graph/supervisor_state.py` — `SupervisorState(MessagesState)` 当前字段：run_id, tasks, current_task_index, retry_count, iteration_count, sequence_counter。P7 需扩展 context_budget_used 和 scratchpad_summary 字段
- `apps/api/app/graph/nodes.py` — `call_model()` 和 `call_tools()` 是消息产生的核心节点，P7 需在消息产生后触发 agent_messages 写入
- `apps/api/app/models/agent_message.py` — `AgentMessage` 模型已定义 MessageRole(human/ai/system/tool)、run_id、task_id、content、agent_name、metadata_json 字段，P7 直接使用无需迁移
- `apps/api/app/models/memory_item.py` — `MemoryItem` 模型已定义 MemoryScope(user/project/agent/procedural)、MemoryType(episodic/semantic/procedural/user_preference)、MemoryStatus(pending_approval/active/disabled)、importance、confidence、source_summary 字段，P8 直接使用
- `apps/api/app/models/memory_embedding.py` — `MemoryEmbedding` 模型已定义 memory_item_id(unique)、embedding VECTOR(1536)、embedding_model 字段，P8 直接使用
- `apps/api/app/tools/memory_tools.py` — `memory.search_stub` 是 stub 实现，P8 将替换为真实的 pgvector 检索
- `apps/api/app/tools/registry.py` — `ToolRegistry` 单例模式，P8 新增 memory.write_proposal 工具、P10 新增 skill.load 工具
- `apps/api/app/agents/definitions.py` — `AGENT_REGISTRY` 和 `AgentConfig`，P7 需扩展 AgentConfig 添加 context_budget 字段，P8 需升级 Memory Agent 为非 stub
- `apps/api/app/worker/tasks.py` — `_run_with_supervisor()` 入口，P7 需传入 thread_id，P8 需在 run 完成后触发 Memory Agent，P10 需在 plan_tasks 前执行 skill matching
- `apps/api/app/api/runs.py` — FastAPI 路由，P8 需新增 memory approval API
- `apps/api/app/core/config.py` — Settings，P7/P8 需新增 embedding 相关配置
- `skills/` — 目录结构已创建（langgraph-project/、code-review/、memory-consolidation/），但 SKILL.md 文件尚不存在
- `apps/api/app/db/base.py` — `uuid_pk`、`timestamp_default`、`timestamp_updated` 通用类型别名

### Institutional Learnings

- RunnableConfig 注入模式：`llm`、`session`、`run_id`、`caller`、`event_bus` 通过 `config["configurable"]` dict 传入，不污染图状态（P3/P4 实践）
- DB 写入失败不阻断推理：try/except 捕获、log 警告、继续返回结果（mock_agent + call_tools 模式）
- lazy import 避免循环依赖（tasks.py 模式）
- 模块级单例导出模式（event_bus、registry、react_graph）
- 全局 sequence 计数器确保事件序列号唯一（P3 bug 修复经验）
- ChatOpenAI + DashScope `base_url` 参数兼容性已验证
- 中文 Docstring 和注释规范（CLAUDE.md 要求）

### External References

- LangGraph Checkpoint 持久化：使用 `MemorySaver` 或 `SqliteSaver`/`PostgresSaver` 实现跨 invoke 的状态恢复
- pgvector 混合检索：`<=>` 余弦距离操作符 + metadata 过滤条件组合
- OpenAI Embedding API：`text-embedding-3-small` 输出 1536 维向量
- LangChain Token 估算：`get_num_tokens_from_messages()` 方法

## Key Technical Decisions

- **决策：P7 token 估算使用 langchain 的 `get_num_tokens_from_messages()` 而非 tiktoken 直接调用**。理由：与 LangChain 生态一致，ChatOpenAI 实例自带 tokenizer，无需引入额外依赖。
- **决策：P7 summarizer 作为独立图节点而非工具**。理由：summarizer 需要在 call_model 之前拦截检查 budget，作为节点可以自然地插入图拓扑中，且不影响 LLM 的工具选择逻辑。
- **决策：P7 context_budget 设为 AgentConfig 的属性而非全局常量**。理由：不同 Agent 的 token 需求不同（Research 可能产生大量文本，Builder 较少），按 Agent 粒度配置更灵活。
- **决策：P8 embedding 使用 OpenAI text-embedding-3-small（1536 维）**。理由：memory_embeddings 表已定义 VECTOR(1536)，且该模型性价比较高。支持通过 settings 配置 base_url 兼容 DashScope 等服务。
- **决策：P8 记忆去重使用 embedding 余弦相似度（阈值 0.95）+ 内容哈希双重策略**。理由：纯内容哈希无法捕获语义重复，纯 embedding 相似度可能误判，双重策略降低误判率。
- **决策：P10 SKILL.md 使用 YAML frontmatter + Markdown body 格式**。理由：与 Hugo/Jekyll 等静态站点一致，Python 有成熟的 frontmatter 解析库（python-frontmatter），且 Markdown body 可直接注入 prompt。
- **决策：P10 意图匹配使用 LLM 而非关键词匹配**。理由：Skill 元数据中的 keywords 仅用于粗筛，最终匹配由 Supervisor LLM 在 plan_tasks 时判断，避免硬编码匹配规则。
- **决策：P7 Checkpoint 使用 LangGraph PostgresSaver 而非自定义实现**。理由：PostgresSaver 是 LangGraph 官方持久化方案，与 `thread_id` 机制原生集成，避免重复造轮子。
- **决策：P8 Memory Agent 在 Supervisor 图的 summarize 节点之后作为新节点执行**。理由：需要所有子 Agent 的 output_summary 作为输入素材，与 summarize 的输入数据完全相同，无需额外查询。

## Open Questions

### Resolved During Planning

- **P8 Memory Agent 的调度时机**：在 Supervisor 图的 summarize 之后增加 `consolidate_memory` 节点，run 完成后自动执行。生成的 proposals 为 pending_approval 状态，不阻塞 run 完成。
- **P7 与 P8 的消息格式兼容性**：P7 的 agent_messages 写入逻辑需同时服务于 P8 的 Memory Agent 读取。统一使用 `AgentMessage.content` 字段存储消息文本，`metadata_json` 存储 tool_call 等结构化数据。
- **P10 Skill 注入点**：在 Supervisor 的 `plan_tasks` 节点中，plan 生成前先加载匹配的 skill 内容注入到 LLM 的 system prompt 中。

### Deferred to Implementation

- **embedding 服务的并发限流**：OpenAI embedding API 有 RPM 限制，具体限流策略需在实现时根据实际使用量确定。初步方案是串行 embedding，单条记忆生成时间在可接受范围内。
- **context_budget 的具体 token 数**：默认值设为 4000（约为 GPT-4o 128K 的 3%），实际需根据模型和 Agent 角色调整，作为 AgentConfig 的参数可灵活配置。
- **记忆去重的相似度阈值**：0.95 是初始值，需在实现后通过实测调整。过高会导致漏去重，过低会误合并不相关记忆。
- **LangGraph PostgresSaver 的数据库连接**：需要独立的数据库连接池（与 SQLAlchemy 分离），具体配置在实现时确定。

## High-Level Technical Design

> *本节描述方案的整体架构和各组件之间的关系，作为方向性指导而非实现规格说明。实现时应以此为参考，但具体细节可在实现时调整。*

### 数据流总览

```
用户输入 goal
  → FastAPI 创建 Run（生成 thread_id）
  → Celery Worker 启动
  → Memory Retrieval（从 pgvector 召回相关记忆注入 context）
  → Skill Matching（根据 goal 匹配 skill，加载内容注入 prompt）
  → Supervisor plan_tasks（拆解任务，注入记忆和 skill）
  → 子 Agent ReAct 循环（消息持久化到 agent_messages，budget 检查 + summarize）
  → summarize（汇总报告）
  → consolidate_memory（Memory Agent 生成 pending_approval 提案）
  → Run 完成
  → 用户审批记忆 → embedding 写入 pgvector
```

### P7 图拓扑扩展

```
execute_task（子 Agent ReAct）
  内部扩展：
    call_model → persist_messages → check_budget
      ├── 预算 < 80%：继续
      └── 预算 >= 80%：summarize_old → 继续（用 summary 替换旧消息）
```

### P7 + P8 图拓扑

```
START → plan_tasks → execute_task → ... → execute_task
  → should_continue_tasks → should_retry → summarize
  → consolidate_memory → END
```

### P10 Skill 数据流

```
skills/
  langgraph-project/SKILL.md  → frontmatter 解析 → SkillMetadata(name, keywords, description)
  code-review/SKILL.md         → frontmatter 解析 → SkillMetadata(...)

启动时：SkillLoader.scan() → metadata_registry: dict[str, SkillMetadata]
plan_tasks 时：
  1. 粗筛：goal 与每个 SkillMetadata.keywords 做集合交集
  2. 精筛：将粗筛结果 + goal 传给 LLM，由 LLM 判断需要哪些 skill
  3. 加载：对命中的 skill 调用 SkillLoader.load_full(skill_name) 读取全文
  4. 注入：skill 全文追加到 plan_tasks 的 system prompt 中
```

## Implementation Units

依赖关系图：

```mermaid
graph TB
    U1["Unit 1: 消息持久化服务"]
    U2["Unit 2: Context Budget + Summarizer"]
    U3["Unit 3: Checkpoint Resume via thread_id"]
    U4["Unit 4: Embedding 服务 + 记忆检索"]
    U5["Unit 5: Memory Agent + Approval API"]
    U6["Unit 6: Skills 目录 + Loader + Matcher"]
    U7["Unit 7: Supervisor 图集成（全链路）"]

    U1 --> U2
    U2 --> U3
    U1 --> U4
    U4 --> U5
    U6 --> U7
    U3 --> U7
    U5 --> U7
```

- [ ] **Unit 1: 消息持久化服务（P7）**

**目标：** 将 ReAct 和 Supervisor 图中的消息流写入 agent_messages 表，为 P7 summarizer 和 P8 Memory Agent 提供数据基础。

**需求：** R1, R2

**依赖：** 无（agent_messages 表和 AgentMessage 模型已存在）

**文件：**
- 创建: `apps/api/app/memory/message_persistence.py`
- 修改: `apps/api/app/graph/nodes.py`
- 修改: `apps/api/app/graph/supervisor_nodes.py`
- 测试: `apps/api/tests/test_message_persistence.py`

**方法：**
- 创建 `MessagePersistenceService` 服务类，封装消息写入逻辑。接收消息列表（BaseMessage 子类）、run_id、task_id、agent_name，按角色分类（human/ai/system/tool）写入 agent_messages 表
- 在 `call_model` 返回后调用 `persist_messages`，将 AIMessage 写入
- 在 `call_tools` 中每个 ToolMessage 产生后写入
- 在 `execute_task` 中子 Agent 的 SystemMessage 和 HumanMessage 写入
- 写入失败仅记录警告，不阻断推理（遵循已有 best-effort DB 写入模式）
- 每条消息的 metadata_json 存储 tool_call_id、tool_name 等额外信息

**遵循的模式：**
- `apps/api/app/graph/nodes.py` — `_publish_agent_step()` 的 try/except best-effort 写入模式
- `apps/api/app/models/agent_message.py` — MessageRole 枚举和 AgentMessage 模型

**测试场景：**
- Happy path: call_model 产生 AIMessage 后写入 agent_messages，role="ai"
- Happy path: call_tools 产生 ToolMessage 后写入 agent_messages，role="tool"
- Happy path: execute_task 中 SystemMessage + HumanMessage 写入，agent_name 正确
- Edge case: 空消息列表不触发写入
- Edge case: content 超长消息正常写入（不截断）
- Error path: DB 写入失败时仅记录警告，不抛异常
- Integration: 完整 ReAct 循环后 agent_messages 表包含 human → ai → tool → ai 四条记录

**验证：**
- ReAct 图执行后，agent_messages 表包含按时间排序的消息记录，每条记录的 role、agent_name、run_id、task_id 正确

---

- [ ] **Unit 2: Context Budget 与 Summarizer Node（P7）**

**目标：** 实现基于 token 估算的 context budget 机制，当消息超过预算 80% 时自动触发 summarizer 压缩旧消息。

**需求：** R3, R4

**依赖：** Unit 1

**文件：**
- 创建: `apps/api/app/memory/context_budget.py`
- 创建: `apps/api/app/memory/summarizer.py`
- 修改: `apps/api/app/agents/definitions.py`
- 修改: `apps/api/app/graph/supervisor_nodes.py`
- 测试: `apps/api/tests/test_context_budget.py`
- 测试: `apps/api/tests/test_summarizer.py`

**方法：**
- 在 `AgentConfig` 中新增 `context_budget` int 字段（默认 4000 tokens），为每个 Agent 定义独立的 token 预算
- 创建 `estimate_tokens(messages: list[BaseMessage]) -> int` 函数，使用 `llm.get_num_tokens_from_messages()` 估算
- 创建 `check_budget(messages, budget) -> bool` 函数，返回是否超过 80% 阈值
- 创建 `SummarizerService.summarize(messages: list[BaseMessage], llm) -> str` 函数，调用 LLM 将旧消息压缩为摘要
- 在 `execute_task` 的 ReAct 循环中，每次 `call_model` 前检查 budget：
  - 不超预算：正常传递全部 messages
  - 超预算：调用 summarizer 压缩旧消息（保留最近 2 轮），用 summary 替换旧消息
- summary 作为 SystemMessage 插入 messages 开头（SystemMessage + Summary + 最近消息）
- summary 内容同时写入 agent_messages（role=system，metadata_json 标记 type=summary）

**遵循的模式：**
- `apps/api/app/graph/nodes.py` — call_model 的 LLM 调用模式
- `apps/api/app/agents/definitions.py` — AgentConfig dataclass 模式

**测试场景：**
- Happy path: estimate_tokens 对空消息列表返回 0
- Happy path: estimate_tokens 对 5 条消息返回合理的 token 数
- Happy path: check_budget 在 tokens < 80% 时返回 False
- Happy path: check_budget 在 tokens >= 80% 时返回 True
- Happy path: summarize 将 10 条旧消息压缩为 1 条 summary（token 数显著减少）
- Edge case: 消息数为 0 或 1 时不触发 summarize
- Edge case: summarize 后最近 2 轮消息保留不变
- Integration: 完整 ReAct 循环中 budget 超限后自动压缩，后续 LLM 调用使用压缩后的消息

**验证：**
- 构造大量消息的 ReAct 循环，当 tokens 超过预算 80% 时，agent_messages 中出现 type=summary 的 system 消息，且后续 LLM 调用的 messages 列表长度明显减少

---

- [ ] **Unit 3: Checkpoint Resume via thread_id（P7）**

**目标：** 使用 LangGraph PostgresSaver 实现 checkpoint 持久化，支持通过 thread_id 恢复中断的 Run。

**需求：** R5

**依赖：** Unit 2

**文件：**
- 创建: `apps/api/app/memory/checkpoint.py`
- 修改: `apps/api/app/graph/supervisor_graph.py`
- 修改: `apps/api/app/graph/graph.py`
- 修改: `apps/api/app/worker/tasks.py`
- 修改: `apps/api/app/api/runs.py`
- 修改: `apps/api/app/core/config.py`
- 测试: `apps/api/tests/test_checkpoint.py`

**方法：**
- 在 Settings 中新增 `checkpoint_db_url` 配置（默认复用 database_url）
- 创建 `get_checkpointer()` 工厂函数，返回 `PostgresSaver` 实例（使用 psycopg 连接）
- 修改 `build_supervisor_graph()` 和 `build_react_graph()`，接受可选 checkpointer 参数，compile 时传入
- 修改 `_run_with_supervisor()` 和 `_run_with_graph()`，使用 `config={"configurable": {"thread_id": str(run.thread_id)}}` 传入 thread_id
- 修改 `create_run` API，生成 thread_id（UUID）并保存到 run.thread_id 字段
- 新增 `POST /api/runs/{run_id}/resume` 端点，使用同一 thread_id 重新 invoke 图
- Checkpoint 在每个图节点执行后自动保存，无需手动触发

**遵循的模式：**
- `apps/api/app/graph/graph.py` — build_react_graph 工厂模式
- `apps/api/app/worker/tasks.py` — _run_with_supervisor/config 注入模式
- `apps/api/app/api/runs.py` — create_run 和 cancel_run 的 API 模式

**测试场景：**
- Happy path: 创建 run 时自动生成 thread_id 并保存
- Happy path: graph.invoke 使用 thread_id 后 checkpoint 自动保存
- Happy path: 使用同一 thread_id 重新 invoke 图时，从 checkpoint 恢复状态
- Edge case: thread_id 为 None 时图正常执行（无 checkpoint）
- Error path: checkpoint_db_url 配置错误时不影响图的编译（仅影响运行时）

**验证：**
- 创建 Run 并执行到一半后中断，使用同一 thread_id resume 后能看到之前的状态

---

- [ ] **Unit 4: Embedding 服务与记忆检索（P8）**

**目标：** 实现 embedding 生成服务和基于 pgvector 的混合检索，为 Memory Agent 和 run 启动时的记忆召回提供基础设施。

**需求：** R8, R9, R10, R11

**依赖：** Unit 1（消息持久化提供 raw data）

**文件：**
- 创建: `apps/api/app/memory/embedding.py`
- 创建: `apps/api/app/memory/retrieval.py`
- 修改: `apps/api/app/core/config.py`
- 修改: `apps/api/app/tools/memory_tools.py`
- 测试: `apps/api/tests/test_embedding_service.py`
- 测试: `apps/api/tests/test_memory_retrieval.py`

**方法：**
- 在 Settings 中新增 `embedding_model`（默认 text-embedding-3-small）和 `embedding_dimensions`（默认 1536）
- 创建 `EmbeddingService` 类：封装 `langchain_openai.OpenAIEmbeddings`，提供 `embed_text(text: str) -> list[float]` 和 `embed_texts(texts: list[str]) -> list[list[float]]` 方法
- 创建 `MemoryRetrievalService` 类：
  - `search(query: str, scope: MemoryScope | None, top_k: int = 5) -> list[MemorySearchResult]`：先 embed query，再使用 pgvector `<=>` 余弦距离检索 + scope 过滤
  - `check_duplicate(content: str, threshold: float = 0.95) -> MemoryItem | None`：embed content 后检索相似度 > threshold 的已有记忆
- 替换 `memory.search_stub` 为真实的 `memory.search` 工具，调用 MemoryRetrievalService
- 新增 `memory.write_proposal` 工具（allowed_callers={"memory"}），写入 pending_approval 状态的 MemoryItem
- 使用 raw SQL 进行向量检索（SQLAlchemy + pgvector 操作符），不引入额外 ORM 扩展

**遵循的模式：**
- `apps/api/app/tools/memory_tools.py` — 工具注册模式
- `apps/api/app/models/memory_embedding.py` — VECTOR(1536) 字段
- `apps/api/app/core/config.py` — Settings 模式

**测试场景：**
- Happy path: embed_text 返回 1536 维浮点数组
- Happy path: embed_texts 批量嵌入返回正确数量的向量
- Happy path: search 检索到与 query 相关的 active 记忆
- Happy path: search 按 scope 过滤，仅返回匹配作用域的记忆
- Edge case: search 在无 active 记忆时返回空列表
- Edge case: check_duplicate 在无相似记忆时返回 None
- Happy path: check_duplicate 在相似度 > 0.95 时返回已有 MemoryItem
- Integration: 写入 MemoryItem + embedding 后 search 能检索到

**验证：**
- 调用 memory.search 工具能返回 pgvector 中的相关记忆，且结果按余弦距离排序

---

- [ ] **Unit 5: Memory Agent 与 Approval API（P8）**

**目标：** 实现 Memory Agent 在 run 完成后提炼长期记忆提案，以及前端审批记忆的 API 端点。

**需求：** R6, R7

**依赖：** Unit 4

**文件：**
- 创建: `apps/api/app/memory/consolidator.py`
- 修改: `apps/api/app/agents/definitions.py`
- 修改: `apps/api/app/graph/supervisor_nodes.py`
- 修改: `apps/api/app/graph/supervisor_graph.py`
- 创建: `apps/api/app/api/memory.py`
- 修改: `apps/api/app/main.py`
- 测试: `apps/api/tests/test_memory_consolidator.py`
- 测试: `apps/api/tests/test_memory_api.py`

**方法：**
- 升级 Memory Agent：从 AGENT_REGISTRY 中的 stub 升级为真实 Agent，system_prompt 定义记忆提炼规则（从 trace 中提取有价值的事实，分类为 EPISODIC/SEMANTIC/PROCEDURAL/USER_PREFERENCE）
- 创建 `MemoryConsolidatorService` 类：
  - `consolidate(run_id, session, llm) -> list[MemoryItem]`：读取 agent_messages + agent_events + tasks，调用 LLM 提炼记忆提案
  - 每条提案进行去重检查（check_duplicate），重复的不重复写入
  - 提案写入 memory_items 表，status=pending_approval
- 在 Supervisor 图中新增 `consolidate_memory` 节点（在 summarize 之后），调用 MemoryConsolidatorService
- 新增 FastAPI 路由 `apps/api/app/api/memory.py`：
  - `GET /api/memory/proposals` — 查询 pending_approval 状态的记忆提案
  - `GET /api/memory/items` — 查询 active 状态的记忆列表（支持按 scope 和 memory_type 过滤）
  - `POST /api/memory/items/{item_id}/approve` — 审批记忆，触发 embedding 写入，状态变为 active
  - `POST /api/memory/items/{item_id}/reject` — 拒绝记忆，状态变为 disabled
  - `GET /api/memory/items/{item_id}` — 查询单条记忆详情（含 embedding_model 等元信息）
- 注册 memory router 到 main.py

**遵循的模式：**
- `apps/api/app/api/runs.py` — FastAPI 路由模式（依赖注入、分页、异常处理）
- `apps/api/app/graph/supervisor_nodes.py` — 节点函数签名（state, config）-> dict 模式
- `apps/api/app/agents/definitions.py` — AgentConfig 和 AGENT_REGISTRY 模式

**测试场景：**
- Happy path: consolidate 从 agent_messages 中提炼出至少 1 条记忆提案
- Happy path: 提案写入 memory_items，status=pending_approval，memory_type 为合法枚举值
- Happy path: 重复内容不会生成重复提案（去重）
- Happy path: approve API 将 pending_approval 改为 active 并写入 embedding
- Happy path: reject API 将 pending_approval 改为 disabled
- Edge case: 无消息时不生成提案（返回空列表）
- Error path: approve 不存在的 item 返回 404
- Integration: 完整流程：run 完成 → consolidate → proposals 可查询 → approve → embedding 可检索

**验证：**
- Run 完成后 memory_items 表有 pending_approval 记录，approve 后 memory_embeddings 有对应向量，search 能检索到

---

- [ ] **Unit 6: Skills 目录、Loader 与 Matcher（P10）**

**目标：** 实现 skills 目录结构、SKILL.md 元数据读取、渐进式加载和 Supervisor 意图匹配。

**需求：** R12, R13, R14, R15, R16

**依赖：** 无（独立于 P7/P8，可与 Unit 4/5 并行）

**文件：**
- 创建: `skills/langgraph-project/SKILL.md`
- 创建: `skills/code-review/SKILL.md`
- 创建: `skills/memory-consolidation/SKILL.md`
- 创建: `apps/api/app/skills/loader.py`
- 创建: `apps/api/app/skills/matcher.py`
- 修改: `apps/api/app/graph/supervisor_nodes.py`
- 修改: `apps/api/app/worker/tasks.py`
- 修改: `apps/api/app/core/config.py`
- 测试: `apps/api/tests/test_skill_loader.py`
- 测试: `apps/api/tests/test_skill_matcher.py`

**方法：**
- 创建 3 个 SKILL.md 文件，格式为 YAML frontmatter + Markdown body：
  ```yaml
  ---
  name: langgraph-project
  description: LangGraph 项目标准模板，用于指导 Agent 生成规范的 LangGraph 项目结构
  keywords: [langgraph, agent, state-graph, react, supervisor]
  target_agents: [builder, planner]
  version: "1.0"
  ---
  # LangGraph 项目模板
  [详细内容...]
  ```
- 创建 `SkillMetadata` dataclass：name, description, keywords, target_agents, version, file_path
- 创建 `SkillLoader` 类：
  - `scan(skills_dir: str) -> dict[str, SkillMetadata]`：扫描 skills 目录，解析每个 SKILL.md 的 frontmatter，返回元数据字典。空目录或格式错误仅记录警告
  - `load_full(skill_name: str) -> str`：读取指定 skill 的完整 SKILL.md 内容（frontmatter + body）
  - `is_readonly() -> True`：标记为只读，Agent 无法通过工具修改 SKILL.md
- 创建 `SkillMatcher` 类：
  - `coarse_match(goal: str, metadata_registry: dict[str, SkillMetadata]) -> list[str]`：goal 与 keywords 做集合交集，交集非空的 skill 进入候选
  - `fine_match(goal: str, candidates: list[str], llm) -> list[str]`：将候选 skill 的 name + description + goal 传给 LLM，由 LLM 返回需要加载的 skill 列表
- 在 `plan_tasks` 节点中注入 skill matching：
  1. 调用 SkillMatcher.coarse_match + fine_match
  2. 对命中的 skill 调用 SkillLoader.load_full()
  3. 将 skill 内容追加到 plan_tasks 的 system prompt 中
- 在 `_run_with_supervisor` 中，Worker 启动时调用 SkillLoader.scan() 加载元数据
- 在 run 的 agent_events 中记录 skill.matched 事件（data 包含 skill_names 列表）
- Skills 目录路径通过 Settings.skills_dir 配置（默认 "skills/"）

**遵循的模式：**
- `apps/api/app/tools/registry.py` — 单例 + scan 模式
- `apps/api/app/agents/definitions.py` — dataclass 配置模式

**测试场景：**
- Happy path: scan 解析 3 个 SKILL.md，返回 3 个 SkillMetadata
- Happy path: load_full 返回完整的 Markdown 内容
- Happy path: coarse_match "帮我生成一个 LangGraph Agent 项目" 匹配到 langgraph-project
- Happy path: fine_match 由 LLM 判断保留 langgraph-project 和 code-review
- Edge case: SKILL.md 格式错误时跳过该 skill（仅警告）
- Edge case: skills_dir 不存在时 scan 返回空字典
- Edge case: 没有任何 skill 命中时 plan_tasks 正常执行（不注入 skill）
- Integration: plan_tasks 中 skill 内容出现在 system prompt 中

**验证：**
- 输入 "帮我生成一个 LangGraph Agent 项目" 后，agent_events 中有 skill.matched 事件，且 builder 的 system prompt 中包含 langgraph-project SKILL.md 的内容

---

- [ ] **Unit 7: Supervisor 图全链路集成（P7 + P8 + P10）**

**目标：** 将 P7 的消息持久化 + context budget + checkpoint、P8 的记忆检索 + Memory Agent、P10 的 skill matching 集成到 Supervisor 图的完整执行链路中。

**需求：** R1-R16（集成验收）

**依赖：** Unit 3, Unit 5, Unit 6

**文件：**
- 修改: `apps/api/app/graph/supervisor_graph.py`
- 修改: `apps/api/app/graph/supervisor_nodes.py`
- 修改: `apps/api/app/graph/supervisor_state.py`
- 修改: `apps/api/app/worker/tasks.py`
- 修改: `apps/api/app/core/config.py`
- 测试: `apps/api/tests/test_p7_p8_p10_integration.py`

**方法：**
- 扩展 SupervisorState 新增字段：
  - `context_budget_used: int`（当前已用 token 估算值）
  - `scratchpad_summary: str`（summarizer 产生的摘要）
  - `matched_skills: list[str]`（命中的 skill 名称列表）
  - `memory_context: str`（从 pgvector 检索到的相关记忆文本）
- 修改 `build_supervisor_graph()` 拓扑，增加 `consolidate_memory` 节点：
  ```
  START → plan_tasks → execute_task → should_continue_tasks
    → should_retry → summarize → consolidate_memory → END
  ```
- 修改 `plan_tasks` 节点：在 LLM 调用前执行 memory retrieval + skill matching，将记忆和 skill 内容注入 system prompt
- 修改 `execute_task` 节点：集成消息持久化（Unit 1）和 context budget 检查（Unit 2）
- 新增 `consolidate_memory` 节点：调用 MemoryConsolidatorService
- 修改 `_run_with_supervisor()`：
  - 创建 PostgresSaver checkpointer
  - 传入 thread_id
  - Worker 启动时 scan skills
  - 发布 skill.matched 和 memory.retrieved 事件
- 在 Settings 中新增 `context_budget_default: int = 4000` 和 `skills_dir: str = "skills/"`

**遵循的模式：**
- `apps/api/app/graph/supervisor_graph.py` — 图构建和拓扑定义模式
- `apps/api/app/worker/tasks.py` — _run_with_supervisor 的 config 注入模式

**测试场景：**
- Integration: 完整链路——创建 run → memory retrieval → skill matching → plan_tasks → execute_task（带消息持久化和 budget 检查）→ summarize → consolidate_memory → 完成
- Integration: 长消息触发 budget summarize 后 run 仍正常完成
- Integration: 有 active 记忆时 memory_context 注入到 plan_tasks
- Integration: 匹配到 skill 后 plan_tasks 的 system prompt 包含 skill 内容
- Integration: consolidate_memory 生成 pending_approval 提案
- Edge case: 无 active 记忆时 plan_tasks 正常执行（memory_context 为空）
- Edge case: 无匹配 skill 时 plan_tasks 正常执行

**验证：**
- 运行完整 Hero Demo："帮我生成一个 Python 二分查找项目，要求中文 Docstring，记住我的偏好"。系统自动压缩长上下文、匹配 code-review skill、run 完成后生成记忆提案。approve 后第二次 run 能召回偏好。

## System-Wide Impact

- **Interaction graph:**
  - `call_model` → `MessagePersistenceService.persist` (新增)
  - `execute_task` → `MessagePersistenceService.persist` (新增)
  - `execute_task` → `estimate_tokens` / `SummarizerService.summarize` (新增)
  - `plan_tasks` → `MemoryRetrievalService.search` (新增)
  - `plan_tasks` → `SkillMatcher.match` (新增)
  - `summarize` 后新增 `consolidate_memory` 节点 → `MemoryConsolidatorService.consolidate`
  - `POST /api/memory/items/{id}/approve` → `EmbeddingService.embed_text` → pgvector 写入
- **Error propagation:** 所有新增服务的错误均采用 best-effort 模式——记录警告但不阻断主推理流程。唯一例外是 approve API 中的 embedding 写入失败，应返回 500 让前端重试。
- **State lifecycle risks:** summarize 后旧消息被替换为 summary，需确保 agent_messages 中原始消息已持久化（Unit 1）再执行压缩（Unit 2）。checkpoint 的 PostgresSaver 使用独立连接，需注意与 SQLAlchemy session 的事务隔离。
- **API surface parity:** 新增 memory API 路由（/api/memory/...），不修改现有 runs API 的接口签名（仅 thread_id 填充）
- **Integration coverage:** Unit 7 集成测试需覆盖 memory retrieval → skill matching → plan → execute → summarize → consolidate 完整链路
- **Unchanged invariants:** P0-P5 的所有验收 Demo 和测试不受影响。react_graph（P3 单 Agent 模式）保持不变，P7/P8/P10 仅扩展 supervisor_graph。Tool Registry 的 ACL 机制不变，新增工具（memory.write_proposal）遵循现有注册模式。

## Risks & Dependencies

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| OpenAI Embedding API 不可用（网络或配额） | Medium | High | 支持通过 openai_base_url 配置兼容接口（如 DashScope），embedding 生成失败时记忆提案保持 pending_approval 状态不阻塞 |
| pgvector 扩展未安装 | Low | High | P1 已在 docker-compose 中配置 pgvector/pgvector:pg16 镜像，Alembic 迁移中已有 CREATE EXTENSION vector |
| summarizer 压缩质量不佳导致后续推理质量下降 | Medium | Medium | 保留最近 2 轮消息不压缩，仅压缩较旧的消息。context_budget 默认值 4000 可根据实测调整 |
| Checkpoint PostgresSaver 与 SQLAlchemy 连接冲突 | Low | Medium | 使用独立数据库连接，PostgresSaver 使用 psycopg 原生连接 |
| SKILL.md 文件不存在或格式错误 | Low | Low | scan 时跳过错误文件，仅记录警告。不影响图执行 |
| 记忆去重阈值过高/过低导致误判 | Medium | Low | 初始阈值 0.95 可通过配置调整，且所有提案需人工审批，误判由人工兜底 |
| LLM 生成记忆提案质量不稳定 | Medium | Medium | Memory Agent 的 system prompt 需要精心设计，包含具体的分类规则和示例。提案需人工审批 |

## Documentation / Operational Notes

- **配置项变更：** Settings 新增 `embedding_model`、`embedding_dimensions`、`context_budget_default`、`skills_dir`、`checkpoint_db_url`，需更新 `.env.example`
- **Alembic 迁移：** 本计划不需要新增数据库表（agent_messages、memory_items、memory_embeddings 已在 P1 创建）。可能需要新增 checkpoint 表（PostgresSaver 自动创建）和 agent_messages 索引优化
- **Demo 步骤：**
  1. `make dev` 启动全栈
  2. 第一次请求："帮我生成一个 Python 二分查找项目，要求中文 Docstring 和详细 pytest"
  3. 观察 agent_messages 表有完整消息记录，context budget 在长消息时触发 summarize
  4. Run 完成后查询 `GET /api/memory/proposals`，有 pending_approval 提案
  5. 调用 `POST /api/memory/items/{id}/approve` 审批
  6. 第二次请求："帮我生成一个 Python 快速排序项目"（不重复说明偏好）
  7. 验证系统自动召回"偏好中文 Docstring"的记忆，生成的代码符合偏好
  8. 请求 "帮我生成一个 LangGraph Agent 项目"，验证 langgraph-project skill 被自动加载
- **面试可讲点：**
  - P7: "长任务 Agent 不能把所有内容都塞进 prompt。我采用上下文预算、子 Agent 隔离和摘要压缩来保持运行稳定。"
  - P8: "长期记忆不能随便写。我设计了 Memory Proposal、Human Approval、Dedup、Confidence 和 pgvector 检索，避免记忆污染。"
  - P10: "Tool 是动作，Skill 是可复用工作流。我通过渐进式加载避免上下文膨胀，同时让 Agent 继承项目经验。"

## Sources & References

- **Origin document:** [docs/分阶段执行文档.md](docs/分阶段执行文档.md) (Section 9: P7, Section 10: P8, Section 12: P10)
- **PRD document:** [docs/Study-PRD.md](docs/Study-PRD.md) (Section 4.6 Skills System, Section 4.7 Memory Engineering)
- Related code: `apps/api/app/graph/supervisor_graph.py`, `apps/api/app/graph/supervisor_nodes.py`, `apps/api/app/models/memory_item.py`, `apps/api/app/models/agent_message.py`
- Related plans: `docs/plans/2026-05-26-005-feat-p4-supervisor-subagent-team-plan.md` (P4 基础), `docs/plans/2026-05-26-006-feat-p5-docker-sandbox-safe-execution-plan.md` (P5 基础)
