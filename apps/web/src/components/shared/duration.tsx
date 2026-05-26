/**
 * 耗时显示组件。
 *
 * 根据 Run 的开始和结束时间计算耗时，
 * 以人类可读的格式展示（如 "2m 30s"、"45s"）。
 * 若尚未完成则显示 "进行中..."。
 */

"use client";

import { Clock } from "lucide-react";

/**
 * 耗时组件的 Props 类型。
 *
 * 参数：
 *     startedAt (string | null): Run 开始时间的 ISO 字符串。
 *     completedAt (string | null): Run 完成时间的 ISO 字符串。
 */
interface DurationProps {
  startedAt: string | null;
  completedAt: string | null;
}

/**
 * 功能：
 *     将毫秒数格式化为人类可读的耗时字符串。
 *
 * 参数：
 *     ms (number): 耗时毫秒数。
 *
 * 返回：
 *     string: 格式化后的耗时字符串，如 "1h 2m"、"3m 45s"、"12s"。
 *
 * 示例：
 *     >>> formatDuration(3723000)
 *     "1h 2m"
 *     >>> formatDuration(225000)
 *     "3m 45s"
 */
function formatDuration(ms: number): string {
  const seconds = Math.floor(ms / 1000);
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60);

  if (hours > 0) {
    // 超过一小时，显示 "Xh Ym" 格式
    const remainingMinutes = minutes % 60;
    return remainingMinutes > 0 ? `${hours}h ${remainingMinutes}m` : `${hours}h`;
  }
  if (minutes > 0) {
    // 超过一分钟，显示 "Xm Ys" 格式
    const remainingSeconds = seconds % 60;
    return remainingSeconds > 0 ? `${minutes}m ${remainingSeconds}s` : `${minutes}m`;
  }
  // 不足一分钟，直接显示秒数
  return `${seconds}s`;
}

/**
 * 功能：
 *     根据 Run 的开始和结束时间渲染耗时信息。
 *     若 Run 正在运行中（有开始时间但无结束时间），显示 "进行中..."。
 *     若 Run 尚未开始（无开始时间），显示 "未开始"。
 *
 * 参数：
 *     startedAt (string | null): 开始时间的 ISO 字符串。
 *     completedAt (string | null): 完成时间的 ISO 字符串。
 *
 * 返回：
 *     React.ReactNode: 耗时信息，包含时钟图标和格式化文本。
 *
 * 示例：
 *     <Duration startedAt="2026-01-01T10:00:00Z" completedAt="2026-01-01T10:02:30Z" />
 *     // 渲染为: 🕐 2m 30s
 *     <Duration startedAt="2026-01-01T10:00:00Z" completedAt={null} />
 *     // 渲染为: 🕐 进行中...
 */
export function Duration({ startedAt, completedAt }: DurationProps) {
  // 未开始运行时不显示耗时
  if (!startedAt) {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
        <Clock className="size-3" />
        <span>未开始</span>
      </span>
    );
  }

  // 运行中状态，显示进行中
  if (!completedAt) {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-blue-400">
        <Clock className="size-3 animate-pulse" />
        <span>进行中...</span>
      </span>
    );
  }

  // 已完成，计算并格式化耗时
  const durationMs =
    new Date(completedAt).getTime() - new Date(startedAt).getTime();

  return (
    <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
      <Clock className="size-3" />
      <span>{formatDuration(durationMs)}</span>
    </span>
  );
}
