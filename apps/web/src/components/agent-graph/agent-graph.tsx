/**
 * Agent DAG 拓扑图容器组件。
 *
 * 使用 @xyflow/react 渲染 Supervisor -> SubAgent 的有向无环图，
 * 通过 SSE 事件实时高亮活跃节点和边。
 *
 * 重要：必须通过 next/dynamic + ssr: false 动态导入，
 * 因为 React Flow 依赖浏览器 DOM API，不支持 SSR。
 */

"use client";

import { useMemo } from "react";
import {
  ReactFlow,
  ReactFlowProvider,
  MiniMap,
  Controls,
  Background,
  type DefaultEdgeOptions,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import AgentNodeComponent from "@/components/agent-graph/agent-node";
import { useAgentGraph } from "@/hooks/use-agent-graph";

// ---------------------------------------------------------------------------
// 自定义节点类型注册
// ---------------------------------------------------------------------------

/**
 * 注册 agent 自定义节点类型。
 *
 * 必须在组件外部定义，避免每次渲染重新创建导致 React Flow 重置。
 */
const NODE_TYPES = {
  agent: AgentNodeComponent,
};

// ---------------------------------------------------------------------------
// 默认配置
// ---------------------------------------------------------------------------

/** 边的默认样式：平滑阶梯型，2px 线宽 */
const DEFAULT_EDGE_OPTIONS: DefaultEdgeOptions = {
  type: "smoothstep",
  style: { strokeWidth: 2 },
};

// ---------------------------------------------------------------------------
// 内部图组件（需要在 ReactFlowProvider 内部运行）
// ---------------------------------------------------------------------------

/**
 * Agent DAG 图内部实现。
 *
 * 包含 ReactFlow 实例和辅助组件（MiniMap、Controls、Background）。
 * 必须包裹在 ReactFlowProvider 内使用。
 *
 * 参数：
 *     runId (string | null): Run 唯一标识，用于建立 SSE 连接。
 */
function AgentGraphInner({ runId }: { runId: string | null }) {
  const { nodes, edges } = useAgentGraph(runId);

  // MiniMap 节点颜色回调
  const miniMapNodeColor = useMemo(
    () => (node: { data?: { status?: string; isSupervisor?: boolean } }) => {
      const status = node.data?.status;
      if (status === "running") return "var(--color-primary)";
      if (status === "completed") return "#22c55e";
      if (status === "failed") return "#ef4444";
      return "var(--color-border)";
    },
    [],
  );

  return (
    <div className="w-full h-[300px] rounded-lg overflow-hidden border border-border">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        defaultEdgeOptions={DEFAULT_EDGE_OPTIONS}
        fitView
        fitViewOptions={{ padding: 0.3 }}
        proOptions={{ hideAttribution: true }}
        minZoom={0.3}
        maxZoom={1.5}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        style={{ background: "transparent" }}
      >
        {/* 小地图：显示全局缩略视图 */}
        <MiniMap
          nodeColor={miniMapNodeColor}
          maskColor="rgba(0, 0, 0, 0.4)"
          style={{
            background: "var(--color-card)",
            borderColor: "var(--color-border)",
          }}
        />

        {/* 控制面板：缩放和适应按钮 */}
        <Controls
          showInteractive={false}
          style={{
            background: "var(--color-card)",
            borderColor: "var(--color-border)",
          }}
        />

        {/* 网格背景 */}
        <Background
          color="var(--color-border)"
          gap={20}
          size={1}
        />
      </ReactFlow>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 导出组件（包裹 ReactFlowProvider）
// ---------------------------------------------------------------------------

/**
 * Agent DAG 拓扑图组件。
 *
 * 展示 Supervisor -> SubAgent 执行拓扑，
 * 通过 SSE 事件实时高亮活跃节点和边动画。
 *
 * 参数：
 *     runId (string | null): Run 唯一标识。
 *
 * 示例：
 *     // 在页面中使用（需通过 next/dynamic 导入）
 *     <AgentGraph runId={runId} />
 */
export default function AgentGraph({ runId }: { runId: string | null }) {
  return (
    <ReactFlowProvider>
      <AgentGraphInner runId={runId} />
    </ReactFlowProvider>
  );
}
