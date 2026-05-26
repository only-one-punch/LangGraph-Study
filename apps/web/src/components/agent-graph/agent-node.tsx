/**
 * Agent 自定义 React Flow 节点组件。
 *
 * 根据 data.status 渲染不同样式，支持呼吸灯动画和角色图标。
 * 作为 @xyflow/react 的自定义节点类型注册使用。
 */

import type { NodeProps, Node } from "@xyflow/react";
import {
  Crown,
  Search,
  ClipboardList,
  Hammer,
  CheckCircle,
  Database,
  type LucideIcon,
} from "lucide-react";

import type { AgentNodeData, AgentStatus } from "@/hooks/use-agent-graph";

// ---------------------------------------------------------------------------
// 类型定义
// ---------------------------------------------------------------------------

/**
 * Agent 节点的完整类型定义。
 */
export type AgentNode = Node<AgentNodeData, "agent">;

/**
 * Agent 节点的 Props 类型，继承自 @xyflow/react NodeProps。
 */
export type AgentNodeProps = NodeProps<AgentNode>;

// ---------------------------------------------------------------------------
// 图标映射
// ---------------------------------------------------------------------------

/**
 * Agent 图标标识到 Lucide 组件的映射。
 *
 * key 与 use-agent-graph.ts 中 AGENT_DEFINITIONS 的 icon 字段对应。
 */
const ICON_MAP: Record<string, LucideIcon> = {
  crown: Crown,
  search: Search,
  "clipboard-list": ClipboardList,
  hammer: Hammer,
  "check-circle": CheckCircle,
  database: Database,
};

// ---------------------------------------------------------------------------
// 状态样式映射
// ---------------------------------------------------------------------------

/**
 * 节点状态对应的 CSS 类名和内联样式。
 *
 * idle: 灰色边框，暗色背景
 * running: 蓝色发光边框 + 呼吸灯动画
 * completed: 绿色实心边框
 * failed: 红色实心边框
 */
const STATUS_STYLES: Record<
  AgentStatus,
  { container: string; borderColor: string; glowClass: string }
> = {
  idle: {
    container: "border-border/50 bg-card/60",
    borderColor: "",
    glowClass: "",
  },
  running: {
    container: "border-primary bg-card/80 agent-running",
    borderColor: "",
    glowClass: "shadow-[0_0_12px_var(--color-primary)]",
  },
  completed: {
    container: "border-green-500 bg-card/80",
    borderColor: "",
    glowClass: "",
  },
  failed: {
    container: "border-red-500 bg-card/80",
    borderColor: "",
    glowClass: "",
  },
};

/**
 * 状态对应的图标颜色 Tailwind 类名。
 */
const STATUS_ICON_COLORS: Record<AgentStatus, string> = {
  idle: "text-muted-foreground",
  running: "text-primary",
  completed: "text-green-500",
  failed: "text-red-500",
};

// ---------------------------------------------------------------------------
// 组件实现
// ---------------------------------------------------------------------------

/**
 * Agent 自定义节点组件。
 *
 * 根据 data.status 显示不同的边框样式和图标颜色：
 * - idle: 灰色边框，暗色背景
 * - running: 蓝色发光边框 + CSS 呼吸灯动画
 * - completed: 绿色实心边框
 * - failed: 红色实心边框
 *
 * 参数：
 *     props (AgentNodeProps): React Flow 传入的节点 Props。
 *
 * 示例：
 *     // 在 ReactFlow 中注册为自定义节点类型
 *     const nodeTypes = { agent: AgentNodeComponent };
 */
export default function AgentNodeComponent({ data }: AgentNodeProps) {
  const { label, icon, status, isSupervisor, isStub } = data;

  // 查找对应的图标组件，默认使用 Database
  const IconComponent: LucideIcon = ICON_MAP[icon] ?? Database;

  // 获取当前状态的样式配置
  const styleConfig = STATUS_STYLES[status];
  const iconColor = STATUS_ICON_COLORS[status];

  // stub 节点使用半透明样式
  const stubOpacity = isStub ? "opacity-40" : "";

  // Supervisor 节点使用稍大的尺寸
  const supervisorSize = isSupervisor ? "min-w-[120px]" : "min-w-[100px]";
  const iconSize = isSupervisor ? 22 : 18;

  return (
    <div
      className={`
        rounded-lg border-2 px-3 py-2
        flex flex-col items-center gap-1.5
        transition-all duration-300 ease-in-out
        ${styleConfig.container}
        ${styleConfig.glowClass}
        ${stubOpacity}
        ${supervisorSize}
      `}
    >
      {/* 图标区域 */}
      <IconComponent className={iconColor} size={iconSize} />

      {/* 标签 */}
      <span className="text-xs font-medium text-foreground whitespace-nowrap">
        {label}
      </span>

      {/* 状态指示点 */}
      {!isStub && (
        <div className="flex items-center gap-1">
          <span
            className={`
              inline-block w-1.5 h-1.5 rounded-full
              ${status === "idle" ? "bg-muted-foreground" : ""}
              ${status === "running" ? "bg-primary animate-pulse" : ""}
              ${status === "completed" ? "bg-green-500" : ""}
              ${status === "failed" ? "bg-red-500" : ""}
            `}
          />
          <span className="text-[10px] text-muted-foreground">{status}</span>
        </div>
      )}

      {/* Stub 标记 */}
      {isStub && (
        <span className="text-[9px] text-muted-foreground">(未实现)</span>
      )}
    </div>
  );
}
