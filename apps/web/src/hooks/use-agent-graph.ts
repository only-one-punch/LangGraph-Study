/**
 * Agent DAG 图状态管理 Hook。
 *
 * 根据 SSE 事件流驱动 React Flow 节点和边的状态变化，
 * 实现 Supervisor -> SubAgent 拓扑的实时高亮。
 */

import { useMemo, useCallback, useRef } from "react";
import type { Node, Edge } from "@xyflow/react";

import type { AgentEvent } from "@/lib/api";
import { useSseEvents } from "@/hooks/use-sse-events";

// ---------------------------------------------------------------------------
// 类型定义
// ---------------------------------------------------------------------------

/**
 * Agent 节点的运行状态。
 *
 * - idle: 未开始执行
 * - running: 正在执行中
 * - completed: 执行成功完成
 * - failed: 执行失败
 */
export type AgentStatus = "idle" | "running" | "completed" | "failed";

/**
 * Agent 节点携带的自定义数据。
 *
 * 包含索引签名以满足 @xyflow/react v12 的 Record<string, unknown> 约束。
 */
export interface AgentNodeData {
  [key: string]: unknown;
  /** Agent 角色显示名称 */
  label: string;
  /** Agent 角色图标类型标识 */
  icon: string;
  /** 当前运行状态 */
  status: AgentStatus;
  /** 是否为 Supervisor（顶层协调者） */
  isSupervisor: boolean;
  /** 是否为 stub 节点（未实现的 Agent，灰色展示） */
  isStub: boolean;
}

/**
 * useAgentGraph Hook 返回值。
 */
export interface UseAgentGraphResult {
  /** React Flow 节点列表 */
  nodes: Node<AgentNodeData>[];
  /** React Flow 边列表 */
  edges: Edge[];
  /** SSE 连接状态 */
  connectionStatus: ReturnType<typeof useSseEvents>["status"];
  /** 最新 SSE 事件 */
  latestEvent: AgentEvent | null;
}

// ---------------------------------------------------------------------------
// Agent 定义常量
// ---------------------------------------------------------------------------

/**
 * Agent 角色配置。
 *
 * key 与后端 definitions.py 中的 agent_name 一致，
 * 确保 SSE 事件能正确映射到对应节点。
 */
const AGENT_DEFINITIONS = [
  {
    id: "supervisor",
    label: "Supervisor",
    icon: "crown",
    position: { x: 400, y: 0 },
    isSupervisor: true,
    isStub: false,
  },
  {
    id: "research",
    label: "Research",
    icon: "search",
    position: { x: 0, y: 200 },
    isSupervisor: false,
    isStub: false,
  },
  {
    id: "planner",
    label: "Planner",
    icon: "clipboard-list",
    position: { x: 200, y: 200 },
    isSupervisor: false,
    isStub: false,
  },
  {
    id: "builder",
    label: "Builder",
    icon: "hammer",
    position: { x: 400, y: 200 },
    isSupervisor: false,
    isStub: false,
  },
  {
    id: "reviewer",
    label: "Reviewer",
    icon: "check-circle",
    position: { x: 600, y: 200 },
    isSupervisor: false,
    isStub: false,
  },
  {
    id: "memory",
    label: "Memory",
    icon: "database",
    position: { x: 800, y: 200 },
    isSupervisor: false,
    isStub: true,
  },
] as const;

/**
 * 从 Supervisor 到每个 SubAgent 的边 ID 前缀。
 */
const EDGE_ID_PREFIX = "edge-supervisor-to-";

// ---------------------------------------------------------------------------
// 工具函数
// ---------------------------------------------------------------------------

/**
 * 生成初始节点列表。
 *
 * 所有节点初始状态为 idle，位置按 AGENT_DEFINITIONS 定义。
 *
 * 返回：
 *     Node<AgentNodeData>[]): 初始节点数组。
 */
function createInitialNodes(): Node<AgentNodeData>[] {
  return AGENT_DEFINITIONS.map((def) => ({
    id: def.id,
    type: "agent",
    position: { ...def.position },
    data: {
      label: def.label,
      icon: def.icon,
      status: "idle" as AgentStatus,
      isSupervisor: def.isSupervisor,
      isStub: def.isStub,
    },
  }));
}

/**
 * 生成初始边列表。
 *
 * Supervisor 连接所有 SubAgent，初始状态无动画。
 *
 * 返回：
 *     Edge[]): 边数组，每条边从 supervisor 指向对应 SubAgent。
 */
function createInitialEdges(): Edge[] {
  return AGENT_DEFINITIONS.filter((def) => !def.isSupervisor).map((def) => ({
    id: `${EDGE_ID_PREFIX}${def.id}`,
    source: "supervisor",
    target: def.id,
    type: "smoothstep",
    animated: false,
    style: { stroke: "var(--color-border)", strokeWidth: 2 },
  }));
}

