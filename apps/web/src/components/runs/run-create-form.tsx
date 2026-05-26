/**
 * Run 创建表单组件。
 *
 * 使用 Dialog 弹窗收集用户输入的 goal 文本，
 * 提交后调用 createRun API 创建新的 Agent Run，
 * 成功后自动跳转到新 Run 的详情页。
 */

"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { createRun } from "@/lib/api";

/**
 * 功能：
 *     渲染创建 Run 的 Dialog 表单。
 *     点击触发按钮打开弹窗，输入 goal 后提交创建。
 *     创建中禁用按钮和输入框，防止重复提交。
 *     创建成功后自动关闭弹窗并跳转到 Run 详情页。
 *
 * 参数：
 *     无（通过内部状态管理弹窗开关和表单数据）。
 *
 * 返回：
 *     React.ReactNode: 包含触发按钮和创建表单弹窗的组件。
 *
 * 示例：
 *     <RunCreateForm />
 */
export function RunCreateForm() {
  const router = useRouter();

  // 弹窗开关状态
  const [open, setOpen] = useState(false);
  // goal 输入值
  const [goal, setGoal] = useState("");
  // 提交加载状态
  const [submitting, setSubmitting] = useState(false);
  // 错误提示信息
  const [error, setError] = useState<string | null>(null);

  /**
   * 功能：
   *     处理表单提交，创建新的 Run。
   *     校验输入后调用 API，成功后跳转详情页。
   *
   * 参数：
   *     e (React.FormEvent): 表单提交事件。
   */
  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!goal.trim() || submitting) return;

    setSubmitting(true);
    setError(null);

    try {
      const run = await createRun(goal.trim());
      // 关闭弹窗并重置表单
      setOpen(false);
      setGoal("");
      // 跳转到新创建的 Run 详情页
      router.push(`/runs/${run.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建失败，请重试");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      {/* 触发按钮 */}
      <DialogTrigger
        render={
          <Button>
            <Plus className="size-4" />
            创建 Run
          </Button>
        }
      />

      <DialogContent>
        <DialogHeader>
          <DialogTitle>创建新的 Agent Run</DialogTitle>
          <DialogDescription>
            输入一个明确的目标，Agent 将自动规划并执行任务。
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          {/* Goal 输入框 */}
          <div className="flex flex-col gap-2">
            <Input
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              placeholder="例如：分析最近一周的销售数据并生成报告"
              disabled={submitting}
              autoFocus
            />
            {/* 错误提示 */}
            {error && (
              <p className="text-xs text-destructive">{error}</p>
            )}
          </div>

          {/* 底部操作按钮 */}
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setOpen(false)}
              disabled={submitting}
            >
              取消
            </Button>
            <Button
              type="submit"
              disabled={submitting || !goal.trim()}
            >
              {submitting ? (
                <>
                  <Loader2 className="size-4 animate-spin" />
                  创建中...
                </>
              ) : (
                "开始运行"
              )}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
