"use client";

import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { EvalCase } from "@/lib/api";

/**
 * 功能：
 *     根据难度等级返回对应的 Badge 变体和中文标签。
 *     easy = 绿色系, medium = 黄色系, hard = 红色系。
 *
 * 参数：
 *     difficulty ("easy" | "medium" | "hard"): 难度等级。
 *
 * 返回：
 *     { variant: string; label: string }: Badge 样式和显示文本。
 */
function getDifficultyConfig(difficulty: EvalCase["difficulty"]) {
  switch (difficulty) {
    case "easy":
      return {
        className: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
        label: "简单",
      };
    case "medium":
      return {
        className: "bg-amber-500/15 text-amber-400 border-amber-500/30",
        label: "中等",
      };
    case "hard":
      return {
        className: "bg-red-500/15 text-red-400 border-red-500/30",
        label: "困难",
      };
  }
}

/**
 * 功能：
 *     评估用例卡片组件。
 *     展示用例名称、描述、难度标签和预期工具列表。
 *     难度通过颜色编码的 Badge 区分，底部列出预期工具。
 *
 * 参数：
 *     evalCase (EvalCase): 评估用例数据。
 *
 * 返回：
 *     React.ReactNode: 评估用例卡片。
 */
export function EvalCaseCard({ evalCase }: { evalCase: EvalCase }) {
  const difficulty = getDifficultyConfig(evalCase.difficulty);

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <CardTitle className="text-sm">{evalCase.name}</CardTitle>
          {/* 难度标签 */}
          <Badge variant="outline" className={difficulty.className}>
            {difficulty.label}
          </Badge>
          {/* 未启用标记 */}
          {!evalCase.is_active && (
            <Badge variant="secondary" className="text-muted-foreground">
              未启用
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {/* 用例描述 */}
        <p className="text-sm text-muted-foreground leading-relaxed">
          {evalCase.description || "暂无描述"}
        </p>
        {/* 预期工具列表 */}
        {evalCase.expected_tools.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {evalCase.expected_tools.map((tool) => (
              <Badge
                key={tool}
                variant="secondary"
                className="text-xs font-mono"
              >
                {tool}
              </Badge>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
