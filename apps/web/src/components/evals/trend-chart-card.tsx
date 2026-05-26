"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { TrendPoint } from "@/lib/api";

/**
 * 功能：
 *     成功率趋势折线图卡片。
 *     使用 Recharts LineChart 展示评估成功率随时间的变化趋势，
 *     X 轴为日期，Y 轴为成功率百分比，青蓝色线条带点标记。
 *
 * 参数：
 *     trend (TrendPoint[]): 趋势数据点数组。空数组时显示空状态。
 *
 * 返回：
 *     React.ReactNode: 趋势图卡片。
 */
export function TrendChartCard({ trend }: { trend: TrendPoint[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>成功率趋势</CardTitle>
      </CardHeader>
      <CardContent>
        {trend.length > 0 ? (
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={trend}>
              {/* 网格线使用暗色，适配暗黑主题 */}
              <CartesianGrid
                stroke="oklch(0.28 0.01 260)"
                strokeDasharray="3 3"
              />
              {/* X 轴：日期，使用短格式显示 */}
              <XAxis
                dataKey="date"
                tick={{ fill: "oklch(0.7 0.01 260)", fontSize: 12 }}
                tickFormatter={(value: string) => {
                  // 只显示月-日部分
                  const parts = value.split("-");
                  return parts.length >= 3
                    ? `${parts[1]}-${parts[2]}`
                    : value;
                }}
              />
              {/* Y 轴：成功率百分比 */}
              <YAxis
                domain={[0, 100]}
                tick={{ fill: "oklch(0.7 0.01 260)", fontSize: 12 }}
                tickFormatter={(value: number) => `${value}%`}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "oklch(0.17 0.005 260)",
                  border: "1px solid oklch(0.28 0.01 260)",
                  borderRadius: "8px",
                  color: "oklch(0.94 0.005 260)",
                }}
                formatter={(value) => [`${value}%`, "成功率"]}
              />
              {/* 青蓝色折线，带圆点标记 */}
              <Line
                type="monotone"
                dataKey="task_success_rate"
                stroke="oklch(0.72 0.15 195)"
                strokeWidth={2}
                dot={{
                  fill: "oklch(0.72 0.15 195)",
                  stroke: "oklch(0.72 0.15 195)",
                  r: 4,
                }}
                activeDot={{
                  r: 6,
                  fill: "oklch(0.72 0.15 195)",
                  stroke: "oklch(0.94 0.005 260)",
                  strokeWidth: 2,
                }}
              />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          /* 无数据时的空状态 */
          <div className="flex items-center justify-center h-[300px] text-muted-foreground text-sm">
            暂无趋势数据
          </div>
        )}
      </CardContent>
    </Card>
  );
}
