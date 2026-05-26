"use client";

import { useState } from "react";
import { Loader2, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { runEvalSuite } from "@/lib/api";

/**
 * 功能：
 *     一键触发评估按钮组件。
 *     点击后调用后端 API 触发评估执行，按钮进入 Loading 状态（禁用 + spinner）。
 *     评估任务提交成功后调用 onComplete 回调刷新页面数据。
 *
 * 参数：
 *     caseIds (string[]): 要执行的评估用例 ID 列表。
 *     onComplete (() => void): 评估任务提交成功后的回调，用于刷新数据。
 *
 * 返回：
 *     React.ReactNode: 带有 Loading 状态的评估触发按钮。
 */
export function RunEvalButton({
  caseIds,
  onComplete,
}: {
  caseIds: string[];
  onComplete: () => void;
}) {
  // 是否正在提交评估任务
  const [loading, setLoading] = useState(false);
  // 错误提示信息
  const [error, setError] = useState<string | null>(null);

  /**
   * 功能：
   *     处理按钮点击事件。
   *     调用 runEvalSuite API 提交评估任务，
   *     成功后触发 onComplete 回调刷新数据，失败时显示错误提示。
   */
  async function handleClick() {
    try {
      setLoading(true);
      setError(null);
      await runEvalSuite(caseIds);
      // 评估任务已提交（202），通知父组件刷新数据
      onComplete();
    } catch (e) {
      setError(e instanceof Error ? e.message : "触发评估失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex items-center gap-2">
      <Button onClick={handleClick} disabled={loading || caseIds.length === 0}>
        {loading ? (
          /* Loading 状态：spinner + 文本 */
          <>
            <Loader2 className="size-4 animate-spin" />
            执行中...
          </>
        ) : (
          /* 正常状态：播放图标 + 文本 */
          <>
            <Play className="size-4" />
            运行评估
          </>
        )}
      </Button>
      {/* 错误提示 */}
      {error && (
        <span className="text-xs text-destructive">{error}</span>
      )}
    </div>
  );
}
