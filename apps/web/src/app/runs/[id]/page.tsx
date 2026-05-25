"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { getRun, cancelRun, createEventSource, type Run, type AgentEvent, type ToolCall, getToolCalls } from "@/lib/api";

const STATUS_COLORS: Record<string, string> = {
  created: "bg-gray-500/20 text-gray-400",
  planning: "bg-purple-500/20 text-purple-400",
  running: "bg-blue-500/20 text-blue-400 animate-pulse",
  completed: "bg-green-500/20 text-green-400",
  failed: "bg-red-500/20 text-red-400",
  cancelled: "bg-yellow-500/20 text-yellow-400",
};

const TERMINAL_STATES = new Set(["completed", "failed", "cancelled"]);

const TOOL_CALL_STATUS_COLORS: Record<string, string> = {
  pending: "text-gray-400",
  success: "text-green-400",
  error: "text-red-400",
  timeout: "text-yellow-400",
  permission_denied: "text-orange-400",
};

export default function RunDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const [runId, setRunId] = useState<string>("");
  const [run, setRun] = useState<Run | null>(null);
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [sseStatus, setSseStatus] = useState<"connecting" | "connected" | "closed">("connecting");
  const [toolCalls, setToolCalls] = useState<ToolCall[]>([]);

  // 解析 params
  useEffect(() => {
    params.then((p) => setRunId(p.id));
  }, [params]);

  // 加载 Run 详情
  useEffect(() => {
    if (!runId) return;
    getRun(runId).then(setRun).catch((e) => setError(e.message));
  }, [runId]);

  // SSE 连接
  useEffect(() => {
    if (!runId) return;

    const es = createEventSource(runId);
    setSseStatus("connecting");

    es.onopen = () => setSseStatus("connected");

    es.onmessage = (e) => {
      try {
        const event: AgentEvent = JSON.parse(e.data);
        setEvents((prev) => {
          // 去重：按 sequence 排序后去重
          const exists = prev.some((ev) => ev.sequence === event.sequence);
          if (exists) return prev;
          const next = [...prev, event].sort((a, b) => a.sequence - b.sequence);
          return next;
        });

        // 检测终态事件，关闭 SSE
        if (
          event.event_type === "run.completed" ||
          event.event_type === "run.failed" ||
          event.event_type === "run.cancelled"
        ) {
          es.close();
          setSseStatus("closed");
          // 刷新 run 状态和工具调用记录
          getRun(runId).then(setRun);
          refreshToolCalls();
        }
      } catch {
        // 忽略解析错误
      }
    };

    es.onerror = () => {
      setSseStatus("closed");
      es.close();
    };

    return () => {
      es.close();
    };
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

  const refreshToolCalls = useCallback(async () => {
    if (!runId) return;
    try {
      const res = await getToolCalls(runId);
      setToolCalls(res.items);
    } catch {
      // 工具调用加载失败不影响主流程
    }
  }, [runId]);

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
            {/* Run 信息 */}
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
              {run.status === "created" && events.length === 0 && (
                <p className="mt-2 text-sm text-yellow-400">
                  等待 Worker 启动... 请确认 Celery Worker 已运行（make worker）
                </p>
              )}
            </div>

            {/* SSE 连接状态 */}
            <div className="mb-3 flex items-center gap-2 text-sm text-gray-500">
              <span
                className={`w-2 h-2 rounded-full ${
                  sseStatus === "connected"
                    ? "bg-green-400"
                    : sseStatus === "connecting"
                      ? "bg-yellow-400 animate-pulse"
                      : "bg-gray-500"
                }`}
              />
              {sseStatus === "connected"
                ? "实时连接中"
                : sseStatus === "connecting"
                  ? "连接中..."
                  : TERMINAL_STATES.has(run.status)
                    ? "运行已结束"
                    : "连接已断开"}
            </div>

            {/* 事件日志 */}
            <div className="rounded-lg border border-gray-800 bg-gray-950 overflow-hidden">
              <div className="px-4 py-2 border-b border-gray-800 text-sm text-gray-500 font-mono">
                事件日志 ({events.length})
              </div>
              <div className="max-h-[600px] overflow-y-auto font-mono text-sm">
                {events.length === 0 && sseStatus === "connecting" && (
                  <div className="px-4 py-8 text-center text-gray-600">
                    等待事件...
                  </div>
                )}
                {events.map((evt) => {
                  const isToolCall = evt.event_type === "tool.call";
                  const isToolResult = evt.event_type === "tool.result";
                  const data = evt.data || {};

                  return (
                    <div
                      key={evt.id}
                      className="px-4 py-2 border-b border-gray-800/50 hover:bg-gray-900/50"
                    >
                      <div className="flex items-center gap-3">
                        <span className="text-gray-600 text-xs">
                          {formatTime(evt.created_at || null)}
                        </span>
                        <span
                          className={
                            isToolCall
                              ? "text-amber-400"
                              : isToolResult
                                ? "text-emerald-400"
                                : "text-blue-400"
                          }
                        >
                          {evt.event_type}
                        </span>
                        {evt.agent_name && (
                          <span className="text-purple-400 text-xs">
                            [{evt.agent_name}]
                          </span>
                        )}
                        {isToolCall && data.tool_name ? (
                          <span className="text-cyan-400 text-xs font-semibold">
                            {String(data.tool_name)}
                          </span>
                        ) : null}
                        {isToolResult && data.status ? (
                          <span
                            className={`text-xs ${TOOL_CALL_STATUS_COLORS[String(data.status)] || "text-gray-400"}`}
                          >
                            {String(data.status)}
                          </span>
                        ) : null}
                        {isToolResult && data.duration_ms != null ? (
                          <span className="text-gray-600 text-xs">
                            {String(data.duration_ms)}ms
                          </span>
                        ) : null}
                      </div>
                      {isToolCall && data.input ? (
                        <details className="mt-1" open>
                          <summary className="text-amber-500/70 text-xs cursor-pointer hover:text-amber-400">
                            input
                          </summary>
                          <pre className="text-xs text-gray-500 mt-1 whitespace-pre-wrap">
                            {JSON.stringify(data.input, null, 2)}
                          </pre>
                        </details>
                      ) : null}
                      {isToolResult && (data.output || data.error_code) ? (
                        <details className="mt-1" open>
                          <summary className="text-emerald-500/70 text-xs cursor-pointer hover:text-emerald-400">
                            {data.error_code ? "error" : "output"}
                          </summary>
                          <pre className="text-xs text-gray-500 mt-1 whitespace-pre-wrap">
                            {JSON.stringify(data.error_code ? { error_code: data.error_code, message: data.output } : data.output, null, 2)}
                          </pre>
                        </details>
                      ) : null}
                      {evt.data && !isToolCall && !isToolResult && (
                        <details className="mt-1">
                          <summary className="text-gray-600 text-xs cursor-pointer hover:text-gray-400">
                            data
                          </summary>
                          <pre className="text-xs text-gray-500 mt-1 whitespace-pre-wrap">
                            {JSON.stringify(evt.data, null, 2)}
                          </pre>
                        </details>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* 工具调用面板 */}
            {toolCalls.length > 0 && (
              <details className="mt-4 rounded-lg border border-gray-800 bg-gray-950 overflow-hidden" open>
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
          </>
        ) : (
          <div className="text-center py-12 text-gray-500">加载中...</div>
        )}
      </div>
    </div>
  );
}
