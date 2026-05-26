"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { getRun, type Run } from "@/lib/api";
import { TraceViewer } from "@/components/trace/trace-viewer";

/**
 * Trace 页面。
 *
 * 功能：
 *   展示 Run 的实时事件时间线。从路由参数获取 runId，
 *   先加载 Run 基础信息，再将 runId 传给 TraceViewer 建立 SSE 连接。
 *
 * 参数：
 *   params - Next.js 路由参数（Promise 形式，包含 id）
 */
export default function TracePage({ params }: { params: Promise<{ id: string }> }) {
  const [runId, setRunId] = useState<string>("");
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState<string | null>(null);

  // 解析路由参数
  useEffect(() => {
    params.then((p) => setRunId(p.id));
  }, [params]);

  // 加载 Run 基础信息
  useEffect(() => {
    if (!runId) return;
    getRun(runId).then(setRun).catch((e) => setError(e.message));
  }, [runId]);

  if (!runId) return null;

  return (
    <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)]">
      <div className="max-w-4xl mx-auto px-4 py-8">
        {/* 导航：返回 Run 详情 */}
        <Link
          href={`/runs/${runId}`}
          className="text-blue-400 hover:text-blue-300 text-sm mb-4 inline-block"
        >
          &larr; 返回 Run 详情
        </Link>

        {/* 页面标题 */}
        <div className="flex items-center gap-3 mb-6">
          <h1 className="text-xl font-bold">Trace</h1>
          {run && (
            <span className="text-sm text-gray-500 font-mono">
              {run.goal.length > 50 ? `${run.goal.slice(0, 50)}...` : run.goal}
            </span>
          )}
        </div>

        {/* 错误提示 */}
        {error && (
          <div className="mb-4 px-4 py-2 rounded-lg bg-red-500/20 text-red-400 text-sm">
            {error}
          </div>
        )}

        {/* Trace Viewer 事件时间线 */}
        <TraceViewer runId={runId} initialRun={run} />
      </div>
    </div>
  );
}
