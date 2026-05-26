"use client";

import dynamic from "next/dynamic";
import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  getRun,
  cancelRun,
  getToolCalls,
  getRunTasks,
  type Run,
  type ToolCall,
  type AgentTask,
} from "@/lib/api";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { TraceViewer } from "@/components/trace/trace-viewer";

// React Flow 不支持 SSR，必须使用 next/dynamic + ssr: false 动态导入
const AgentGraph = dynamic(
  () => import("@/components/agent-graph/agent-graph"),
  { ssr: false },
);

/**
 * Run 状态对应的 Badge 配色方案。
 */
const STATUS_COLORS: Record<string, string> = {
  created: "bg-gray-500/20 text-gray-400",
  planning: "bg-purple-500/20 text-purple-400",
  running: "bg-blue-500/20 text-blue-400 animate-pulse",
  completed: "bg-green-500/20 text-green-400",
  failed: "bg-red-500/20 text-red-400",
  cancelled: "bg-yellow-500/20 text-yellow-400",
};

/** Run 终态集合 */
const TERMINAL_STATES = new Set(["completed", "failed", "cancelled"]);

/**
 * 工具调用状态对应的文字颜色。
 */
const TOOL_CALL_STATUS_COLORS: Record<string, string> = {
  pending: "text-gray-400",
  success: "text-green-400",
  error: "text-red-400",
  timeout: "text-yellow-400",
  permission_denied: "text-orange-400",
};

/**
 * 子任务状态对应的文字颜色。
 */
const TASK_STATUS_COLORS: Record<string, string> = {
  pending: "text-gray-500",
  running: "text-blue-400 animate-pulse",
  completed: "text-green-400",
  failed: "text-red-400",
  skipped: "text-yellow-400",
};

/**
 * Run Detail 页面。
 *
 * 功能：
 *   展示单个 Run 的详细信息，使用 Tab 布局组织三个面板：
 *   - Overview: Run 基本信息卡片 + Agent 执行拓扑图 + 子任务 + 工具调用面板
 *   - Trace: 实时事件时间线（使用独立的 TraceViewer 组件）
 *   - Sandbox: 沙箱执行环境
 *
 * 参数：
 *   params - Next.js 路由参数（Promise 形式，包含 id）
 */
