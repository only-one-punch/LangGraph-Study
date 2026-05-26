"use client";

import { useState, useMemo } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { AgentEvent } from "@/lib/api";
import { ToolCallDetail } from "./tool-call-detail";

/**
 * 事件类型配色映射。
 * 不同事件类型使用不同颜色标识，便于快速区分事件类别。
 */
const EVENT_TYPE_STYLES: Record<string, string> = {
  "tool.call": "bg-blue-500/15 text-blue-400 border-blue-500/30",
  "tool.result": "bg-green-500/15 text-green-400 border-green-500/30",
  "agent.message": "bg-purple-500/15 text-purple-400 border-purple-500/30",
};

/**
 * 事件类型分类标签。
 * 用于在筛选时将事件归类到不同类别。
 */
const EVENT_CATEGORIES: Record<string, string> = {
  "tool.call": "tool",
  "tool.result": "tool",
  "agent.message": "agent",
};

/**
 * 获取事件类型的 Badge 样式类名。
 *
 * 功能：
 *   根据事件类型返回对应的 Badge 配色。
 *   tool.call -> 蓝色, tool.result -> 绿色, agent.message -> 紫色, run.* -> 灰色。
 *
 * 参数：
 *   eventType - 事件类型字符串
 *
 * 返回：
 *   string - 对应的 CSS 类名
 */
function getEventBadgeClass(eventType: string): string {
  // 优先匹配已知事件类型
  if (EVENT_TYPE_STYLES[eventType]) {
    return EVENT_TYPE_STYLES[eventType];
  }
  // run.* 系列事件使用灰色
  if (eventType.startsWith("run.")) {
    return "bg-gray-500/15 text-gray-400 border-gray-500/30";
  }
  // 其他事件使用默认灰色
  return "bg-gray-500/15 text-gray-400 border-gray-500/30";
}

interface TraceEventCardProps {
  /** 单条 Agent 事件数据 */
  event: AgentEvent;
}

/**
 * 事件卡片组件。
 *
 * 功能：
 *   在 Trace 时间线中渲染单个事件卡片，展示时间戳（相对时间）、
 *   事件类型 Badge、Agent 名称，以及可折叠的 payload 详情区域。
 *   对于 tool.call / tool.result 事件，使用专用的 ToolCallDetail 组件展示。
 *
 * 参数：
 *   event - AgentEvent 类型的单条事件数据
 *
 * 示例：
 *   <TraceEventCard event={agentEvent} />
 */
export function TraceEventCard({ event }: TraceEventCardProps) {
  // 控制非工具类事件 payload 的展开/折叠状态，默认折叠
  const [expanded, setExpanded] = useState(false);

  const isToolCall = event.event_type === "tool.call";
  const isToolResult = event.event_type === "tool.result";
  const isToolEvent = isToolCall || isToolResult;
  const data = event.data || {};

  // 计算相对时间描述（如 "2s ago"）
  const relativeTime = useMemo(() => {
    if (!event.created_at) return "";
    const now = Date.now();
    const created = new Date(event.created_at).getTime();
    const diffMs = now - created;
    if (diffMs < 0) return "just now";
    const diffSec = Math.floor(diffMs / 1000);
    if (diffSec < 60) return `${diffSec}s ago`;
    const diffMin = Math.floor(diffSec / 60);
    if (diffMin < 60) return `${diffMin}m ago`;
    const diffHour = Math.floor(diffMin / 60);
    return `${diffHour}h ago`;
  }, [event.created_at]);

  return (
    <Card
      size="sm"
      className="border-gray-800 bg-gray-950/80 hover:bg-gray-900/60 transition-colors"
    >
      <CardContent className="space-y-1">
        {/* 卡片头部：时间戳 + 事件类型 Badge + Agent 名称 */}
        <div className="flex items-center gap-2 flex-wrap">
          {/* 相对时间 */}
          {relativeTime && (
            <span className="text-gray-600 text-[10px] font-mono tabular-nums">
              {relativeTime}
            </span>
          )}

          {/* 事件类型 Badge */}
          <Badge
            className={`text-[10px] font-mono px-1.5 py-0 h-4 rounded border ${getEventBadgeClass(event.event_type)}`}
          >
            {event.event_type}
          </Badge>

          {/* Agent 名称 */}
          {event.agent_name && (
            <span className="text-purple-400/80 text-[10px] font-mono">
              [{event.agent_name}]
            </span>
          )}

          {/* 序列号（调试用，显示在右侧） */}
          <span className="text-gray-700 text-[10px] font-mono ml-auto">
            #{event.sequence}
          </span>
        </div>

        {/* 工具类事件：使用专用的 ToolCallDetail 组件 */}
        {isToolEvent && (
          <ToolCallDetail
            toolName={isToolCall ? String(data.tool_name || "") : String(data.tool_name || "")}
            input={isToolCall && data.input ? (data.input as Record<string, unknown>) : null}
            output={isToolResult ? data.output : null}
            status={isToolResult ? String(data.status || "pending") : undefined}
            durationMs={isToolResult ? (data.duration_ms as number | null) : null}
            errorCode={isToolResult ? (data.error_code as string | null) : null}
          />
        )}

        {/* 非工具类事件：可折叠的 payload 区域 */}
        {!isToolEvent && event.data && (
          <div className="mt-1">
            <button
              type="button"
              onClick={() => setExpanded(!expanded)}
              className="flex items-center gap-1.5 text-gray-600 text-[10px] hover:text-gray-400 transition-colors cursor-pointer"
            >
              <span
                className={`inline-block transition-transform text-[8px] ${expanded ? "rotate-90" : ""}`}
              >
                &#9654;
              </span>
              <span className="font-mono">data</span>
            </button>
            {expanded && (
              <pre className="mt-1 text-[11px] text-gray-500 font-mono whitespace-pre-wrap bg-gray-950/50 rounded-md p-2 border border-gray-800">
                {JSON.stringify(event.data, null, 2)}
              </pre>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/**
 * 获取事件所属的筛选分类。
 *
 * 功能：
 *   用于事件类型筛选，将事件归类到 tool / agent / system 类别。
 *
 * 参数：
 *   eventType - 事件类型字符串
 *
 * 返回：
 *   string - 事件分类标识（"tool" / "agent" / "system"）
 */
export function getEventCategory(eventType: string): string {
  if (EVENT_CATEGORIES[eventType]) {
    return EVENT_CATEGORIES[eventType];
  }
  if (eventType.startsWith("run.")) {
    return "system";
  }
  return "system";
}
