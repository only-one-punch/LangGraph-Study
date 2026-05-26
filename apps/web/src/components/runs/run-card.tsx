/**
 * Run 卡片组件。
 *
 * 以 Card 形式展示单条 Run 的摘要信息，
 * 包括目标、状态徽章、耗时和错误原因。
 * 点击卡片可跳转到 Run 详情页。
 */

"use client";

import Link from "next/link";
import { AlertCircle, Calendar } from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import { StatusBadge } from "@/components/shared/status-badge";
import { Duration } from "@/components/shared/duration";
import type { Run } from "@/lib/api";

/**
 * Run 卡片的 Props 类型。
 *
 * 参数：
 *     run (Run): Run 数据对象。
 */
interface RunCardProps {
  run: Run;
}

/**
 * 功能：
 *     将 ISO 时间字符串格式化为简短的中文日期时间。
 *
 * 参数：
 *     iso (string): ISO 8601 时间字符串。
 *
 * 返回：
 *     string: 格式化后的时间字符串，如 "05/26 14:30"。
 *
 * 示例：
 *     >>> formatShortDate("2026-05-26T14:30:00Z")
 *     "05/26 14:30"
 */
function formatShortDate(iso: string): string {
  return new Date(iso).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/**
 * 功能：
 *     渲染单条 Run 的卡片组件。
 *     展示 Run 目标（长文本截断）、状态徽章、耗时和错误信息。
 *     点击卡片跳转到对应 Run 的详情页。
 *     hover 时边框高亮，提供交互反馈。
 *
 * 参数：
 *     run (Run): Run 数据对象，包含 id、goal、status 等字段。
 *
 * 返回：
 *     React.ReactNode: 可点击的 Run 卡片。
 *
 * 示例：
 *     <RunCard run={runData} />
 */
export function RunCard({ run }: RunCardProps) {
  return (
    <Link href={`/runs/${run.id}`} className="block group">
      <Card className="transition-all duration-200 hover:ring-primary/30 hover:shadow-md hover:shadow-primary/5 cursor-pointer h-full">
        <CardHeader>
          <div className="flex items-start justify-between gap-2">
            <CardTitle className="line-clamp-2 text-sm leading-relaxed">
              {run.goal}
            </CardTitle>
            <StatusBadge status={run.status} size="sm" />
          </div>
          <CardDescription className="sr-only">
            Run {run.id.slice(0, 8)}
          </CardDescription>
        </CardHeader>

        <CardContent className="flex flex-col gap-2">
          {/* 创建时间 */}
          <div className="flex items-center gap-1 text-xs text-muted-foreground">
            <Calendar className="size-3" />
            <span>{formatShortDate(run.created_at)}</span>
          </div>

          {/* 耗时 */}
          <Duration startedAt={run.started_at} completedAt={run.completed_at} />

          {/* 错误信息：仅 failed 状态且存在错误消息时显示 */}
          {run.status === "failed" && run.error_message && (
            <div className="flex items-start gap-1.5 mt-1 rounded-md bg-destructive/10 px-2 py-1.5">
              <AlertCircle className="size-3.5 shrink-0 mt-0.5 text-destructive" />
              <p className="text-xs text-destructive line-clamp-2">
                {run.error_message}
              </p>
            </div>
          )}
        </CardContent>
      </Card>
    </Link>
  );
}
