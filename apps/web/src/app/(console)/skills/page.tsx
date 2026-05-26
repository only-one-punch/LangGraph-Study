/**
 * Skills 管理页面。
 *
 * Skills 管理功能的占位页面，使用 ComingSoonCard 组件。
 */

"use client";

import { Sparkles } from "lucide-react";
import { ComingSoonCard } from "@/components/shared/coming-soon-card";

/**
 * 功能：
 *     Skills 管理占位页面。
 *
 * 参数：
 *     无（Next.js 页面组件）。
 *
 * 返回：
 *     React.ReactNode: 使用 ComingSoonCard 的占位展示。
 *
 * 示例：
 *     直接访问 /skills 路由即可渲染。
 */
export default function SkillsPage() {
  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      <ComingSoonCard
        title="Skills"
        description="Skills 管理功能即将上线"
        icon={Sparkles}
      />
    </div>
  );
}
