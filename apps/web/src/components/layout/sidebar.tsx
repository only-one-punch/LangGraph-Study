"use client";

import {
  BrainCircuit,
  LayoutDashboard,
  Database,
  Wrench,
  BarChart3,
  Server,
  Sparkles,
} from "lucide-react";
import { Separator } from "@/components/ui/separator";
import { NavLink } from "./nav-link";

/**
 * 导航项配置：定义侧边栏所有导航链接
 *
 * 每一项包含：
 * - href: 导航路径
 * - icon: lucide-react 图标
 * - label: 显示名称
 */
const NAV_ITEMS = [
  { href: "/runs", icon: LayoutDashboard, label: "Runs" },
  { href: "/memory", icon: Database, label: "Memory" },
  { href: "/tools", icon: Wrench, label: "Tools" },
  { href: "/evals", icon: BarChart3, label: "Evals" },
  { href: "/mcp", icon: Server, label: "MCP" },
  { href: "/skills", icon: Sparkles, label: "Skills" },
] as const;

/**
 * 功能：
 *     侧边栏导航组件的属性定义。
 *
 * @property onClose - 可选的关闭回调，用于移动端 Sheet 抽屉关闭
 */
interface SidebarProps {
  onClose?: () => void;
}

/**
 * 功能：
 *     应用侧边栏，包含品牌标题、导航链接和版本号。
 *     在桌面端作为固定左侧栏显示，移动端作为 Sheet 抽屉内容使用。
 *
 * 参数：
 *     props (SidebarProps): 包含可选 onClose 回调。
 *
 * 返回：
 *     React.ReactNode: 渲染后的侧边栏组件。
 *
 * 示例：
 *     <Sidebar onClose={() => setOpen(false)} />
 */
export function Sidebar({ onClose }: SidebarProps) {
  return (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      {/* 品牌标题区域 */}
      <div className="flex items-center gap-2 px-4 py-5">
        <BrainCircuit className="size-6 text-primary shrink-0" />
        <span className="text-base font-semibold tracking-tight">
          Agent Team Harness
        </span>
      </div>

      <Separator className="bg-sidebar-border" />

      {/* 导航链接列表 */}
      <nav className="flex-1 space-y-1 px-3 py-4">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.href}
            href={item.href}
            icon={item.icon}
            label={item.label}
            onClick={onClose}
          />
        ))}
      </nav>

      <Separator className="bg-sidebar-border" />

      {/* 底部版本号 */}
      <div className="px-4 py-3">
        <span className="text-xs text-muted-foreground">v0.1.0</span>
      </div>
    </div>
  );
}
