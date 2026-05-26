/**
 * MCP Servers 管理页面。
 *
 * MCP Server 管理功能的占位页面，使用 ComingSoonCard 组件。
 */

"use client";

import { Server } from "lucide-react";
import { ComingSoonCard } from "@/components/shared/coming-soon-card";

/**
 * 功能：
 *     MCP Servers 管理占位页面。
 *
 * 参数：
 *     无（Next.js 页面组件）。
 *
 * 返回：
 *     React.ReactNode: 使用 ComingSoonCard 的占位展示。
 *
 * 示例：
 *     直接访问 /mcp 路由即可渲染。
 */
export default function McpPage() {
  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      <ComingSoonCard
        title="MCP Servers"
        description="MCP Server 管理功能即将上线"
        icon={Server}
      />
    </div>
  );
}
