/**
 * Runs Dashboard 页面。
 *
 * 专业的 Run 列表仪表盘，包含：
 * - 顶部标题栏和创建按钮
 * - 状态筛选 Tabs（All / Running / Completed / Failed）
 * - RunCard 卡片网格布局
 * - 空状态引导提示
 */

"use client";

import { useEffect, useState, useMemo } from "react";
import { Inbox, Rocket } from "lucide-react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { listRuns, type Run } from "@/lib/api";
import { RunCard } from "@/components/runs/run-card";
import { RunCreateForm } from "@/components/runs/run-create-form";

/**
 * 状态筛选 Tab 的值类型。
 * 空字符串表示 "全部"，其他值对应具体状态。
 */
type FilterTab = "" | "running" | "completed" | "failed";

/**
 * 功能：
 *     Runs Dashboard 主页面。
 *     加载 Run 列表数据，提供状态筛选和创建 Run 的入口。
 *     使用网格布局展示 RunCard 卡片，支持响应式适配。
 *
 * 参数：
 *     无（Next.js 页面组件）。
 *
 * 返回：
 *     React.ReactNode: Dashboard 页面内容。
 */
export default function RunsPage() {
  // Run 列表数据
  const [runs, setRuns] = useState<Run[]>([]);
  // 数据加载状态
  const [loading, setLoading] = useState(true);
  // 错误信息
  const [error, setError] = useState<string | null>(null);
  // 当前选中的状态筛选 Tab
  const [activeTab, setActiveTab] = useState<FilterTab>("");

  useEffect(() => {
    loadRuns();
  }, []);

  /**
   * 功能：
   *     从后端 API 加载 Run 列表数据。
   *     加载过程中设置 loading 状态，失败时设置错误信息。
   */
  async function loadRuns() {
    try {
      setLoading(true);
      const data = await listRuns();
      setRuns(data.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }

  /**
   * 功能：
   *     根据当前选中的筛选 Tab 过滤 Run 列表。
   *     空字符串表示不筛选，返回全部 Run。
   */
  const filteredRuns = useMemo(() => {
    if (!activeTab) return runs;
    // running 筛选同时包含 planning 状态
    if (activeTab === "running") {
      return runs.filter((r) => r.status === "running" || r.status === "planning");
    }
    return runs.filter((r) => r.status === activeTab);
  }, [runs, activeTab]);

  /**
   * 功能：
   *     统计指定状态的 Run 数量。
   *     running 包含 planning 状态的 Run。
   *
   * 参数：
   *     status (FilterTab): 状态筛选值。
   *
   * 返回：
   *     number: 符合条件的 Run 数量。
   */
  function countByStatus(status: FilterTab): number {
    if (!status) return runs.length;
    if (status === "running") {
      return runs.filter((r) => r.status === "running" || r.status === "planning").length;
    }
    return runs.filter((r) => r.status === status).length;
  }

  return (
    <div className="h-full flex flex-col">
      {/* 顶部标题栏 */}
      <div className="flex items-center justify-between border-b border-border px-6 py-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Runs</h1>
          <p className="text-sm text-muted-foreground mt-0.5">
            管理和监控 Agent 运行任务
          </p>
        </div>
        <RunCreateForm />
      </div>

      {/* 内容区域 */}
      <div className="flex-1 overflow-auto px-6 py-4">
        {/* 错误提示 */}
        {error && (
          <div className="mb-4 rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            {error}
          </div>
        )}

        {/* 加载状态骨架 */}
        {loading && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <div
                key={i}
                className="h-40 rounded-xl bg-muted/50 animate-pulse"
              />
            ))}
          </div>
        )}

        {/* 非加载状态：展示筛选 Tabs 和卡片网格 */}
        {!loading && (
          <Tabs
            value={activeTab}
            onValueChange={(val) => setActiveTab(val as FilterTab)}
          >
            {/* 状态筛选 Tabs */}
            <TabsList>
              <TabsTrigger value="">
                全部
                <span className="ml-1 text-xs text-muted-foreground">
                  {countByStatus("")}
                </span>
              </TabsTrigger>
              <TabsTrigger value="running">
                进行中
                <span className="ml-1 text-xs text-muted-foreground">
                  {countByStatus("running")}
                </span>
              </TabsTrigger>
              <TabsTrigger value="completed">
                已完成
                <span className="ml-1 text-xs text-muted-foreground">
                  {countByStatus("completed")}
                </span>
              </TabsTrigger>
              <TabsTrigger value="failed">
                失败
                <span className="ml-1 text-xs text-muted-foreground">
                  {countByStatus("failed")}
                </span>
              </TabsTrigger>
            </TabsList>

            {/* 所有 Tab 共享同一内容区域，通过 filteredRuns 动态过滤 */}
            <TabsContent value={activeTab} className="mt-4">
              {/* 空状态：无 Run 数据 */}
              {filteredRuns.length === 0 && runs.length === 0 && (
                <div className="flex flex-col items-center justify-center py-20 text-center">
                  <div className="rounded-full bg-muted p-4 mb-4">
                    <Inbox className="size-8 text-muted-foreground" />
                  </div>
                  <h3 className="text-base font-medium mb-1">还没有任何 Run</h3>
                  <p className="text-sm text-muted-foreground max-w-sm">
                    点击右上角「创建 Run」按钮，输入目标开始你的第一次 Agent 运行。
                  </p>
                </div>
              )}

              {/* 空状态：当前筛选无结果 */}
              {filteredRuns.length === 0 && runs.length > 0 && (
                <div className="flex flex-col items-center justify-center py-16 text-center">
                  <div className="rounded-full bg-muted p-4 mb-4">
                    <Rocket className="size-8 text-muted-foreground" />
                  </div>
                  <h3 className="text-base font-medium mb-1">当前筛选无结果</h3>
                  <p className="text-sm text-muted-foreground">
                    尝试切换到其他状态标签查看。
                  </p>
                </div>
              )}

              {/* RunCard 网格布局 */}
              {filteredRuns.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {filteredRuns.map((run) => (
                    <RunCard key={run.id} run={run} />
                  ))}
                </div>
              )}
            </TabsContent>
          </Tabs>
        )}
      </div>
    </div>
  );
}
