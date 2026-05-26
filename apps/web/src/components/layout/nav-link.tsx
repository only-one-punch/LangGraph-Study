"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * NavLink 属性定义
 *
 * @property href - 导航目标路径
 * @property icon - lucide-react 图标组件
 * @property label - 导航项显示文字
 * @property onClick - 可选的点击回调（用于移动端关闭抽屉）
 */
interface NavLinkProps {
  href: string;
  icon: LucideIcon;
  label: string;
  onClick?: () => void;
}

/**
 * 功能：
 *     侧边栏导航链接组件，根据当前路由自动高亮活跃项。
 *
 * 参数：
 *     props (NavLinkProps): 包含 href、icon、label 和可选 onClick 的属性对象。
 *
 * 返回：
 *     React.ReactNode: 渲染后的导航链接元素。
 *
 * 示例：
 *     <NavLink href="/runs" icon={LayoutDashboard} label="Runs" />
 */
export function NavLink({ href, icon: Icon, label, onClick }: NavLinkProps) {
  const pathname = usePathname();

  // 判断是否为当前活跃路由：精确匹配或前缀匹配（排除根路径）
  const isActive =
    pathname === href ||
    (href !== "/" && pathname.startsWith(href));

  return (
    <Link
      href={href}
      onClick={onClick}
      className={cn(
        // 基础样式：flex 布局、圆角、过渡动画
        "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
        // 活跃状态：左侧蓝色竖条 + 高亮文字 + 强调色背景
        isActive
          ? "bg-primary/10 text-primary border-l-2 border-primary"
          : // 非活跃状态：灰色文字，hover 时变亮
            "text-muted-foreground hover:bg-muted hover:text-foreground border-l-2 border-transparent"
      )}
    >
      <Icon className="size-4 shrink-0" />
      <span>{label}</span>
    </Link>
  );
}
