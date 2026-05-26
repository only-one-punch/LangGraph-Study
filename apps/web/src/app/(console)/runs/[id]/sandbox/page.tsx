"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import type { Artifact } from "@/lib/api";
import { listArtifacts } from "@/lib/api";
import { SandboxBrowser } from "@/components/sandbox/sandbox-browser";
import { ArrowLeft } from "lucide-react";

/**
 * 沙箱浏览器页面。
 *
 * 通过 URL 参数获取 runId，请求该 Run 的沙箱产物列表，
 * 然后渲染 SandboxBrowser 组件展示文件树和代码查看器。
 */
export default function SandboxPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const [runId, setRunId] = useState<string>("");
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // 解析 URL 参数中的 runId
  useEffect(() => {
    params.then((p) => setRunId(p.id));
  }, [params]);

  // 加载沙箱产物列表
  useEffect(() => {
    if (!runId) return;

    setLoading(true);
    listArtifacts(runId)
      .then((res) => {
        setArtifacts(res.items);
        setError(null);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [runId]);

  if (!runId) return null;

  return (
    <div className="min-h-screen bg-background text-foreground">
      <div className="mx-auto flex h-screen max-w-7xl flex-col px-4 py-4">
        {/* 导航栏 */}
        <div className="mb-4 flex items-center gap-3">
          <Link
            href={`/runs/${runId}`}
            className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors"
          >
            <ArrowLeft className="h-4 w-4" />
            返回详情
          </Link>
          <span className="text-muted-foreground">/</span>
          <span className="text-sm font-medium">沙箱浏览器</span>
        </div>

        {/* 错误提示 */}
        {error && (
          <div className="mb-4 rounded-lg bg-red-500/20 px-4 py-2 text-sm text-red-400">
            {error}
          </div>
        )}

        {/* 主内容区 */}
        <div className="min-h-0 flex-1">
          {loading ? (
            <div className="flex h-full items-center justify-center">
              <div className="text-center text-muted-foreground">
                <div className="mx-auto h-8 w-8 animate-spin rounded-full border-2 border-muted-foreground/30 border-t-muted-foreground" />
                <p className="mt-3 text-sm">加载沙箱文件...</p>
              </div>
            </div>
          ) : (
            <SandboxBrowser artifacts={artifacts} runId={runId} />
          )}
        </div>
      </div>
    </div>
  );
}
