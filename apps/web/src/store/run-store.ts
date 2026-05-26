/**
 * 运行状态管理 Store。
 *
 * 集中管理 Agent Run 的 SSE 事件流状态和图编辑器的活跃节点信息，
 * 基于 Zustand 实现轻量级状态管理，支持跨组件共享。
 */

import { create } from "zustand";

import type { AgentEvent, Run, ToolCall } from "@/lib/api";

// ---------------------------------------------------------------------------
// SSE 事件流状态接口
// ---------------------------------------------------------------------------

/**
 * SSE 事件流状态。
 *
 * 管理单个 Run 的实时事件流数据，
 * 包括 Run 元数据、事件列表、工具调用记录和连接状态。
 */
export interface SseEventState {
  /** 当前活跃的 Run 元数据，无活跃 Run 时为 null */
  active_run: Run | null;

  /** SSE 事件流按序缓存，按 sequence 升序排列 */
  events: AgentEvent[];

  /** 工具调用记录缓存 */
  tool_calls: ToolCall[];

  /** SSE 连接是否正在重连 */
  is_reconnecting: boolean;

  /** 最新的 SSE 错误信息，无错误时为 null */
  error: string | null;
}

// ---------------------------------------------------------------------------
// 活跃节点管理接口
// ---------------------------------------------------------------------------

/**
 * 图编辑器中的节点选中状态。
 *
 * 追踪当前选中的节点 ID 及其类型信息，
 * 用于图编辑器与详情面板之间的联动。
 */
export interface ActiveNodeState {
  /** 当前选中节点的唯一标识符 */
  selected_node_id: string | null;

  /** 选中节点的业务类型（如 agent、tool、condition 等） */
  selected_node_type: string | null;

  /** 是否正在查看某节点的详情面板 */
  is_detail_open: boolean;
}

// ---------------------------------------------------------------------------
// Store Action 接口
// ---------------------------------------------------------------------------

/**
 * Store 操作方法。
 *
 * 定义所有修改状态的方法，包括 SSE 事件追加、
 * 节点选中管理和状态重置等操作。
 */
export interface RunStoreActions {
  // SSE 事件操作 --------------------------------------------------------

  /**
   * 设置当前活跃的 Run。
   *
   * 参数：
   *     run (Run | null): Run 元数据对象，传入 null 清除活跃状态。
   *
   * 示例：
   *     >>> useRunStore.getState().set_active_run(run_data)
   */
  set_active_run: (run: Run | null) => void;

  /**
   * 追加一条 SSE 事件到缓存列表。
   *
   * 事件按 sequence 字段自动排序插入，保证列表有序。
   *
   * 参数：
   *     event (AgentEvent): 新到达的 SSE 事件对象。
   */
  append_event: (event: AgentEvent) => void;

  /**
   * 批量设置事件列表（用于初始化或全量刷新）。
   *
   * 参数：
   *     events (AgentEvent[]): 完整的事件列表。
   */
  set_events: (events: AgentEvent[]) => void;

  /**
   * 追加一条工具调用记录。
   *
   * 参数：
   *     tool_call (ToolCall): 工具调用记录对象。
   */
  append_tool_call: (tool_call: ToolCall) => void;

  /**
   * 批量设置工具调用记录列表。
   *
   * 参数：
   *     tool_calls (ToolCall[]): 完整的工具调用记录列表。
   */
  set_tool_calls: (tool_calls: ToolCall[]) => void;

  /**
   * 更新 SSE 连接状态。
   *
   * 参数：
   *     is_reconnecting (boolean): 是否正在重连。
   */
  set_reconnecting: (is_reconnecting: boolean) => void;

  /**
   * 设置错误信息。
   *
   * 参数：
   *     error (string | null): 错误信息字符串，传入 null 清除错误。
   */
  set_error: (error: string | null) => void;

  // 活跃节点操作 --------------------------------------------------------

  /**
   * 选中一个图节点并打开详情面板。
   *
   * 参数：
   *     node_id (string): 节点唯一标识符。
   *     node_type (string): 节点业务类型。
   *
   * 示例：
   *     >>> useRunStore.getState().select_node("node-1", "agent")
   */
  select_node: (node_id: string, node_type: string) => void;

