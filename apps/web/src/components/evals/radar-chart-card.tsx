"use client";

import {
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  Radar,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { EvalStats } from "@/lib/api";

/**
 * 功能：
 *     将评估统计数据映射为雷达图所需的 0-100 范围数据点。
 *     六个维度：任务成功率、安全率、工具正确率、循环效率、成本效率、质量分。
 *
 * 参数：
 *     stats (EvalStats): 后端返回的评估统计聚合数据。
 *
 * 返回：
 *     Array: 雷达图数据数组，每项包含 dimension 和 value 字段。
 */
function buildRadarData(stats: EvalStats) {
  // 将各维度指标标准化到 0-100 范围
  return [
    {
      dimension: "任务成功率",
      value: stats.task_success_rate,
    },
    {
      dimension: "安全率",
      // 安全率 = 100 - 安全违规率
      value: 100 - stats.security_violation_rate,
    },
    {
      dimension: "工具正确率",
      // 使用 task_success_rate 近似，因为后端暂不提供 avg_tool_correctness
      value: Math.min(100, stats.task_success_rate),
    },
    {
      dimension: "循环效率",
      // 20 步以下线性映射为 100，超过 20 步逐渐降低
      value: Math.max(0, Math.min(100, (20 - stats.avg_loop_efficiency) * 5)),
    },
    {
      dimension: "成本效率",
      // 成本越低效率越高，0.1 美元以下映射为满分
      value: Math.max(0, Math.min(100, (1 - stats.avg_cost_usd / 0.1) * 100)),
    },
    {
      dimension: "质量分",
      // 0-10 分映射到 0-100
      value: stats.avg_report_quality_score * 10,
    },
  ];
}

/**
 * 功能：
 *     评估雷达图卡片组件。
 *     使用 Recharts RadarChart 展示六维评估指标，
 *     暗黑主题适配，网格线灰色，填充色青蓝色半透明。
 *
 * 参数：
 *     stats (EvalStats | null): 评估统计数据，为 null 时显示空状态。
 *
 * 返回：
 *     React.ReactNode: 雷达图卡片。
 */
export function RadarChartCard({ stats }: { stats: EvalStats | null }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>评估雷达图</CardTitle>
      </CardHeader>
      <CardContent>
        {stats ? (
          <ResponsiveContainer width="100%" height={300}>
            <RadarChart data={buildRadarData(stats)}>
              {/* 网格线使用灰色，适配暗黑主题 */}
              <PolarGrid stroke="oklch(0.4 0 0)" />
              {/* 角度轴标签使用前景色 */}
              <PolarAngleAxis
                dataKey="dimension"
                tick={{ fill: "oklch(0.7 0.01 260)", fontSize: 12 }}
              />
              {/* 半径轴隐藏以保持简洁 */}
              <PolarRadiusAxis
                angle={90}
                domain={[0, 100]}
                tick={false}
                axisLine={false}
              />
              {/* 青蓝色半透明填充 */}
              <Radar
                name="评估指标"
                dataKey="value"
                stroke="oklch(0.72 0.15 195)"
                fill="oklch(0.72 0.15 195)"
                fillOpacity={0.25}
                strokeWidth={2}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "oklch(0.17 0.005 260)",
                  border: "1px solid oklch(0.28 0.01 260)",
                  borderRadius: "8px",
                  color: "oklch(0.94 0.005 260)",
                }}
              />
            </RadarChart>
          </ResponsiveContainer>
        ) : (
          /* 无数据时的空状态 */
          <div className="flex items-center justify-center h-[300px] text-muted-foreground text-sm">
            暂无评估数据
          </div>
        )}
      </CardContent>
    </Card>
  );
}
