/**
 * Tools 工具管理页面。
 *
 * 展示所有已注册工具的卡片列表和 Agent x Tool 权限矩阵表格。
 * 通过 GET /api/tools 获取工具列表和权限数据。
 */

"use client";

import { useEffect, useState } from "react";
import { Wrench } from "lucide-react";
import { listTools, type ToolsListResponse, type ToolInfo } from "@/lib/api";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

/**
 * 功能：
 *     Tools 工具管理页面，展示已注册工具和权限矩阵。
 *
 * 参数：
 *     无（Next.js 页面组件）。
 *
 * 返回：
 *     React.ReactNode: 工具列表卡片 + 权限矩阵表格。
 *
 * 示例：
 *     直接访问 /tools 路由即可渲染。
 */
export default function ToolsPage() {
  const [data, setData] = useState<ToolsListResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadTools();
  }, []);

  /**
   * 加载工具列表和权限矩阵数据。
   */
  async function loadTools() {
    try {
      const result = await listTools();
      setData(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载工具列表失败");
    } finally {
      setLoading(false);
    }
  }

  // 加载中状态
  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <p className="text-muted-foreground">加载中...</p>
      </div>
    );
  }

  // 错误状态
  if (error) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <p className="text-destructive">{error}</p>
      </div>
    );
  }

  // 无数据状态
  if (!data || data.tools.length === 0) {
    return (
      <div className="max-w-6xl mx-auto px-4 py-8">
        <h1 className="text-2xl font-bold mb-6">Tools</h1>
        <div className="flex min-h-[40vh] items-center justify-center">
          <p className="text-muted-foreground">
            暂无已注册工具，请先注册工具到 Registry
          </p>
        </div>
      </div>
    );
  }

  const { tools, agents } = data;

  /**
   * 检查指定 Agent 是否有权使用指定工具。
   * 用于构建权限矩阵表格的单元格内容。
   */
  function hasPermission(tool: ToolInfo, agentName: string): boolean {
    return tool.allowed_agents.includes(agentName);
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      {/* 页面标题和统计 */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <Wrench className="h-6 w-6 text-primary" />
          <h1 className="text-2xl font-bold">Tools</h1>
        </div>
        <Badge variant="secondary" className="text-sm px-3 py-1">
          {tools.length} 个工具已注册
        </Badge>
      </div>

      {/* 工具卡片列表 */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 mb-10">
        {tools.map((tool) => (
          <Card key={tool.name}>
            <CardHeader>
              <CardTitle className="font-mono text-base">{tool.name}</CardTitle>
              <CardDescription>{tool.description}</CardDescription>
            </CardHeader>
            <CardContent>
              {/* 参数摘要 */}
              {tool.parameters_summary && (
                <p className="text-xs text-muted-foreground mb-3 font-mono">
                  {tool.parameters_summary}
                </p>
              )}
              {/* 允许使用的 Agent 徽章列表 */}
              <div className="flex flex-wrap gap-1.5">
                {tool.allowed_agents.map((agent) => (
                  <Badge
                    key={agent}
                    variant="outline"
                    className="text-xs px-2 py-0"
                  >
                    {agent}
                  </Badge>
                ))}
                {tool.allowed_agents.length === 0 && (
                  <span className="text-xs text-muted-foreground">
                    无 Agent 有权限
                  </span>
                )}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* 权限矩阵表格 */}
      <div className="mb-4">
        <h2 className="text-lg font-semibold mb-3">权限矩阵</h2>
      </div>
      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                {/* 表头：Agent 列固定在最左侧 */}
                <TableHead className="sticky left-0 bg-card z-10 min-w-[100px]">
                  Agent
                </TableHead>
                {tools.map((tool) => (
                  <TableHead key={tool.name} className="font-mono text-xs">
                    {tool.name}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {agents.map((agent) => (
                <TableRow key={agent}>
                  {/* Agent 名称列 */}
                  <TableCell className="sticky left-0 bg-card z-10 font-medium">
                    {agent}
                  </TableCell>
                  {tools.map((tool) => {
                    const permitted = hasPermission(tool, agent);
                    return (
                      <TableCell
                        key={`${agent}-${tool.name}`}
                        className="text-center"
                      >
                        {permitted ? (
                          <span className="text-emerald-400 font-bold">&#10003;</span>
                        ) : (
                          <span className="text-muted-foreground/40">&mdash;</span>
                        )}
                      </TableCell>
                    );
                  })}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
