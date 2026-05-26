"use client";

import { useEffect, useState, useCallback } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import {
  ShieldCheck,
  TrendingUp,
  Footprints,
  DollarSign,
  Star,
} from "lucide-react";
import {
  getEvalStats,
  listEvalCases,
  listEvalResults,
  type EvalStats,
  type EvalCase,
  type EvalResult,
} from "@/lib/api";
import { RadarChartCard } from "./radar-chart-card";
import { TrendChartCard } from "./trend-chart-card";
import { EvalCaseCard } from "./eval-case-card";
import { EvalResultTable } from "./eval-result-table";
import { RunEvalButton } from "./run-eval-button";

/**
 * 功能：
 *     统计概览指标卡片的属性定义。
 */
interface StatItemProps {
  /** 指标图标 */
  icon: React.ReactNode;
  /** 指标标题 */
  title: string;
  /** 指标数值 */
  value: string;
  /** 数值描述 */
  subtitle?: string;
}

/**
 * 功能：
 *     统计概览指标卡片。
 *     展示单个关键指标的图标、标题和数值。
 *
 * 参数：
 *     props (StatItemProps): 指标卡片属性。
 *
 * 返回：
 *     React.ReactNode: 指标卡片。
 */
function StatItem({ icon, title, value, subtitle }: StatItemProps) {
  return (
    <Card>
      <CardContent className="flex items-center gap-3">
        {/* 指标图标 */}
        <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
          {icon}
        </div>
        <div className="min-w-0">
          {/* 指标标题 */}
          <p className="text-xs text-muted-foreground truncate">{title}</p>
          {/* 指标数值 */}
          <p className="text-lg font-semibold leading-tight">{value}</p>
          {/* 附加描述 */}
          {subtitle && (
            <p className="text-xs text-muted-foreground">{subtitle}</p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

/**
 * 功能：
 *     评估仪表盘主组件。
 *     组合所有子组件（雷达图、趋势图、用例卡片、结果表格、评估按钮），
 *     管理数据获取和刷新逻辑。
 *
 * 布局结构：
 *     - 顶部：统计概览卡片行（成功率、安全率、平均步骤、平均成本、Judge 分）
 *     - 中间：RadarChartCard + TrendChartCard 并排
 *     - 底部：EvalCaseCard 列表 + EvalResultTable
 *
 * 参数：
 *     无。
 *
 * 返回：
 *     React.ReactNode: 评估仪表盘。
 */
export function EvalDashboard() {
  // 评估统计数据
  const [stats, setStats] = useState<EvalStats | null>(null);
  // 评估用例列表
  const [cases, setCases] = useState<EvalCase[]>([]);
  // 评估结果列表
  const [results, setResults] = useState<EvalResult[]>([]);
  // 数据加载状态
  const [loading, setLoading] = useState(true);
  // 错误信息
  const [error, setError] = useState<string | null>(null);

  /**
   * 功能：
   *     从后端 API 并行加载所有评估相关数据。
   *     包含统计数据、用例列表和结果列表三个请求。
   *     加载过程中设置 loading 状态，失败时设置错误信息。
   */
  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      // 并行请求三个接口，减少等待时间
      const [statsData, casesData, resultsData] = await Promise.all([
        getEvalStats(),
        listEvalCases(),
        listEvalResults(),
      ]);
      setStats(statsData);
      setCases(casesData.cases);
      setResults(resultsData.results);
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载评估数据失败");
    } finally {
      setLoading(false);
    }
  }, []);

  // 组件挂载时加载数据
  useEffect(() => {
    loadData();
  }, [loadData]);

  /**
   * 功能：
   *     提取所有活跃用例的 ID 列表。
   *     用于传递给 RunEvalButton 以触发全部活跃用例的评估。
   */
  const activeCaseIds = cases.filter((c) => c.is_active).map((c) => c.id);

  // 加载状态骨架
  if (loading) {
    return (
      <div className="space-y-6">
        {/* 统计卡片骨架 */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <div
              key={i}
              className="h-20 rounded-xl bg-muted/50 animate-pulse"
            />
          ))}
        </div>
        {/* 图表骨架 */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="h-[380px] rounded-xl bg-muted/50 animate-pulse" />
          <div className="h-[380px] rounded-xl bg-muted/50 animate-pulse" />
        </div>
        {/* 表格骨架 */}
        <div className="h-60 rounded-xl bg-muted/50 animate-pulse" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* 错误提示 */}
      {error && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {/* 顶部：统计概览卡片行 */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <StatItem
          icon={<TrendingUp className="size-4" />}
          title="任务成功率"
          value={stats ? `${stats.task_success_rate.toFixed(1)}%` : "--"}
          subtitle={stats ? `${stats.total_evaluations} 次评估` : undefined}
        />
        <StatItem
          icon={<ShieldCheck className="size-4" />}
          title="安全率"
          value={
            stats
              ? `${(100 - stats.security_violation_rate).toFixed(1)}%`
              : "--"
          }
        />
        <StatItem
          icon={<Footprints className="size-4" />}
          title="平均步骤"
          value={stats ? `${stats.avg_loop_efficiency}` : "--"}
        />
        <StatItem
          icon={<DollarSign className="size-4" />}
          title="平均成本"
          value={stats ? `$${stats.avg_cost_usd.toFixed(3)}` : "--"}
        />
        <StatItem
          icon={<Star className="size-4" />}
          title="Judge 分"
          value={
            stats ? `${stats.avg_report_quality_score.toFixed(1)}/10` : "--"
          }
        />
      </div>

      {/* 中间：雷达图 + 趋势图并排 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <RadarChartCard stats={stats} />
        <TrendChartCard trend={stats?.trend ?? []} />
      </div>

      <Separator />

      {/* 底部：用例列表 */}
      {cases.length > 0 && (
        <div>
          <h3 className="text-base font-medium mb-3">评估用例</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {cases.map((evalCase) => (
              <EvalCaseCard key={evalCase.id} evalCase={evalCase} />
            ))}
          </div>
        </div>
      )}

      {/* 底部：评估结果表格 */}
      <div>
        <h3 className="text-base font-medium mb-3">评估结果</h3>
        <Card>
          <EvalResultTable results={results} cases={cases} />
        </Card>
      </div>

      {/* 悬浮的评估触发按钮（固定在右下角） */}
      <div className="fixed bottom-6 right-6 z-50">
        <RunEvalButton caseIds={activeCaseIds} onComplete={loadData} />
      </div>
    </div>
  );
}
