"use client";

import { useState, useCallback } from "react";
import type { Artifact, ArtifactContentResponse } from "@/lib/api";
import { getArtifactContent } from "@/lib/api";
import { FileTree } from "@/components/sandbox/file-tree";
import { CodeViewer } from "@/components/sandbox/code-viewer";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Box, FolderOpen } from "lucide-react";

interface SandboxBrowserProps {
  /** 沙箱产物列表 */
  artifacts: Artifact[];
  /** 当前 Run ID，用于请求文件内容 */
  runId: string;
}

/**
 * 沙箱浏览器组件。
 *
 * 左右分栏布局：左侧展示文件树（25% 宽度），
 * 右侧展示 Monaco Editor 只读代码查看器（75% 宽度）。
 * 点击文件树中的文件时，自动加载并展示文件内容。
 * 无文件时显示友好的空状态提示。
 *
 * 参数：
 *   artifacts - 沙箱产物列表。
 *   runId - 当前 Run 的 ID，用于请求文件内容 API。
 */
export function SandboxBrowser({ artifacts, runId }: SandboxBrowserProps) {
  const [selectedId, setSelectedId] = useState<string | undefined>(undefined);
  const [content, setContent] = useState<ArtifactContentResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSelect = useCallback(
    async (artifact: Artifact) => {
      setSelectedId(artifact.id);
      setLoading(true);
      try {
        const data = await getArtifactContent(runId, artifact.id);
        setContent(data);
      } catch {
        // 加载失败时显示错误状态
        setContent({
          id: artifact.id,
          file_name: artifact.file_name,
          language: artifact.language,
          content: null,
        });
      } finally {
        setLoading(false);
      }
    },
    [runId],
  );

  // 空状态：无沙箱文件时展示友好提示
  if (artifacts.length === 0) {
    return (
      <div className="flex h-full items-center justify-center text-muted-foreground">
        <div className="text-center">
          <Box className="mx-auto h-12 w-12 text-muted-foreground/50" />
          <p className="mt-4 text-lg font-medium">暂无沙箱文件</p>
          <p className="mt-1 text-sm">
            Builder Agent 尚未在此 Run 中生成文件
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full overflow-hidden rounded-lg border border-border bg-card">
      {/* 左侧文件树 */}
      <div className="w-1/4 min-w-[200px] max-w-[300px] border-r border-border">
        <div className="flex items-center gap-2 border-b border-border px-3 py-2">
          <FolderOpen className="h-4 w-4 text-blue-400" />
          <span className="text-sm font-medium">沙箱文件</span>
          <span className="ml-auto rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
            {artifacts.length}
          </span>
        </div>
        <ScrollArea className="h-[calc(100%-40px)]">
          <FileTree
            artifacts={artifacts}
            selectedId={selectedId}
            onSelect={handleSelect}
          />
        </ScrollArea>
      </div>

      {/* 右侧代码查看器 */}
      <div className="flex-1">
        {loading ? (
          <div className="flex h-full flex-col gap-3 p-6">
            <div className="h-4 w-48 animate-pulse rounded bg-muted" />
            <div className="h-4 w-64 animate-pulse rounded bg-muted" />
            <div className="h-4 w-40 animate-pulse rounded bg-muted" />
            <div className="h-4 w-56 animate-pulse rounded bg-muted" />
            <div className="h-4 w-32 animate-pulse rounded bg-muted" />
          </div>
        ) : (
          <CodeViewer content={content} />
        )}
      </div>
    </div>
  );
}
