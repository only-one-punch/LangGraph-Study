/**
 * MCP Approvals 审批管理页面。
 *
 * 展示待审批的 MCP 写操作列表，支持批准和拒绝操作。
 * 已处理（approved/rejected）的记录不会出现在列表中。
 */

"use client";

import { useEffect, useState, useCallback } from "react";
import { Server, CheckCircle, XCircle, RefreshCw } from "lucide-react";
import {
  listPendingApprovals,
  approveApproval,
  rejectApproval,
  type McpApproval,
} from "@/lib/api";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

/**
 * 工具名对应的描述映射。
 */
const TOOL_DESCRIPTIONS: Record<string, string> = {
  sandbox_write_file: "写入文件到沙箱环境",
  sandbox_execute_command: "在沙箱中执行命令",
};

/**
 * 格式化 ISO 时间为简短本地时间。
 */
function formatTime(iso: string) {
  return new Date(iso).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

/**
 * 功能：
 *     MCP Approvals 审批管理页面，展示待审批写操作并提供批准/拒绝操作。
 *
 * 参数：
 *     无（Next.js 页面组件）。
 *
 * 返回：
 *     React.ReactNode: 待审批操作列表。
 */
export default function McpPage() {
  const [approvals, setApprovals] = useState<McpApproval[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await listPendingApprovals();
      setApprovals(data.approvals);
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载审批列表失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  /**
   * 批准审批请求。
   */
  async function handleApprove(approvalId: string) {
    try {
      setActionLoading(approvalId);
      await approveApproval(approvalId);
      setApprovals((prev) => prev.filter((a) => a.approval_id !== approvalId));
    } catch (e) {
      setError(e instanceof Error ? e.message : "批准操作失败");
    } finally {
      setActionLoading(null);
    }
  }

  /**
   * 拒绝审批请求。
   */
  async function handleReject(approvalId: string) {
    try {
      setActionLoading(approvalId);
      await rejectApproval(approvalId);
      setApprovals((prev) => prev.filter((a) => a.approval_id !== approvalId));
    } catch (e) {
      setError(e instanceof Error ? e.message : "拒绝操作失败");
    } finally {
      setActionLoading(null);
    }
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      {/* 页面标题 */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <Server className="h-6 w-6 text-primary" />
          <h1 className="text-2xl font-bold">MCP Approvals</h1>
        </div>
        <div className="flex items-center gap-3">
          <Badge variant="secondary" className="text-sm px-3 py-1">
            {approvals.length} 个待审批
          </Badge>
          <Button
            size="sm"
            variant="outline"
            onClick={loadData}
            disabled={loading}
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          </Button>
        </div>
      </div>

      {error && (
        <div className="mb-4 px-4 py-2 rounded-lg bg-red-500/20 text-red-400 text-sm">
          {error}
        </div>
      )}

      {/* 加载中 */}
      {loading && (
        <div className="flex min-h-[30vh] items-center justify-center">
          <p className="text-muted-foreground">加载中...</p>
        </div>
      )}

      {/* 空状态 */}
      {!loading && approvals.length === 0 && (
        <div className="flex min-h-[50vh] items-center justify-center">
          <Card className="w-full max-w-md">
            <CardHeader className="items-center text-center">
              <div className="mb-2 flex h-14 w-14 items-center justify-center rounded-full bg-green-500/10">
                <CheckCircle className="h-7 w-7 text-green-400" />
              </div>
              <CardTitle className="text-xl">全部已处理</CardTitle>
              <CardDescription className="text-center">
                当前没有待审批的 MCP 写操作
              </CardDescription>
            </CardHeader>
            <CardContent className="text-center">
              <p className="text-sm text-muted-foreground">
                当 MCP 客户端请求执行写操作时，审批请求会出现在这里
              </p>
            </CardContent>
          </Card>
        </div>
      )}

      {/* 审批卡片列表 */}
      {!loading && approvals.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {approvals.map((approval) => (
            <Card key={approval.approval_id}>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle className="font-mono text-base">
                    {approval.tool_name}
                  </CardTitle>
                  <Badge
                    variant="outline"
                    className="text-xs px-2 py-0 bg-yellow-500/10 text-yellow-400 border-yellow-500/20"
                  >
                    pending
                  </Badge>
                </div>
                <CardDescription>
                  {TOOL_DESCRIPTIONS[approval.tool_name] || "MCP 写操作"}
                </CardDescription>
              </CardHeader>
              <CardContent>
                {/* 请求参数 */}
                <div className="mb-3">
                  <p className="text-xs text-muted-foreground mb-1">请求参数</p>
                  <pre className="text-xs font-mono text-gray-400 bg-gray-900/50 rounded p-2 overflow-x-auto max-h-[120px]">
                    {JSON.stringify(approval.input_data, null, 2)}
                  </pre>
                </div>

                {/* 时间 */}
                <p className="text-xs text-muted-foreground mb-3">
                  {formatTime(approval.created_at)}
                </p>

                {/* 操作按钮 */}
                <div className="flex gap-2 justify-end">
                  <Button
                    size="sm"
                    className="bg-green-600/20 text-green-400 hover:bg-green-600/30"
                    onClick={() => handleApprove(approval.approval_id)}
                    disabled={actionLoading === approval.approval_id}
                  >
                    <CheckCircle className="h-4 w-4 mr-1" />
                    批准
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    className="text-red-400 hover:text-red-300"
                    onClick={() => handleReject(approval.approval_id)}
                    disabled={actionLoading === approval.approval_id}
                  >
                    <XCircle className="h-4 w-4 mr-1" />
                    拒绝
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