export default function RunDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const [runId, setRunId] = useState<string>("");
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [toolCalls, setToolCalls] = useState<ToolCall[]>([]);
  const [tasks, setTasks] = useState<AgentTask[]>([]);

  // 解析路由参数
  useEffect(() => {
    params.then((p) => setRunId(p.id));
  }, [params]);

  // 加载 Run 详情
  useEffect(() => {
    if (!runId) return;
    getRun(runId).then(setRun).catch((e) => setError(e.message));
  }, [runId]);

  const handleCancel = useCallback(async () => {
    if (!runId || !confirm("确认取消此 Run？")) return;
    try {
      const updated = await cancelRun(runId);
      setRun(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : "取消失败");
    }
  }, [runId]);

  /**
   * 刷新工具调用记录和子任务列表。
   * 仅在 Run 到达终态时调用一次。
   */
  const refreshToolCalls = useCallback(async () => {
    if (!runId) return;
    try {
      const [tcRes, taskRes] = await Promise.all([
        getToolCalls(runId),
        getRunTasks(runId),
      ]);
      setToolCalls(tcRes.items);
      setTasks(taskRes.items);
    } catch {
      // 工具调用加载失败不影响主流程
    }
  }, [runId]);

  // Run 到达终态时刷新工具调用记录
  useEffect(() => {
    if (run && TERMINAL_STATES.has(run.status)) {
      refreshToolCalls();
    }
  }, [run?.status, refreshToolCalls, run]);

  /**
   * 格式化 ISO 时间字符串为本地时间显示。
   */
  function formatTime(iso: string | null) {
    if (!iso) return "-";
    return new Date(iso).toLocaleString("zh-CN", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  }

  if (!runId) return null;

  return (
    <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)]">
      <div className="max-w-4xl mx-auto px-4 py-8">
        {/* 导航 */}
        <Link
          href="/runs"
          className="text-blue-400 hover:text-blue-300 text-sm mb-4 inline-block"
        >
          &larr; 返回列表
        </Link>

        {error && (
          <div className="mb-4 px-4 py-2 rounded-lg bg-red-500/20 text-red-400 text-sm">
            {error}
          </div>
        )}

        {run ? (
          <>
            {/* Run 信息头部（始终显示，不受 Tab 切换影响） */}
            <div className="mb-6 p-4 rounded-lg border border-gray-800 bg-gray-900/50">
              <div className="flex items-start justify-between">
                <div>
                  <h1 className="text-xl font-bold">{run.goal}</h1>
                  <p className="text-sm text-gray-500 mt-1 font-mono">{run.id}</p>
                </div>
                <div className="flex items-center gap-3">
                  <span
                    className={`px-3 py-1 rounded-full text-xs font-medium ${STATUS_COLORS[run.status] || ""}`}
                  >
                    {run.status}
                  </span>
                  {(run.status === "created" || run.status === "running") && (
                    <button
                      onClick={handleCancel}
                      className="px-3 py-1 rounded-lg bg-red-600/20 text-red-400 text-sm hover:bg-red-600/30 transition-colors"
                    >
                      取消
                    </button>
                  )}
                </div>
              </div>
              {run.error_message && (
                <p className="mt-2 text-sm text-red-400">{run.error_message}</p>
              )}
              {/* 时间信息 */}
              <div className="mt-3 flex gap-4 text-xs text-gray-600 font-mono">
                {run.started_at && (
                  <span>开始: {formatTime(run.started_at)}</span>
                )}
                {run.completed_at && (
                  <span>完成: {formatTime(run.completed_at)}</span>
                )}
                <span>创建: {formatTime(run.created_at)}</span>
              </div>
            </div>

            {/* Tab 布局 */}
            <Tabs defaultValue="overview">
              <TabsList>
                <TabsTrigger value="overview">Overview</TabsTrigger>
                <TabsTrigger value="trace">Trace</TabsTrigger>
                <TabsTrigger value="sandbox">Sandbox</TabsTrigger>
              </TabsList>

              {/* Overview Tab */}
              <TabsContent value="overview">
                <div className="mt-4 space-y-4">
                  {/* Agent 执行拓扑图 */}
                  <div>
                    <h2 className="text-sm text-muted-foreground mb-2">Agent 执行拓扑</h2>
                    <AgentGraph runId={runId} />
                  </div>

                  {/* 子任务列表 */}
                  {tasks.length > 0 && (
                    <div className="rounded-lg border border-gray-800 bg-gray-950 overflow-hidden">
                      <div className="px-4 py-2 border-b border-gray-800 text-sm text-gray-500 font-mono">
                        子任务 ({tasks.length})
                      </div>
                      <div className="overflow-x-auto">
                        <table className="w-full text-xs font-mono">
                          <thead>
                            <tr className="border-b border-gray-800 text-gray-500">
                              <th className="px-3 py-2 text-left">#</th>
                              <th className="px-3 py-2 text-left">Agent</th>
                              <th className="px-3 py-2 text-left">描述</th>
                              <th className="px-3 py-2 text-left">状态</th>
                              <th className="px-3 py-2 text-left">输出</th>
                            </tr>
                          </thead>
                          <tbody>
                            {tasks.map((task) => (
                              <tr key={task.id} className="border-b border-gray-800/50 hover:bg-gray-900/50">
                                <td className="px-3 py-2 text-gray-600">{task.order_index}</td>
                                <td className="px-3 py-2 text-cyan-400">{task.agent_name}</td>
                                <td className="px-3 py-2 text-gray-400 max-w-[250px] truncate">{task.description}</td>
                                <td className={`px-3 py-2 ${TASK_STATUS_COLORS[task.status] || "text-gray-400"}`}>
                                  {task.status}
                                </td>
                                <td className="px-3 py-2 text-gray-500 max-w-[200px] truncate">
                                  {task.output_summary || "-"}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}

                  {/* 状态摘要卡片 */}
                  {run.state_summary && Object.keys(run.state_summary).length > 0 && (
                    <div className="rounded-lg border border-gray-800 bg-gray-900/50 overflow-hidden">
                      <div className="px-4 py-2 border-b border-gray-800 text-sm text-gray-500 font-mono">
                        状态摘要
                      </div>
                      <pre className="px-4 py-3 text-xs text-gray-400 font-mono whitespace-pre-wrap">
                        {JSON.stringify(run.state_summary, null, 2)}
                      </pre>
                    </div>
                  )}

                  {/* 工具调用面板 */}
                  {toolCalls.length > 0 && (
                    <details className="rounded-lg border border-gray-800 bg-gray-950 overflow-hidden" open>
                      <summary className="px-4 py-2 border-b border-gray-800 text-sm text-gray-500 font-mono cursor-pointer hover:text-gray-400">
                        工具调用 ({toolCalls.length})
                      </summary>
                      <div className="overflow-x-auto">
                        <table className="w-full text-xs font-mono">
                          <thead>
                            <tr className="border-b border-gray-800 text-gray-500">
                              <th className="px-3 py-2 text-left">工具</th>
                              <th className="px-3 py-2 text-left">调用方</th>
                              <th className="px-3 py-2 text-left">输入</th>
                              <th className="px-3 py-2 text-left">状态</th>
                              <th className="px-3 py-2 text-left">输出</th>
                              <th className="px-3 py-2 text-right">耗时</th>
                            </tr>
                          </thead>
                          <tbody>
                            {toolCalls.map((tc) => (
                              <tr key={tc.id} className="border-b border-gray-800/50 hover:bg-gray-900/50">
                                <td className="px-3 py-2 text-cyan-400">{tc.tool_name}</td>
                                <td className="px-3 py-2 text-gray-500">{tc.caller}</td>
                                <td className="px-3 py-2 text-gray-500 max-w-[200px] truncate">
                                  {tc.input_json ? JSON.stringify(tc.input_json) : "-"}
                                </td>
                                <td className={`px-3 py-2 ${TOOL_CALL_STATUS_COLORS[tc.status] || "text-gray-400"}`}>
                                  {tc.status}
                                </td>
                                <td className="px-3 py-2 text-gray-500 max-w-[200px] truncate">
                                  {tc.error_code ? (
                                    <span className="text-red-400">{tc.error_code}</span>
                                  ) : tc.output_json ? (
                                    JSON.stringify(tc.output_json)
                                  ) : (
                                    "-"
                                  )}
                                </td>
                                <td className="px-3 py-2 text-right text-gray-600">
                                  {tc.duration_ms != null ? `${tc.duration_ms}ms` : "-"}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </details>
                  )}

                  {/* 无工具调用时的提示 */}
                  {toolCalls.length === 0 && tasks.length === 0 && !TERMINAL_STATES.has(run.status) && (
                    <div className="text-center py-4 text-gray-600 text-xs">
                      查看实时事件时间线请切换到 <span className="text-primary font-medium">Trace</span> 标签页
                    </div>
                  )}
                </div>
              </TabsContent>

              {/* Trace Tab：内嵌 TraceViewer 组件，SSE 连接由 TraceViewer 管理 */}
              <TabsContent value="trace">
                <div className="mt-4">
                  <TraceViewer runId={runId} initialRun={run} />
                </div>
              </TabsContent>

              {/* Sandbox Tab：链接到独立沙箱页面 */}
              <TabsContent value="sandbox">
                <div className="mt-4">
                  <Link
                    href={`/runs/${runId}/sandbox`}
                    className="block rounded-lg border border-gray-800 bg-gray-900/50 p-8 text-center hover:border-gray-600 transition-colors"
                  >
                    <p className="text-sm text-gray-400 mb-2">查看沙箱文件浏览器</p>
                    <p className="text-xs text-muted-foreground">浏览 Run 的沙箱产物、查看文件内容</p>
                  </Link>
                </div>
              </TabsContent>
            </Tabs>
          </>
        ) : (
          <div className="text-center py-12 text-gray-500">加载中...</div>
        )}
      </div>
    </div>
  );
}
