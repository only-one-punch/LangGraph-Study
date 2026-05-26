/**
 * SSE 事件流连接 Hook。
 *
 * 封装 EventSource 连接生命周期，自动管理连接创建、事件去重和断开清理。
 * 用于 Run Detail 页面实时接收 Agent 执行事件。
 */

import { useEffect, useRef, useState, useCallback } from "react";

import { createEventSource, type AgentEvent } from "@/lib/api";

// ---------------------------------------------------------------------------
// 类型定义
// ---------------------------------------------------------------------------

/**
 * SSE 连接状态。
 *
 * - connecting: 正在建立连接
 * - connected: 连接已建立，正在接收事件
 * - closed: 连接已关闭（正常结束或出错）
 */
export type SseConnectionStatus = "connecting" | "connected" | "closed";

/**
 * useSseEvents Hook 返回值。
 */
export interface UseSseEventsResult {
  /** 按序缓存的所有 SSE 事件 */
  events: AgentEvent[];
  /** SSE 连接状态 */
  status: SseConnectionStatus;
  /** 最新收到的一条事件，无事件时为 null */
  latestEvent: AgentEvent | null;
  /** 手动重连函数 */
  reconnect: () => void;
}

// ---------------------------------------------------------------------------
// 终态事件集合
// ---------------------------------------------------------------------------

/** 标识运行结束的事件类型，收到后自动关闭 SSE */
const TERMINAL_EVENT_TYPES = new Set([
  "run.completed",
  "run.failed",
  "run.cancelled",
]);

// ---------------------------------------------------------------------------
// Hook 实现
// ---------------------------------------------------------------------------

/**
 * 管理 SSE 事件流连接。
 *
 * 接收 runId 后自动创建 EventSource，持续接收并去重事件，
 * 组件卸载时自动关闭连接。
 *
 * 参数：
 *     runId (string | null): Run 唯一标识，传入 null 不建立连接。
 *
 * 返回：
 *     UseSseEventsResult: 包含事件列表、连接状态、最新事件和重连方法。
 *
 * 示例：
 *     const { events, status, latestEvent } = useSseEvents(runId);
 */
export function useSseEvents(runId: string | null): UseSseEventsResult {
  /** 按序缓存的事件列表 */
  const [events, setEvents] = useState<AgentEvent[]>([]);

  /** 连接状态 */
  const [status, setStatus] = useState<SseConnectionStatus>("closed");

  /** 最新事件，单独维护以便快速访问 */
  const [latestEvent, setLatestEvent] = useState<AgentEvent | null>(null);

  /** 已处理的 sequence 集合，用于 O(1) 去重判断 */
  const seenSequences = useRef<Set<number>>(new Set());

  /** EventSource 实例引用，用于手动关闭 */
  const esRef = useRef<EventSource | null>(null);

  /**
   * 建立或重建 SSE 连接。
   *
   * 关闭旧连接后创建新的 EventSource，
   * 注册 onopen / onmessage / onerror 回调。
   */
  const connect = useCallback(() => {
    if (!runId) return;

    // 关闭旧连接，防止重复
    if (esRef.current) {
      esRef.current.close();
      esRef.current = null;
    }

    // 重置去重记录和状态
    seenSequences.current.clear();
    setEvents([]);
    setLatestEvent(null);
    setStatus("connecting");

    const es = createEventSource(runId);
    esRef.current = es;

    es.onopen = () => {
      setStatus("connected");
    };

    es.onmessage = (e: MessageEvent) => {
      try {
        const event: AgentEvent = JSON.parse(e.data);

        // 基于 sequence 去重，SSE 重连时可能收到重复事件
        if (seenSequences.current.has(event.sequence)) {
          return;
        }
        seenSequences.current.add(event.sequence);

        setLatestEvent(event);
        setEvents((prev) =>
          [...prev, event].sort((a, b) => a.sequence - b.sequence),
        );

        // 收到终态事件后关闭连接
        if (TERMINAL_EVENT_TYPES.has(event.event_type)) {
          es.close();
          esRef.current = null;
          setStatus("closed");
        }
      } catch {
        // 解析失败时静默忽略，保持连接
      }
    };

    es.onerror = () => {
      setStatus("closed");
      es.close();
      esRef.current = null;
    };
  }, [runId]);

  // runId 变化时自动建立连接，卸载时自动清理
  useEffect(() => {
    connect();

    return () => {
      if (esRef.current) {
        esRef.current.close();
        esRef.current = null;
      }
    };
  }, [connect]);

  return {
    events,
    status,
    latestEvent,
    reconnect: connect,
  };
}
