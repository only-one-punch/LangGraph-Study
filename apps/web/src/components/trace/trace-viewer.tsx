"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import { createEventSource, type AgentEvent, type Run, getRun } from "@/lib/api";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { Badge } from "@/components/ui/badge";
import { TraceEventCard, getEventCategory } from "./trace-event-card";

/**
 * 事件类型筛选选项。
 * All - 显示全部事件
 * Tool - 仅显示 tool.call / tool.result
 * Agent - 仅显示 agent.message
 * System - 仅显示 run.* 系列事件
 */
type FilterType = "all" | "tool" | "agent" | "system";

/**
 * 筛选选项配置：标签与对应的筛选值。
 */
const FILTER_OPTIONS: { label: string; value: FilterType }[] = [
  { label: "All", value: "all" },
  { label: "Tool Call", value: "tool" },
  { label: "Agent", value: "agent" },
  { label: "System", value: "system" },
];

/** Run 终态集合，用于判断是否应关闭 SSE 连接 */
const TERMINAL_STATES = new Set(["completed", "failed", "cancelled"]);

interface TraceViewerProps {
  /** Run ID，用于建立 SSE 连接 */
  runId: string;
  /** 初始 Run 数据（可选，避免重复请求） */
  initialRun?: Run | null;
}

/**
 * Trace Viewer 组件。
 *
 * 功能：
 *   接收 runId，建立 SSE 连接获取实时事件，展示事件时间线。
 *   支持按事件类型筛选（All / Tool Call / Agent / System），
 *   新事件到达时自动滚动到底部。
 *
 * 参数：
 *   runId - Run ID 字符串
 *   initialRun - 可选的初始 Run 数据
 *
 * 返回：
 *   JSX 元素 - 事件时间线视图
 *
 * 示例：
 *   <TraceViewer runId="abc-123" initialRun={runData} />
 */
export function TraceViewer({ runId, initialRun }: TraceViewerProps) {
  // SSE 实时事件列表
  const [events, setEvents] = useState<AgentEvent[]>([]);
  // SSE 连接状态
  const [sseStatus, setSseStatus] = useState<"connecting" | "connected" | "closed">("connecting");
  // 当前筛选类型
  const [filter, setFilter] = useState<FilterType>("all");
  // Run 状态（用于判断是否终态）
  const [run, setRun] = useState<Run | null>(initialRun ?? null);

  // 自动滚动用的底部引用
  const bottomRef = useRef<HTMLDivElement>(null);

  // SSE 连接：只保持一个连接，生命周期与组件绑定
  useEffect(() => {
    if (!runId) return;

    const es = createEventSource(runId);
    setSseStatus("connecting");

    es.onopen = () => setSseStatus("connected");

    es.onmessage = (e) => {
      try {
        const event: AgentEvent = JSON.parse(e.data);
        setEvents((prev) => {
          // 去重：相同 sequence 的事件不重复添加
          const exists = prev.some((ev) => ev.sequence === event.sequence);
          if (exists) return prev;
          // 按 sequence 升序排列，保证时间线顺序正确
          const next = [...prev, event].sort((a, b) => a.sequence - b.sequence);
          return next;
        });

        // 检测终态事件，关闭 SSE 并刷新 Run 状态
        if (
          event.event_type === "run.completed" ||
          event.event_type === "run.failed" ||
          event.event_type === "run.cancelled"
        ) {
          es.close();
          setSseStatus("closed");
          // 刷新 Run 状态以更新界面
          getRun(runId).then(setRun).catch(() => {});
        }
      } catch {
        // 忽略 JSON 解析错误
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

  // 自动滚动到底部：事件列表变化时触发
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [events]);

  /**
   * 根据筛选条件过滤事件列表。
   * 仅返回匹配当前筛选类型的事件。
   */
  const filteredEvents = events.filter((evt) => {
    if (filter === "all") return true;
    return getEventCategory(evt.event_type) === filter;
  });

  /**
   * 获取 SSE 连接状态指示灯的样式。
   */
  const getSseIndicatorStyle = useCallback(() => {
    switch (sseStatus) {
      case "connected":
        return "bg-green-400";
      case "connecting":
        return "bg-yellow-400 animate-pulse";
      case "closed":
        return run && TERMINAL_STATES.has(run.status) ? "bg-gray-500" : "bg-gray-500";
    }
  }, [sseStatus, run]);

  /**
   * 获取 SSE 连接状态文本描述。
   */
  const getSseLabel = useCallback(() => {
    switch (sseStatus) {
      case "connected":
        return "实时连接中";
      case "connecting":
        return "连接中...";
      case "closed":
        return run && TERMINAL_STATES.has(run.status)
          ? "运行已结束"
          : "连接已断开";
    }
  }, [sseStatus, run]);

  return (
    <div className="flex flex-col h-full">
      {/* 顶部工具栏：筛选按钮 + SSE 状态 */}
      <div className="flex items-center justify-between mb-3">
        {/* 事件类型筛选按钮组 */}
        <div className="flex items-center gap-1">
          {FILTER_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => setFilter(opt.value)}
              className={`
                px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer
                ${
                  filter === opt.value
                    ? "bg-primary/20 text-primary border border-primary/30"
                    : "text-gray-500 hover:text-gray-300 hover:bg-gray-800 border border-transparent"
                }
              `}
            >
              {opt.label}
            </button>
          ))}
        </div>

        {/* SSE 连接状态指示 */}
        <div className="flex items-center gap-2 text-xs text-gray-500">
          <span
            className={`w-1.5 h-1.5 rounded-full ${getSseIndicatorStyle()}`}
          />
          <span>{getSseLabel()}</span>
          <Separator orientation="vertical" className="h-3" />
          <span className="font-mono">
            {filteredEvents.length}
            {filter !== "all" ? ` / ${events.length}` : ""} 事件
          </span>
        </div>
      </div>

      {/* 事件时间线列表 */}
      <ScrollArea className="flex-1 max-h-[calc(100vh-320px)]">
        <div className="space-y-2 pr-2">
          {/* 空状态提示 */}
          {filteredEvents.length === 0 && (
            <div className="py-12 text-center text-gray-600 text-sm">
              {events.length === 0 && sseStatus === "connecting"
                ? "等待事件..."
                : "没有匹配的事件"}
            </div>
          )}

          {/* 渲染事件卡片列表 */}
          {filteredEvents.map((evt) => (
            <TraceEventCard key={evt.id} event={evt} />
          ))}

          {/* 底部锚点，用于自动滚动 */}
          <div ref={bottomRef} />
        </div>
      </ScrollArea>
    </div>
  );
}
