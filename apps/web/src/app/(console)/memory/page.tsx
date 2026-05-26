/**
 * Memory 记忆管理页面。
 *
 * 展示待审批记忆提案列表和已激活记忆列表。
 * 支持按 scope、status 过滤记忆条目，
 * 以及对待审批提案进行批准/拒绝操作。
 */

"use client";

import { useEffect, useState, useCallback } from "react";
import { Database, CheckCircle, XCircle } from "lucide-react";
import {
  listMemoryProposals,
  listMemoryItems,
  approveMemoryItem,
  rejectMemoryItem,
  type MemoryProposal,
  type MemoryItem,
} from "@/lib/api";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

/**
 * 记忆状态对应的 Badge 配色。
 */
const STATUS_COLORS: Record<string, string> = {
  pending_approval: "bg-yellow-500/20 text-yellow-400",
  active: "bg-green-500/20 text-green-400",
  disabled: "bg-gray-500/20 text-gray-400",
  expired: "bg-red-500/20 text-red-400",
};

/**
 * 记忆重要性展示。
 */
function ImportanceBadge({ value }: { value: number }) {
  const level = value >= 8 ? "高" : value >= 5 ? "中" : "低";
  const color =
    value >= 8
      ? "text-red-400"
      : value >= 5
        ? "text-yellow-400"
        : "text-gray-400";
  return (
    <span className={color}>
      {level}({value})
    </span>
  );
}

/**
 * 可选的过滤标签值。
 */
const SCOPE_OPTIONS = ["all", "global", "user", "session"] as const;
const STATUS_OPTIONS = ["all", "active", "disabled", "pending_approval"] as const;

/**
 * 功能：
 *     Memory 记忆管理页面，展示提案审批和记忆列表。
 *
 * 参数：
 *     无（Next.js 页面组件）。
 *
 * 返回：
 *     React.ReactNode: 提案卡片列表 + 记忆条目表格。
 */
export default function MemoryPage() {
  const [proposals, setProposals] = useState<MemoryProposal[]>([]);
  const [memoryItems, setMemoryItems] = useState<MemoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // 过滤参数
  const [filterScope, setFilterScope] = useState<string>("all");
  const [filterStatus, setFilterStatus] = useState<string>("all");

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);

      const [proposalData, itemData] = await Promise.all([
        listMemoryProposals(),
        listMemoryItems({
          scope: filterScope !== "all" ? filterScope : undefined,
          status: filterStatus !== "all" ? filterStatus : undefined,
        }),
      ]);

      setProposals(proposalData.items);
      setMemoryItems(itemData.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载记忆数据失败");
    } finally {
      setLoading(false);
    }
  }, [filterScope, filterStatus]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  /**
   * 批准记忆提案并刷新列表。
   */
  async function handleApprove(itemId: string) {
    try {
      await approveMemoryItem(itemId);
      await loadData();
    } catch (e) {
      setError(e instanceof Error ? e.message : "审批失败");
    }
  }

  /**
   * 拒绝记忆提案并刷新列表。
   */
  async function handleReject(itemId: string) {
    try {
      await rejectMemoryItem(itemId);
      await loadData();
    } catch (e) {
      setError(e instanceof Error ? e.message : "拒绝失败");
    }
  }

  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <p className="text-muted-foreground">加载中...</p>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      {/* 页面标题 */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <Database className="h-6 w-6 text-primary" />
          <h1 className="text-2xl font-bold">Memory</h1>
        </div>
        <div className="flex gap-2">
          <Badge variant="secondary" className="text-sm px-3 py-1">
            {proposals.length} 个待审批
          </Badge>
          <Badge variant="secondary" className="text-sm px-3 py-1">
            {memoryItems.length} 条记忆
          </Badge>
        </div>
      </div>

      {error && (
        <div className="mb-4 px-4 py-2 rounded-lg bg-red-500/20 text-red-400 text-sm">
          {error}
        </div>
      )}

      {/* 待审批提案卡片列表 */}
      {proposals.length > 0 && (
        <div className="mb-8">
          <h2 className="text-lg font-semibold mb-3">待审批提案</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {proposals.map((proposal) => (
              <Card key={proposal.id}>
                <CardHeader>
                  <div className="flex items-center justify-between">
                    <Badge variant="outline" className="text-xs px-2 py-0">
                      {proposal.memory_type}
                    </Badge>
                    <ImportanceBadge value={proposal.importance} />
                  </div>
                  <CardDescription className="mt-2 line-clamp-3">
                    {proposal.content}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="flex gap-2 justify-end">
                    <Button
                      size="sm"
                      variant="outline"
                      className="text-green-400 hover:text-green-300"
                      onClick={() => handleApprove(proposal.id)}
                    >
                      <CheckCircle className="h-4 w-4 mr-1" />
                      批准
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      className="text-red-400 hover:text-red-300"
                      onClick={() => handleReject(proposal.id)}
                    >
                      <XCircle className="h-4 w-4 mr-1" />
                      拒绝
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* 过滤器 + 记忆列表表格 */}
      <div className="mb-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">记忆条目</h2>
          <div className="flex items-center gap-3">
            {/* 作用域过滤 */}
            <div className="flex gap-1">
              {SCOPE_OPTIONS.map((scope) => (
                <Button
                  key={scope}
                  size="sm"
                  variant={filterScope === scope ? "default" : "outline"}
                  className="h-7 text-xs px-2"
                  onClick={() => setFilterScope(scope)}
                >
                  {scope === "all" ? "全部" : scope}
                </Button>
              ))}
            </div>
            {/* 状态过滤 */}
            <div className="flex gap-1">
              {STATUS_OPTIONS.map((status) => (
                <Button
                  key={status}
                  size="sm"
                  variant={filterStatus === status ? "default" : "outline"}
                  className="h-7 text-xs px-2"
                  onClick={() => setFilterStatus(status)}
                >
                  {status === "all" ? "全部" : status}
                </Button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {memoryItems.length === 0 ? (
        <div className="flex min-h-[30vh] items-center justify-center">
          <p className="text-muted-foreground">暂无记忆条目</p>
        </div>
      ) : (
        <Card>
          <CardContent className="p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>内容</TableHead>
                  <TableHead>类型</TableHead>
                  <TableHead>作用域</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead>重要性</TableHead>
                  <TableHead>向量</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {memoryItems.map((item) => (
                  <TableRow key={item.id}>
                    <TableCell className="max-w-[300px] truncate">
                      {item.content}
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline" className="text-xs">
                        {item.memory_type}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline" className="text-xs">
                        {item.scope}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <span
                        className={`px-2 py-0.5 rounded-full text-xs font-medium ${STATUS_COLORS[item.status] || ""}`}
                      >
                        {item.status}
                      </span>
                    </TableCell>
                    <TableCell>
                      <ImportanceBadge value={item.importance} />
                    </TableCell>
                    <TableCell>
                      {item.has_embedding ? (
                        <span className="text-green-400">&#10003;</span>
                      ) : (
                        <span className="text-muted-foreground/40">&mdash;</span>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
