/**
 * FastAPI 后端 API 客户端封装。
 *
 * 非 SSE 请求通过 Next.js rewrites 代理到 localhost:8000，
 * SSE 连接直接请求 localhost:8000（绕过 Next.js 中间件缓冲）。
 */

const API_BASE = "/api";
const SSE_BASE = "http://localhost:8000/api";

export interface Run {
  id: string;
  goal: string;
  status: "created" | "planning" | "running" | "completed" | "failed" | "cancelled";
  state_summary: Record<string, unknown> | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RunListResponse {
  items: Run[];
  total: number;
}

export interface AgentEvent {
  id: string;
  run_id: string;
  event_type: string;
  agent_name: string | null;
  data: Record<string, unknown> | null;
  sequence: number;
  created_at: string | null;
}

/**
 * 创建新的 Agent Run。
 */
export async function createRun(goal: string): Promise<Run> {
  const res = await fetch(`${API_BASE}/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ goal }),
  });
  if (!res.ok) throw new Error(`创建 Run 失败: ${res.status}`);
  return res.json();
}

/**
 * 获取 Run 列表。
 */
export async function listRuns(params?: {
  status?: string;
  limit?: number;
  offset?: number;
}): Promise<RunListResponse> {
  const searchParams = new URLSearchParams();
  if (params?.status) searchParams.set("status", params.status);
  if (params?.limit) searchParams.set("limit", String(params.limit));
  if (params?.offset) searchParams.set("offset", String(params.offset));

  const query = searchParams.toString();
  const url = `${API_BASE}/runs${query ? `?${query}` : ""}`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`获取 Run 列表失败: ${res.status}`);
  return res.json();
}

/**
 * 获取单个 Run 详情。
 */
export async function getRun(runId: string): Promise<Run> {
  const res = await fetch(`${API_BASE}/runs/${runId}`);
  if (!res.ok) throw new Error(`获取 Run 详情失败: ${res.status}`);
  return res.json();
}

/**
 * 取消 Run。
 */
export async function cancelRun(runId: string): Promise<Run> {
  const res = await fetch(`${API_BASE}/runs/${runId}/cancel`, {
    method: "POST",
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || `取消 Run 失败: ${res.status}`);
  }
  return res.json();
}

export interface ToolCall {
  id: string;
  run_id: string;
  task_id: string | null;
  caller: string;
  tool_name: string;
  input_json: Record<string, unknown> | null;
  output_json: Record<string, unknown> | null;
  status: "pending" | "success" | "error" | "timeout" | "permission_denied";
  duration_ms: number | null;
  error_code: string | null;
  created_at: string;
}

export interface ToolCallListResponse {
  items: ToolCall[];
  total: number;
}

/**
 * 获取 Run 的工具调用记录列表。
 */
export async function getToolCalls(
  runId: string,
  params?: { limit?: number; offset?: number },
): Promise<ToolCallListResponse> {
  const searchParams = new URLSearchParams();
  if (params?.limit) searchParams.set("limit", String(params.limit));
  if (params?.offset) searchParams.set("offset", String(params.offset));

  const query = searchParams.toString();
  const url = `${API_BASE}/runs/${runId}/tool-calls${query ? `?${query}` : ""}`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`获取 Tool Calls 失败: ${res.status}`);
  return res.json();
}

/**
 * 创建 SSE 连接，直接连接到 FastAPI。
 *
 * SSE 请求不经过 Next.js rewrites，直接请求 localhost:8000，
 * 避免 Next.js 中间件缓冲流式响应。
 */
export function createEventSource(runId: string): EventSource {
  return new EventSource(`${SSE_BASE}/runs/${runId}/events`);
}
