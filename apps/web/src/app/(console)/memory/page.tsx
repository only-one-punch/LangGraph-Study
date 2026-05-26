/**
 * Memory 记忆管理页面。
 *
 * 记忆管理功能的占位页面，提示用户该功能将在 P7/P8 中完整实现。
 */

"use client";

import { Database } from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";

/**
 * 功能：
 *     Memory 记忆管理占位页面，展示功能开发提示。
 *
 * 参数：
 *     无（Next.js 页面组件）。
 *
 * 返回：
 *     React.ReactNode: 居中的占位卡片。
 *
 * 示例：
 *     直接访问 /memory 路由即可渲染。
 */
export default function MemoryPage() {
  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      <div className="flex items-center gap-3 mb-6">
        <Database className="h-6 w-6 text-primary" />
        <h1 className="text-2xl font-bold">Memory</h1>
      </div>

      <div className="flex min-h-[50vh] items-center justify-center">
        <Card className="w-full max-w-md">
          <CardHeader className="items-center text-center">
            {/* 图标区域 */}
            <div className="mb-2 flex h-14 w-14 items-center justify-center rounded-full bg-primary/10">
              <Database className="h-7 w-7 text-primary" />
            </div>
            <CardTitle className="text-xl">记忆管理</CardTitle>
            <CardDescription className="text-center">
              记忆管理功能将在 P7/P8 中完整实现
            </CardDescription>
          </CardHeader>
          <CardContent className="text-center">
            <p className="text-sm text-muted-foreground">
              此功能将支持长期记忆的存储、检索和管理，
              为 Agent 提供跨会话的上下文保持能力
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
