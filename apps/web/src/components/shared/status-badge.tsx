/**
 * 状态徽章组件。
 *
 * 根据 Run 状态显示不同配色的 Badge，
 * running 状态附带呼吸灯脉冲动画，便于用户快速识别当前运行状态。
 */

"use client";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

/**
 * 状态徽章的 Props 类型。
 *
 * 参数：
 *     status (string): Run 的当前状态。
 *     size ("sm" | "default"): 徽章尺寸，sm 用于紧凑布局。
 */
interface StatusBadgeProps {
  status: string;
  size?: "sm" | "default";
}

/**
 * 状态到 Badge variant 的映射。
 *
 * created: outline（灰色描边，表示待启动）
 * running: default + 脉冲动画（蓝色高亮，表示进行中）
 * planning: default + 脉冲动画（蓝色高亮，表示规划中）
 * completed: secondary + 绿色自定义样式（表示已完成）
 * failed: destructive（红色，表示失败）
 * cancelled: secondary（黄色，表示已取消）
 */
const STATUS_CONFIG: Record<
  string,
  { variant: "default" | "secondary" | "destructive" | "outline"; className: string }
> = {
  created: {
    variant: "outline",
    className: "text-muted-foreground",
  },
  running: {
    variant: "default",
    className: "bg-blue-500/20 text-blue-400 border-blue-500/30 animate-pulse",
  },
  planning: {
    variant: "default",
    className: "bg-purple-500/20 text-purple-400 border-purple-500/30 animate-pulse",
  },
  completed: {
    variant: "secondary",
    className: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  },
  failed: {
    variant: "destructive",
    className: "",
  },
  cancelled: {
    variant: "secondary",
    className: "bg-yellow-500/15 text-yellow-400 border-yellow-500/30",
  },
};

/**
 * 功能：
 *     根据状态渲染带配色和动画的 Badge 徽章。
 *
 * 参数：
 *     status (string): 运行状态字符串。
 *     size ("sm" | "default"): 徽章尺寸，默认 "default"。
 *
 * 返回：
 *     React.ReactNode: 配色后的 Badge 组件。
 *
 * 示例：
 *     <StatusBadge status="running" />
 *     <StatusBadge status="failed" size="sm" />
 */
export function StatusBadge({ status, size = "default" }: StatusBadgeProps) {
  const config = STATUS_CONFIG[status] ?? STATUS_CONFIG.created;

  return (
    <Badge
      variant={config.variant}
      className={cn(
        "shrink-0 uppercase tracking-wide",
        size === "sm" && "text-[10px] px-1.5 py-0",
        config.className,
      )}
    >
      {status}
    </Badge>
  );
}
