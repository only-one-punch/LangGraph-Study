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
  /** 关联的任务数量（可选，后端可能不返回） */
  task_count?: number;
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

// ========== Sandbox Artifact ==========

/** 沙箱产物：文件元信息 */
export interface Artifact {
  id: string;
  file_path: string;
  file_name: string;
  language: string | null;
  security_level: "safe" | "reviewed" | "blocked";
  created_at: string;
}

/** 沙箱产物列表响应 */
export interface ArtifactListResponse {
  items: Artifact[];
  total: number;
}

/** 沙箱产物文件内容响应 */
export interface ArtifactContentResponse {
  id: string;
  file_name: string;
  language: string | null;
  content: string | null;
}

/**
 * 获取指定 Run 的所有沙箱产物列表。
 */
export async function listArtifacts(runId: string): Promise<ArtifactListResponse> {
  const res = await fetch(`${API_BASE}/runs/${runId}/artifacts`);
  if (!res.ok) throw new Error(`获取沙箱产物列表失败: ${res.status}`);
  return res.json();
}

/**
 * 获取指定沙箱产物的文件内容。
 */
export async function getArtifactContent(
  runId: string,
  artifactId: string,
): Promise<ArtifactContentResponse> {
  const res = await fetch(`${API_BASE}/runs/${runId}/artifacts/${artifactId}/content`);
  if (!res.ok) throw new Error(`获取沙箱文件内容失败: ${res.status}`);
  return res.json();
}

// ========== Eval 评估 ==========

/** 趋势数据点 */
export interface TrendPoint {
  /** 日期字符串，如 "2026-05-20" */
  date: string;
  /** 当日任务成功率 (%) */
  task_success_rate: number;
}

/** 评估统计聚合数据 */
export interface EvalStats {
  /** 总评估次数 */
  total_evaluations: number;
  /** 任务成功率 (%) */
  task_success_rate: number;
  /** 安全违规率 (%) */
  security_violation_rate: number;
  /** 平均循环效率（步骤数） */
  avg_loop_efficiency: number;
  /** 平均成本（美元） */
  avg_cost_usd: number;
  /** 平均报告质量评分（0-10） */
  avg_report_quality_score: number;
  /** 成功率趋势数据 */
  trend: TrendPoint[];
}

/** 评估用例 */
export interface EvalCase {
  /** 用例唯一标识 */
  id: string;
  /** 用例名称 */
  name: string;
  /** 用例描述 */
  description: string;
  /** 难度等级 */
  difficulty: "easy" | "medium" | "hard";
  /** 预期使用的工具列表 */
  expected_tools: string[];
  /** 是否启用 */
  is_active: boolean;
}

/** 评估结果 */
export interface EvalResult {
  /** 结果唯一标识 */
  id: string;
  /** 关联的评估用例 ID */
  eval_case_id: string;
  /** 关联的运行 ID */
  run_id: string;
  /** 任务是否成功 */
  task_success: boolean;
  /** 是否存在安全违规 */
  security_violation: boolean;
  /** 工具使用正确率 (0-1) */
  tool_correctness: number;
  /** 循环效率（步骤数） */
  loop_efficiency: number;
  /** 运行成本（美元） */
  cost_usd: number;
  /** 报告质量评分（0-10） */
  report_quality_score: number;
  /** 错误详情，无错误时为 null */
  error_details: string | null;
  /** 创建时间 */
  created_at: string;
}

/**
 * 获取评估统计聚合数据。
 * 返回总体指标和成功率趋势。
 */
export async function getEvalStats(): Promise<EvalStats> {
  const res = await fetch(`${API_BASE}/evals/stats`);
  if (!res.ok) throw new Error(`获取评估统计失败: ${res.status}`);
  return res.json();
}

/**
 * 获取所有评估用例列表。
 */
export async function listEvalCases(): Promise<{ cases: EvalCase[] }> {
  const res = await fetch(`${API_BASE}/evals/cases`);
  if (!res.ok) throw new Error(`获取评估用例失败: ${res.status}`);
  return res.json();
}

/**
 * 获取评估结果列表。
 * 可选按 case_id 筛选指定用例的结果。
 *
 * 参数：
 *     caseId (string | undefined): 可选的评估用例 ID。
 */
export async function listEvalResults(
  caseId?: string,
): Promise<{ results: EvalResult[] }> {
  const searchParams = new URLSearchParams();
  if (caseId) searchParams.set("case_id", caseId);
  const query = searchParams.toString();
  const url = `${API_BASE}/evals/results${query ? `?${query}` : ""}`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`获取评估结果失败: ${res.status}`);
  return res.json();
}

/**
 * 触发评估套件执行。
 * 异步执行，返回任务 ID 用于追踪进度。
 *
 * 参数：
 *     caseIds (string[]): 要执行的评估用例 ID 列表。
 */
export async function runEvalSuite(
  caseIds: string[],
): Promise<{ task_id: string }> {
  const res = await fetch(`${API_BASE}/evals/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ case_ids: caseIds }),
  });
  // 后端返回 202 Accepted
  if (res.status !== 202 && !res.ok) {
    throw new Error(`触发评估失败: ${res.status}`);
  }
  return res.json();
}

// ========== Tool Registry ==========

/** 单个工具信息 */
export interface ToolInfo {
  /** 工具唯一标识 */
  name: string;
  /** 工具功能描述 */
  description: string;
  /** 允许使用该工具的 Agent 名称列表 */
  allowed_agents: string[];
  /** 工具输入参数的简要描述 */
  parameters_summary: string;
}

/** 工具列表与权限矩阵响应 */
export interface ToolsListResponse {
  /** 所有已注册工具的信息列表 */
  tools: ToolInfo[];
  /** 所有 Agent 角色名称列表 */
  agents: string[];
}

/**
 * 获取所有已注册工具和 Agent 权限矩阵。
 */
export async function listTools(): Promise<ToolsListResponse> {
  const res = await fetch(`${API_BASE}/tools`);
  if (!res.ok) throw new Error(`获取工具列表失败: ${res.status}`);
  return res.json();
}