  /**
   * 取消选中节点并关闭详情面板。
   */
  deselect_node: () => void;

  /**
   * 设置详情面板的展开状态。
   *
   * 参数：
   *     is_open (boolean): 是否展开详情面板。
   */
  set_detail_open: (is_open: boolean) => void;

  // 全局操作 ------------------------------------------------------------

  /**
   * 重置整个 Store 到初始状态。
   *
   * 用于切换 Run 或用户主动离开时清理所有状态。
   */
  reset: () => void;
}

// ---------------------------------------------------------------------------
// 聚合 Store 类型
// ---------------------------------------------------------------------------

/**
 * 运行状态管理 Store 完整类型。
 *
 * 组合了 SSE 事件流状态、活跃节点状态和所有操作方法。
 */
export type RunStore = SseEventState & ActiveNodeState & RunStoreActions;

// ---------------------------------------------------------------------------
// 初始状态常量
// ---------------------------------------------------------------------------

/** SSE 事件流的初始默认值 */
const INITIAL_SSE_STATE: SseEventState = {
  active_run: null,
  events: [],
  tool_calls: [],
  is_reconnecting: false,
  error: null,
};

/** 活跃节点的初始默认值 */
const INITIAL_NODE_STATE: ActiveNodeState = {
  selected_node_id: null,
  selected_node_type: null,
  is_detail_open: false,
};

// ---------------------------------------------------------------------------
// Store 创建
// ---------------------------------------------------------------------------

/**
 * 运行状态管理 Store 的 Hook。
 *
 * 基于 Zustand 创建，提供 SSE 事件流管理和图节点选中管理。
 *
 * 用法：
 *     // 在组件中获取状态和方法
 *     const events = useRunStore((s) => s.events);
 *     const appendEvent = useRunStore((s) => s.append_event);
 *
 *     // 在非组件代码中直接访问
 *     useRunStore.getState().set_active_run(run_data);
 */
export const useRunStore = create<RunStore>()((set) => ({
  // 初始状态 -------------------------------------------------------------
  ...INITIAL_SSE_STATE,
  ...INITIAL_NODE_STATE,

  // SSE 事件操作 ---------------------------------------------------------

  set_active_run: (run) =>
    set(() => ({
      active_run: run,
    })),

  append_event: (event) =>
    set((state) => {
      // 防止重复事件（SSE 重连时可能收到重复数据）
      if (state.events.some((e) => e.id === event.id)) {
        return state;
      }
      // 按 sequence 升序插入，保持有序
      const merged = [...state.events, event].sort(
        (a, b) => a.sequence - b.sequence,
      );
      return { events: merged };
    }),

  set_events: (events) =>
    set(() => ({
      events: events.sort((a, b) => a.sequence - b.sequence),
    })),

  append_tool_call: (tool_call) =>
    set((state) => {
      // 防止重复记录
      if (state.tool_calls.some((tc) => tc.id === tool_call.id)) {
        return state;
      }
      return { tool_calls: [...state.tool_calls, tool_call] };
    }),

  set_tool_calls: (tool_calls) =>
    set(() => ({
      tool_calls,
    })),

  set_reconnecting: (is_reconnecting) =>
    set(() => ({
      is_reconnecting,
    })),

  set_error: (error) =>
    set(() => ({
      error,
    })),

  // 活跃节点操作 ---------------------------------------------------------

  select_node: (node_id, node_type) =>
    set(() => ({
      selected_node_id: node_id,
      selected_node_type: node_type,
      is_detail_open: true,
    })),

  deselect_node: () =>
    set(() => ({
      selected_node_id: null,
      selected_node_type: null,
      is_detail_open: false,
    })),

  set_detail_open: (is_open) =>
    set(() => ({
      is_detail_open: is_open,
    })),

  // 全局操作 -------------------------------------------------------------

  reset: () =>
    set(() => ({
      ...INITIAL_SSE_STATE,
      ...INITIAL_NODE_STATE,
    })),
}));
