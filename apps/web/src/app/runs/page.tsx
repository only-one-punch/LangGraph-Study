"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { createRun, listRuns, type Run } from "@/lib/api";

const STATUS_COLORS: Record<string, string> = {
  created: "bg-gray-500/20 text-gray-400",
  planning: "bg-purple-500/20 text-purple-400",
  running: "bg-blue-500/20 text-blue-400 animate-pulse",
  completed: "bg-green-500/20 text-green-400",
  failed: "bg-red-500/20 text-red-400",
  cancelled: "bg-yellow-500/20 text-yellow-400",
};

export default function RunsPage() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [goal, setGoal] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadRuns();
  }, []);

  async function loadRuns() {
    try {
      const data = await listRuns();
      setRuns(data.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载失败");
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!goal.trim() || loading) return;

    setLoading(true);
    setError(null);
    try {
      const run = await createRun(goal.trim());
      window.location.href = `/runs/${run.id}`;
    } catch (e) {
      setError(e instanceof Error ? e.message : "创建失败");
      setLoading(false);
    }
  }

  function formatDate(iso: string) {
    return new Date(iso).toLocaleString("zh-CN", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  }

  function truncateId(id: string) {
    return id.slice(0, 8) + "...";
  }

  return (
    <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)]">
      <div className="max-w-4xl mx-auto px-4 py-8">
        <h1 className="text-2xl font-bold mb-6">Agent Runs</h1>

        {/* 新建 Run 表单 */}
        <form onSubmit={handleSubmit} className="mb-8 flex gap-3">
          <input
            type="text"
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            placeholder="输入 Agent 运行目标..."
            className="flex-1 px-4 py-2 rounded-lg border border-gray-700 bg-gray-900 text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500"
            disabled={loading}
          />
          <button
            type="submit"
            disabled={loading || !goal.trim()}
            className="px-6 py-2 rounded-lg bg-blue-600 text-white font-medium hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {loading ? "创建中..." : "创建 Run"}
          </button>
        </form>

        {error && (
          <div className="mb-4 px-4 py-2 rounded-lg bg-red-500/20 text-red-400 text-sm">
            {error}
          </div>
        )}

        {/* Run 列表 */}
        <div className="space-y-3">
          {runs.length === 0 && (
            <p className="text-gray-500 text-center py-12">
              暂无 Run 记录，创建你的第一个 Run 吧
            </p>
          )}
          {runs.map((run) => (
            <Link
              key={run.id}
              href={`/runs/${run.id}`}
              className="block p-4 rounded-lg border border-gray-800 bg-gray-900/50 hover:border-gray-600 transition-colors"
            >
              <div className="flex items-center justify-between">
                <div className="flex-1 min-w-0">
                  <p className="font-medium truncate">{run.goal}</p>
                  <p className="text-sm text-gray-500 mt-1">
                    <span className="font-mono">{truncateId(run.id)}</span>
                    <span className="mx-2">·</span>
                    {formatDate(run.created_at)}
                  </p>
                </div>
                <span
                  className={`px-3 py-1 rounded-full text-xs font-medium ${STATUS_COLORS[run.status] || "bg-gray-500/20 text-gray-400"}`}
                >
                  {run.status}
                </span>
              </div>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
