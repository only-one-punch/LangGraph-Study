"use client";

import { useState } from "react";

/**
 * 工具调用状态对应的配色方案。
 * 不同状态使用不同颜色，便于快速识别调用结果。
 */
const TOOL_STATUS_STYLES: Record<string, string> = {
  pending: "text-gray-400 border-gray-700",
  success: "text-green-400 border-green-700",
  error: "text-red-400 border-red-700",
  timeout: "text-yellow-400 border-yellow-700",
  permission_denied: "text-orange-400 border-orange-700",
};

/**
 * 工具调用状态对应的背景色。
 */
const TOOL_STATUS_BG: Record<string, string> = {
  pending: "bg-gray-500/10",
  success: "bg-green-500/10",
  error: "bg-red-500/10",
  timeout: "bg-yellow-500/10",
  permission_denied: "bg-orange-500/10",
};

interface ToolCallDetailProps {
  /** 工具名称 */
  toolName: string;
  /** 工具调用输入参数 */
  input: Record<string, unknown> | null;
  /** 工具调用输出结果 */
  output: Record<string, unknown> | unknown | null;
  /** 工具调用状态 */
  status?: string;
  /** 工具调用耗时（毫秒） */
  durationMs?: number | null;
  /** 错误码（仅 tool.result 事件） */
  errorCode?: string | null;
}

/**
 * 工具调用详情组件。
 *
 * 功能：
 *   专门展示 tool.call 和 tool.result 事件中的工具调用信息，
 *   包括输入参数、输出结果、调用状态和耗时。
 *
 * 参数：
 *   toolName - 工具名称
 *   input - 工具调用输入参数
 *   output - 工具调用输出结果
 *   status - 工具调用状态（pending/success/error/timeout/permission_denied）
 *   durationMs - 工具调用耗时（毫秒）
 *   errorCode - 错误码（仅 tool.result 事件携带）
 *
 * 示例：
 *   <ToolCallDetail
 *     toolName="shell_exec"
 *     input={{ command: "ls -la" }}
 *     output={{ stdout: "file1.txt\nfile2.txt" }}
 *     status="success"
 *     durationMs={120}
 *   />
 */
export function ToolCallDetail({
  toolName,
  input,
  output,
  status,
  durationMs,
  errorCode,
}: ToolCallDetailProps) {
  // 控制输入/输出区域的展开状态，默认展开
  const [inputExpanded, setInputExpanded] = useState(true);
  const [outputExpanded, setOutputExpanded] = useState(true);

  const statusStyle = TOOL_STATUS_STYLES[status || "pending"] || TOOL_STATUS_STYLES.pending;
  const statusBg = TOOL_STATUS_BG[status || "pending"] || TOOL_STATUS_BG.pending;

  return (
    <div className="mt-2 space-y-2">
      {/* 工具名称和状态标识 */}
      <div className="flex items-center gap-2">
        <span className="text-cyan-400 text-xs font-semibold font-mono">
          {toolName}
        </span>
        {status && (
          <span
            className={`px-1.5 py-0.5 rounded text-[10px] font-mono border ${statusStyle} ${statusBg}`}
          >
            {status}
          </span>
        )}
        {durationMs != null && (
          <span className="text-gray-600 text-[10px] font-mono">
            {durationMs}ms
          </span>
        )}
      </div>

      {/* 输入参数展示 */}
      {input && (
        <div className="rounded-md border border-gray-800 overflow-hidden">
          <button
            type="button"
            onClick={() => setInputExpanded(!inputExpanded)}
            className="w-full px-2.5 py-1.5 flex items-center gap-1.5 text-xs text-amber-500/70 hover:text-amber-400 hover:bg-gray-900/50 transition-colors cursor-pointer"
          >
            {/* 展开/折叠指示箭头 */}
            <span
              className={`inline-block transition-transform text-[10px] ${inputExpanded ? "rotate-90" : ""}`}
            >
              &#9654;
            </span>
            <span className="font-mono">input</span>
          </button>
          {inputExpanded && (
            <pre className="px-2.5 py-2 text-xs text-gray-400 font-mono whitespace-pre-wrap border-t border-gray-800 bg-gray-950/50">
              {formatJson(input)}
            </pre>
          )}
        </div>
      )}

      {/* 输出结果展示 */}
      {(output || errorCode) && (
        <div className="rounded-md border border-gray-800 overflow-hidden">
          <button
            type="button"
            onClick={() => setOutputExpanded(!outputExpanded)}
            className="w-full px-2.5 py-1.5 flex items-center gap-1.5 text-xs text-emerald-500/70 hover:text-emerald-400 hover:bg-gray-900/50 transition-colors cursor-pointer"
          >
            <span
              className={`inline-block transition-transform text-[10px] ${outputExpanded ? "rotate-90" : ""}`}
            >
              &#9654;
            </span>
            <span className="font-mono">
              {errorCode ? "error" : "output"}
            </span>
          </button>
          {outputExpanded && (
            <pre className="px-2.5 py-2 text-xs text-gray-400 font-mono whitespace-pre-wrap border-t border-gray-800 bg-gray-950/50">
              {errorCode
                ? formatJson({ error_code: errorCode, message: output })
                : formatJson(output)}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}

/**
 * 格式化 JSON 对象为带缩进的字符串。
 *
 * 功能：
 *   安全地将任意值格式化为 JSON 字符串，处理循环引用等异常情况。
 *
 * 参数：
 *   data - 需要格式化的数据
 *
 * 返回：
 *   string - 格式化后的 JSON 字符串
 */
function formatJson(data: unknown): string {
  try {
    return JSON.stringify(data, null, 2);
  } catch {
    return String(data);
  }
}
