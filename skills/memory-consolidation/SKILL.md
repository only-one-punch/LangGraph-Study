---
name: memory-consolidation
description: 记忆提炼规范，用于指导 Memory Agent 从对话中提炼高质量长期记忆
keywords: [memory, consolidation, learning, experience, preference]
target_agents: [memory]
version: "1.0"
---
# 记忆提炼规范

## 提炼原则

### 何时提炼
- 用户明确表达了偏好（如"我喜欢用中文写注释"）
- Agent 学到了项目特定的经验教训
- 发现了可复用的模式或最佳实践

### 记忆类型分类

| 类型 | 说明 | 示例 |
|------|------|------|
| EPISODIC | 具体事件记忆 | "用户在项目 X 中要求使用 pytest 而非 unittest" |
| SEMANTIC | 事实性知识 | "该项目使用 PostgreSQL + pgvector 存储向量" |
| PROCEDURAL | 过程性知识 | "创建新 Agent 需要在 AGENT_REGISTRY 注册并定义 system_prompt" |
| USER_PREFERENCE | 用户偏好 | "用户偏好中文 Docstring 和 Google Style 格式" |

### 质量标准
- 内容必须具体、可操作
- 避免过于笼统的描述
- 每条记忆应包含足够的上下文
- importance 评分: 1-10，偏好和关键事实 ≥7，一般观察 ≤5
