"use client";

import { useRouter } from "next/navigation";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import type { EvalResult, EvalCase } from "@/lib/api";

/**
 * 功能：
 *     评估结果表格组件。
 *     展示所有评估结果的详细数据，包含用例名称、任务状态、
 *     工具正确率、步骤数、运行成本、Judge 评分和执行时间。
 *     失败行使用红色高亮，点击行可跳转到对应 Run 详情页。
 *
 * 参数：
 *     results (EvalResult[]): 评估结果列表。
 *     cases (EvalCase[]): 评估用例列表，用于关联用例名称。
 *
 * 返回：
 *     React.ReactNode: 评估结果表格。
 */
export function EvalResultTable({
  results,
  cases,
}: {
  results: EvalResult[];
  cases: EvalCase[];
}) {
  const router = useRouter();

  // 构建用例 ID 到名称的映射，方便表格中显示用例名称
  const caseNameMap = new Map(cases.map((c) => [c.id, c.name]));

  /**
   * 功能：
   *     格式化时间为简短的日期时间字符串。
   *
   * 参数：
   *     dateStr (string): ISO 格式的时间字符串。
   *
   * 返回：
   *     string: 格式化后的时间字符串。
   */
  function formatTime(dateStr: string): string {
    const date = new Date(dateStr);
    return `${date.getMonth() + 1}/${date.getDate()} ${date.getHours().toString().padStart(2, "0")}:${date.getMinutes().toString().padStart(2, "0")}`;
  }

  /**
   * 功能：
   *     点击表格行时跳转到对应 Run 的详情页。
   *
   * 参数：
   *     runId (string): Run 唯一标识。
   */
  function handleRowClick(runId: string) {
    router.push(`/runs/${runId}`);
  }

  // 空状态处理
  if (results.length === 0) {
    return (
      <div className="flex items-center justify-center py-12 text-muted-foreground text-sm">
        暂无评估结果
      </div>
    );
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>用例名称</TableHead>
          <TableHead>状态</TableHead>
          <TableHead>工具正确率</TableHead>
          <TableHead>步骤数</TableHead>
          <TableHead>成本</TableHead>
          <TableHead>Judge 分</TableHead>
          <TableHead>时间</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {results.map((result) => {
          // 任务失败的行使用红色高亮
          const isFailed = !result.task_success;

          return (
            <TableRow
              key={result.id}
              className={`cursor-pointer ${isFailed ? "bg-destructive/5 hover:bg-destructive/10" : ""}`}
              onClick={() => handleRowClick(result.run_id)}
            >
              {/* 用例名称：通过 ID 映射获取 */}
              <TableCell className="font-medium">
                {caseNameMap.get(result.eval_case_id) ?? result.eval_case_id}
              </TableCell>

              {/* 状态：成功 ✓ / 失败 ✗ */}
              <TableCell>
                {result.task_success ? (
                  <Badge className="bg-emerald-500/15 text-emerald-400 border-emerald-500/30">
                    ✓ 成功
                  </Badge>
                ) : (
                  <Badge className="bg-red-500/15 text-red-400 border-red-500/30">
                    ✗ 失败
                  </Badge>
                )}
              </TableCell>

              {/* 工具正确率 */}
              <TableCell>
                {(result.tool_correctness * 100).toFixed(0)}%
              </TableCell>

              {/* 步骤数 */}
              <TableCell>{result.loop_efficiency}</TableCell>

              {/* 运行成本 */}
              <TableCell>${result.cost_usd.toFixed(3)}</TableCell>

              {/* Judge 评分 */}
              <TableCell>{result.report_quality_score.toFixed(1)}</TableCell>

              {/* 执行时间 */}
              <TableCell className="text-muted-foreground">
                {formatTime(result.created_at)}
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}
