"use client";

import { BarChart3 } from "lucide-react";
import { EvalDashboard } from "@/components/evals/eval-dashboard";

/**
 * 功能：
 *     /evals 评估页面。
 *     渲染评估仪表盘，包含雷达图、趋势线和评估结果。
 *     顶部显示页面标题和说明，下方为 EvalDashboard 组件。
 *
 * 参数：
 *     无（Next.js 页面组件）。
 *
 * 返回：
 *     React.ReactNode: 评估页面内容。
 */
export default function EvalsPage() {
  return (
    <div className="h-full flex flex-col">
      {/* 顶部标题栏 */}
      <div className="flex items-center justify-between border-b border-border px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="flex size-8 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <BarChart3 className="size-4" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight">Evaluation</h1>
            <p className="text-sm text-muted-foreground mt-0.5">
              评估 Agent 团队的任务成功率、安全性和质量指标
            </p>
          </div>
        </div>
      </div>

      {/* 仪表盘内容区域 */}
      <div className="flex-1 overflow-auto px-6 py-4 pb-24">
        <EvalDashboard />
      </div>
    </div>
  );
}
