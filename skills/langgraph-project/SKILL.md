---
name: langgraph-project
description: LangGraph 项目标准模板，用于指导 Agent 生成规范的 LangGraph 项目结构
keywords: [langgraph, agent, state-graph, react, supervisor, workflow]
target_agents: [builder, planner]
version: "1.0"
---
# LangGraph 项目模板

## 项目结构规范

创建 LangGraph 项目时应遵循以下标准结构：

```
project/
├── app/
│   ├── graph/
│   │   ├── state.py      # 状态定义
│   │   ├── nodes.py      # 节点函数
│   │   └── graph.py      # 图构建
│   ├── agents/
│   │   └── definitions.py # Agent 定义
│   ├── tools/
│   │   └── registry.py   # 工具注册
│   └── models/           # 数据模型
├── tests/
├── requirements.txt
└── README.md
```

## 核心模式

- **StateGraph**: 使用 `StateGraph(StateClass)` 定义图拓扑
- **ReAct 模式**: `call_model → should_continue → call_tools` 循环
- **Supervisor 模式**: `plan_tasks → execute_task → summarize` 编排
- **工具注册**: ToolRegistry 单例 + ACL 过滤

## 代码规范

- 所有 Docstring 使用中文（Google Style）
- 函数签名必须包含类型注解
- DB 写入采用 best-effort 模式
