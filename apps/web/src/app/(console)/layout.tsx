"use client";

import { useState } from "react";
import { Menu } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetTitle,
} from "@/components/ui/sheet";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";

/**
 * 功能：
 *     控制台统一布局，包含固定侧边栏、顶部标题栏和主内容区域。
 *     在 md 以上屏幕显示固定侧边栏，以下使用 Sheet 抽屉导航。
 *
 * 参数：
 *     children (React.ReactNode): 子页面内容。
 *
 * 返回：
 *     React.ReactNode: 布局外壳，包裹所有控制台页面。
 *
 * 示例：
 *     此布局自动应用于 (console) 路由组下的所有页面。
 */
export default function ConsoleLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // 控制移动端 Sheet 抽屉的开关状态
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex h-full">
      {/* 桌面端：固定侧边栏，md 以上显示 */}
      <aside className="hidden md:flex md:w-64 md:shrink-0 md:flex-col md:border-r md:border-border">
        <Sidebar />
      </aside>

      {/* 移动端：Sheet 抽屉导航，md 以下使用 */}
      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent side="left" className="w-64 p-0">
          {/* 无障碍标题，视觉隐藏 */}
          <SheetTitle className="sr-only">导航菜单</SheetTitle>
          <Sidebar onClose={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>

      {/* 主内容区域：自适应宽度，带滚动 */}
      <div className="flex flex-1 flex-col overflow-hidden">
        {/* 顶部标题栏，移动端菜单按钮通过 props 注入 */}
        <Header
          mobileMenuButton={
            <Button
              variant="ghost"
              size="icon-sm"
              className="md:hidden -ml-2"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="size-5" />
              <span className="sr-only">打开导航菜单</span>
            </Button>
          }
        />

        {/* 页面内容区域 */}
        <main className="flex-1 overflow-auto">{children}</main>
      </div>
    </div>
  );
}
