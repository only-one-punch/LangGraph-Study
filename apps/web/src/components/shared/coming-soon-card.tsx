/**
 * "即将上线"占位卡片组件。
 *
 * 用于尚未实现的功能页面，提供统一的占位展示样式。
 * 居中显示图标、标题和描述，告知用户该功能即将上线。
 */

"use client";

import type { LucideIcon } from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";

/**
 * ComingSoonCard 组件的 Props 类型。
 *
 * 参数：
 *     title (string): 功能标题。
 *     description (string): 功能描述文案。
 *     icon (LucideIcon): lucide-react 图标组件。
 */
interface ComingSoonCardProps {
  title: string;
  description: string;
  icon: LucideIcon;
}

/**
 * 功能：
 *     渲染"即将上线"占位卡片，居中展示图标、标题和描述。
 *
 * 参数：
 *     props (ComingSoonCardProps): 包含 title、description 和 icon。
 *
 * 返回：
 *     React.ReactNode: 居中的占位卡片组件。
 *
 * 示例：
 *     <ComingSoonCard title="Skills" description="即将上线" icon={Sparkles} />
 */
export function ComingSoonCard({ title, description, icon: Icon }: ComingSoonCardProps) {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <Card className="w-full max-w-md">
        <CardHeader className="items-center text-center">
          {/* 图标区域，使用 primary 色调突出 */}
          <div className="mb-2 flex h-14 w-14 items-center justify-center rounded-full bg-primary/10">
            <Icon className="h-7 w-7 text-primary" />
          </div>
          <CardTitle className="text-xl">{title}</CardTitle>
          <CardDescription className="text-center">{description}</CardDescription>
        </CardHeader>
        <CardContent className="text-center">
          {/* 占位提示文字 */}
          <p className="text-sm text-muted-foreground">
            此功能正在开发中，敬请期待
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