/**
 * 根据事件中的 agent_name 推断目标节点 ID。
 *
 * 后端 agent_name 可能为 "Supervisor"、"Research" 等大小写混合格式，
 * 这里做大小写不敏感匹配。
 *
 * 参数：
 *     agentName (string | null): SSE 事件中的 agent_name 字段。
 *
 * 返回：
 *     string | null: 匹配到的节点 ID，无匹配返回 null。
 */
function resolveAgentNodeId(agentName: string | null): string | null {
  if (!agentName) return null;
  const lower = agentName.toLowerCase();
  const match = AGENT_DEFINITIONS.find((def) => def.id === lower);
  return match?.id ?? null;
}

// ---------------------------------------------------------------------------
// Hook 实现
// ---------------------------------------------------------------------------

/**
 * 管理 Agent DAG 图的节点和边状态。
 *
 * 接收 runId 建立 SSE 连接，根据事件类型驱动节点状态转换：
 * - tool.call → 对应 agent 节点设为 running
 * - run.completed → 所有节点设为 completed
 * - run.failed → 当前 running 节点设为 failed，其余 completed
 *
 * 参数：
 *     runId (string | null): Run 唯一标识。
 *
 * 返回：
 *     UseAgentGraphResult: 包含 nodes、edges、连接状态和最新事件。
 *
 * 示例：
 *     const { nodes, edges, connectionStatus } = useAgentGraph(runId);
 */
export function useAgentGraph(runId: string | null): UseAgentGraphResult {
  // SSE 事件流
  const { events, status: connectionStatus, latestEvent } = useSseEvents(runId);

  // 追踪当前处于 running 状态的节点 ID 集合
  const runningNodes = useRef<Set<string>>(new Set());

  /**
   * 将单个事件应用到节点状态上。
   *
   * 参数：
   *     node (Node<AgentNodeData>): 当前节点。
   *     evt (AgentEvent): SSE 事件。
   *
   * 返回：
   *     AgentStatus: 该节点应更新的状态，无变化返回原状态。
   */
  const applyEventToNode = useCallback(
    (node: Node<AgentNodeData>, evt: AgentEvent): AgentStatus => {
      const targetId = resolveAgentNodeId(evt.agent_name);

      switch (evt.event_type) {
        case "tool.call": {
          // 事件目标 agent 进入 running 状态
          if (targetId === node.id) {
            runningNodes.current.add(node.id);
            return "running";
          }
          break;
        }

        case "tool.result": {
          // tool.result 事件到达时保持 running，等待最终状态事件
          // 如果当前节点已经是 running 则保持
          if (targetId === node.id && runningNodes.current.has(node.id)) {
            return "running";
          }
          break;
        }

        case "run.completed": {
          // 全部完成，清理 running 记录
          runningNodes.current.clear();
          return "completed";
        }

        case "run.failed": {
          // running 的节点标记为 failed，其余标记为 completed
          runningNodes.current.clear();
          if (runningNodes.current.has(node.id)) {
            return "failed";
          }
          return "completed";
        }
      }

      return node.data.status;
    },
    [],
  );

  // 根据所有事件计算最终的节点和边状态
  const { nodes, edges } = useMemo(() => {
    // 从初始状态开始，逐一应用每个事件
    const currentNodes = createInitialNodes();

    for (const evt of events) {
      for (let i = 0; i < currentNodes.length; i++) {
        const newStatus = applyEventToNode(currentNodes[i], evt);
        if (newStatus !== currentNodes[i].data.status) {
          currentNodes[i] = {
            ...currentNodes[i],
            data: { ...currentNodes[i].data, status: newStatus },
          };
        }
      }
    }

    // 重建 running 集合（用于边动画判断）
    const activeRunningNodes = new Set<string>();
    for (const node of currentNodes) {
      if (node.data.status === "running") {
        activeRunningNodes.add(node.id);
      }
    }

    // 生成边：running 节点对应的边启用动画
    const currentEdges = createInitialEdges().map((edge) => {
      const targetRunning = activeRunningNodes.has(edge.target);
      const supervisorRunning = currentNodes.find(
        (n) => n.id === "supervisor",
      )?.data.status === "running";

      // 目标节点 running 或 Supervisor 正在调度时边动画激活
      const shouldAnimate = targetRunning || supervisorRunning;

      // 边颜色根据目标节点状态变化
      let strokeColor = "var(--color-border)";
      const targetNode = currentNodes.find((n) => n.id === edge.target);
      if (targetNode) {
        switch (targetNode.data.status) {
          case "running":
            strokeColor = "var(--color-primary)";
            break;
          case "completed":
            strokeColor = "var(--color-chart-2)";
            break;
          case "failed":
            strokeColor = "var(--color-destructive)";
            break;
        }
      }

      return {
        ...edge,
        animated: shouldAnimate,
        style: { stroke: strokeColor, strokeWidth: 2 },
      };
    });

    return { nodes: currentNodes, edges: currentEdges };
  }, [events, applyEventToNode]);

  return {
    nodes,
    edges,
    connectionStatus,
    latestEvent,
  };
}
