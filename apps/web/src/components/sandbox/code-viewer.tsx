"use client";

import dynamic from "next/dynamic";
import type { ArtifactContentResponse } from "@/lib/api";

/**
 * 动态导入 Monaco Editor，禁用 SSR。
 *
 * Monaco Editor 依赖浏览器 API（如 document、window），
 * 必须使用 next/dynamic + ssr: false 避免服务端渲染报错。
 */
const MonacoEditor = dynamic(
  () => import("@monaco-editor/react").then((mod) => mod.default),
  { ssr: false, loading: () => <CodeViewerSkeleton /> },
);

/**
 * 不支持预览的二进制文件扩展名集合。
 *
 * 图片、压缩包、编译产物等二进制文件无法在文本编辑器中展示，
 * 需要显示友好的提示信息。
 */
const BINARY_EXTENSIONS = new Set([
  "png",
  "jpg",
  "jpeg",
  "gif",
  "webp",
  "svg",
  "ico",
  "zip",
  "tar",
  "gz",
  "bz2",
  "xz",
  "7z",
  "rar",
  "pdf",
  "doc",
  "docx",
  "xls",
  "xlsx",
  "ppt",
  "pptx",
  "exe",
  "dll",
  "so",
  "dylib",
  "bin",
  "dat",
  "pyc",
  "pyd",
  "o",
  "a",
  "woff",
  "woff2",
  "ttf",
  "eot",
]);

/**
 * 判断文件是否为不支持预览的二进制文件。
 *
 * 参数：
 *   fileName - 文件名（含扩展名）。
 *
 * 返回：
 *   boolean - true 表示该文件不支持文本预览。
 */
function isBinaryFile(fileName: string): boolean {
  const ext = fileName.split(".").pop()?.toLowerCase() ?? "";
  return BINARY_EXTENSIONS.has(ext);
}

/**
 * 将后端返回的 language 字段映射为 Monaco Editor 支持的语言标识。
 *
 * 参数：
 *   language - 后端返回的原始语言标识。
 *
 * 返回：
 *   string - Monaco Editor 识别的语言标识符。
 */
function mapLanguage(language: string | null): string {
  if (!language) return "plaintext";
  const langMap: Record<string, string> = {
    python: "python",
    javascript: "javascript",
    typescript: "typescript",
    tsx: "typescript",
    jsx: "javascript",
    json: "json",
    html: "html",
    css: "css",
    markdown: "markdown",
    yaml: "yaml",
    sql: "sql",
    shell: "shell",
    bash: "shell",
    xml: "xml",
    dockerfile: "dockerfile",
    toml: "ini",
  };
  return langMap[language.toLowerCase()] ?? language.toLowerCase();
}

interface CodeViewerProps {
  /** 当前选中的产物内容 */
  content: ArtifactContentResponse | null;
}

/**
 * 代码查看器骨架屏。
 *
 * 在 Monaco Editor 加载过程中展示占位动画。
 */
function CodeViewerSkeleton() {
  return (
    <div className="flex h-full flex-col gap-3 p-6">
      <div className="h-4 w-48 animate-pulse rounded bg-muted" />
      <div className="h-4 w-64 animate-pulse rounded bg-muted" />
      <div className="h-4 w-40 animate-pulse rounded bg-muted" />
      <div className="h-4 w-56 animate-pulse rounded bg-muted" />
      <div className="h-4 w-32 animate-pulse rounded bg-muted" />
      <div className="h-4 w-72 animate-pulse rounded bg-muted" />
    </div>
  );
}

/**
 * 代码查看器组件。
 *
 * 使用 Monaco Editor 以只读模式展示沙箱文件内容，
 * 根据文件语言自动切换语法高亮模式。
 * 对二进制文件显示"不支持预览"提示。
 *
 * 参数：
 *   content - 当前选中文件的元信息和内容。
 */
export function CodeViewer({ content }: CodeViewerProps) {
  // 未选择文件时显示欢迎提示
  if (!content) {
    return (
      <div className="flex h-full items-center justify-center text-muted-foreground">
        <div className="text-center">
          <p className="text-lg font-medium">选择文件查看内容</p>
          <p className="mt-1 text-sm">从左侧文件树中选择一个文件</p>
        </div>
      </div>
    );
  }

  // 二进制文件不支持文本预览
  if (isBinaryFile(content.file_name)) {
    return (
      <div className="flex h-full items-center justify-center text-muted-foreground">
        <div className="text-center">
          <p className="text-lg font-medium">{content.file_name}</p>
          <p className="mt-2 text-sm">不支持预览此文件类型</p>
        </div>
      </div>
    );
  }

  // 内容为空时显示空文件提示
  if (content.content === null || content.content === undefined) {
    return (
      <div className="flex h-full items-center justify-center text-muted-foreground">
        <div className="text-center">
          <p className="text-lg font-medium">{content.file_name}</p>
          <p className="mt-2 text-sm">文件内容为空</p>
        </div>
      </div>
    );
  }

  const language = mapLanguage(content.language);

  return (
    <div className="h-full">
      {/* 文件信息栏 */}
      <div className="flex items-center gap-2 border-b border-border px-4 py-2 text-xs text-muted-foreground">
        <span className="font-medium">{content.file_name}</span>
        {content.language && (
          <span className="rounded bg-muted px-1.5 py-0.5 text-[10px]">
            {content.language}
          </span>
        )}
      </div>
      {/* Monaco Editor 只读代码查看器 */}
      <MonacoEditor
        height="calc(100% - 36px)"
        language={language}
        value={content.content}
        theme="vs-dark"
        options={{
          readOnly: true,
          minimap: { enabled: false },
          scrollBeyondLastLine: false,
          fontSize: 13,
          lineNumbers: "on",
          renderLineHighlight: "none",
          folding: true,
          wordWrap: "on",
          automaticLayout: true,
          domReadOnly: true,
          contextmenu: false,
        }}
      />
    </div>
  );
}
