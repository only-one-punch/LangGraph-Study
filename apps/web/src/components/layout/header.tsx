"use client";

import { usePathname } from "next/navigation";
import { ChevronRight, Bell } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";

/**
 * 路由段到中文名称的映射，用于面包屑显示
 */
const ROUTE_LABELS: Record<string, string> = {
  runs: "Runs",
  memory: "Memory",
  tools: "Tools",
  evals: "Evals",
  mcp: "MCP",
  skills: "Skills",
};

/**
 * 功能：
 *     根据当前路径生成面包屑导航项。
 *     忽略动态路由段（如 [id]）中的 UUID 部分。
 *
 * 参数：
 *     pathname (string): 当前完整路径。
 *
 * 返回：
 *     Array<{ label: string; href: string }>: 面包屑导航项数组。
 */
function buildBreadcrumbs(pathname: string): { label: string; href: string }[] {
  const segments = pathname.split("/").filter(Boolean);
  const crumbs: { label: string; href: string }[] = [];
  let currentPath = "";

  for (const segment of segments) {
    currentPath += `/${segment}`;
    // UUID 或长 ID 不作为面包屑项展示，但保留上级路径
    if (segment.length > 16 && segment.includes("-")) {
      continue;
    }
    crumbs.push({
      label: ROUTE_LABELS[segment] || segment,
      href: currentPath,
    });
  }

  return crumbs;
}

/**
 * Header 组件属性定义
 *
 * @property mobileMenuButton - 可选的移动端菜单按钮 React 节点
 */
interface HeaderProps {
  mobileMenuButton?: React.ReactNode;
}

/**
 * 功能：
 *     顶部标题栏组件，显示面包屑导航和右侧操作区占位。
 *     支持在左侧插入移动端菜单按钮。
 *
 * 参数：
 *     props (HeaderProps): 包含可选 mobileMenuButton。
 *
 * 返回：
 *     React.ReactNode: 渲染后的标题栏组件。
 *
 * 示例：
 *     <Header mobileMenuButton={<Button>...</Button>} />
 */
export function Header({ mobileMenuButton }: HeaderProps) {
  const pathname = usePathname();
  const breadcrumbs = buildBreadcrumbs(pathname);

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-background/80 px-6 backdrop-blur-sm">
      {/* 左侧：移动端菜单按钮 + 面包屑导航 */}
      <div className="flex items-center gap-2 min-w-0">
        {mobileMenuButton}
        <nav className="flex items-center gap-1 text-sm text-muted-foreground">
          {breadcrumbs.map((crumb, index) => (
            <span key={crumb.href} className="flex items-center gap-1">
              {index > 0 && <ChevronRight className="size-3.5" />}
              {index < breadcrumbs.length - 1 ? (
                <Link
                  href={crumb.href}
                  className="hover:text-foreground transition-colors"
                >
                  {crumb.label}
                </Link>
              ) : (
                <span className="text-foreground font-medium">
                  {crumb.label}
                </span>
              )}
            </span>
          ))}
        </nav>
      </div>

      {/* 右侧操作区占位：通知图标 */}
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="icon-sm" className="text-muted-foreground">
          <Bell className="size-4" />
          <span className="sr-only">通知</span>
        </Button>
      </div>
    </header>
  );
}
