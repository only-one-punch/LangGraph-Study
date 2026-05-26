"use client";

import { useState, useCallback } from "react";
import type { Artifact } from "@/lib/api";
import {
  ChevronRight,
  ChevronDown,
  FileCode,
  FileText,
  FileJson,
  File,
  Folder,
  FolderOpen,
  Image,
  Database,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * 树节点数据结构，用于表示文件/文件夹层级。
 */
interface TreeNode {
  /** 节点名称（文件名或文件夹名） */
  name: string;
  /** 完整路径（仅文件节点有值） */
  fullPath?: string;
  /** 关联的 artifact（仅文件节点有值） */
  artifact?: Artifact;
  /** 子节点（文件夹节点有子节点） */
  children: Map<string, TreeNode>;
  /** 是否为文件（true）或文件夹（false） */
  isFile: boolean;
}

/**
 * 根据文件扩展名选择对应的图标组件。
 *
 * 参数：
 *   fileName - 文件名（含扩展名）。
 *
 * 返回：
 *   LucideIcon - 对应的 Lucide 图标组件。
 */
function getFileIcon(fileName: string): LucideIcon {
  const ext = fileName.split(".").pop()?.toLowerCase() ?? "";
  const iconMap: Record<string, LucideIcon> = {
    py: FileCode,
    js: FileCode,
    ts: FileCode,
    tsx: FileCode,
    jsx: FileCode,
    json: FileJson,
    csv: Database,
    sql: Database,
    md: FileText,
    txt: FileText,
    html: FileCode,
    css: FileCode,
    scss: FileCode,
    png: Image,
    jpg: Image,
    jpeg: Image,
    svg: Image,
    gif: Image,
    webp: Image,
    yaml: FileText,
    yml: FileText,
    toml: FileText,
    xml: FileText,
  };
  return iconMap[ext] ?? File;
}

/**
 * 将扁平的 artifact 列表构建为树形结构。
 *
 * 参数：
 *   artifacts - 沙箱产物列表。
 *
 * 返回：
 *   TreeNode - 根节点（虚拟根，不显示）。
 */
function buildTree(artifacts: Artifact[]): TreeNode {
  const root: TreeNode = { name: "", children: new Map(), isFile: false };

  for (const artifact of artifacts) {
    // 将文件路径按 "/" 分割为各层级
    const parts = artifact.file_path.split("/").filter(Boolean);
    let current = root;

    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      const isLast = i === parts.length - 1;

      if (!current.children.has(part)) {
        current.children.set(part, {
          name: part,
          // 最后一段是文件名，前面都是文件夹
          isFile: isLast,
          fullPath: isLast ? artifact.file_path : undefined,
          artifact: isLast ? artifact : undefined,
          children: new Map(),
        });
      }
      current = current.children.get(part)!;
    }
  }

  return root;
}

interface FileTreeProps {
  /** 沙箱产物列表 */
  artifacts: Artifact[];
  /** 当前选中的 artifact ID */
  selectedId?: string;
  /** 文件选中回调 */
  onSelect: (artifact: Artifact) => void;
}

/**
 * 文件树组件。
 *
 * 将扁平的 artifact 列表按文件路径构建为树形结构，
 * 支持展开/折叠文件夹，点击文件触发选中回调。
 *
 * 参数：
 *   artifacts - 沙箱产物列表。
 *   selectedId - 当前选中的 artifact ID。
 *   onSelect - 文件选中回调函数。
 */
export function FileTree({ artifacts, selectedId, onSelect }: FileTreeProps) {
  const tree = buildTree(artifacts);

  return (
    <div className="py-2 text-sm">
      {Array.from(tree.children.values())
        .sort((a, b) => {
          // 文件夹排在前面，文件排在后面
          if (a.isFile !== b.isFile) return a.isFile ? 1 : -1;
          return a.name.localeCompare(b.name);
        })
        .map((node) => (
          <TreeNodeItem
            key={node.name}
            node={node}
            depth={0}
            selectedId={selectedId}
            onSelect={onSelect}
          />
        ))}
    </div>
  );
}

interface TreeNodeItemProps {
  /** 当前树节点 */
  node: TreeNode;
  /** 嵌套深度（用于缩进） */
  depth: number;
  /** 当前选中的 artifact ID */
  selectedId?: string;
  /** 文件选中回调 */
  onSelect: (artifact: Artifact) => void;
}

/**
 * 树节点渲染组件。
 *
 * 递归渲染文件树节点，文件夹可展开/折叠，
 * 文件节点显示对应图标并响应点击选中。
 *
 * 参数：
 *   node - 当前节点数据。
 *   depth - 嵌套深度，控制缩进。
 *   selectedId - 当前选中的 artifact ID。
 *   onSelect - 文件选中回调。
 */
function TreeNodeItem({ node, depth, selectedId, onSelect }: TreeNodeItemProps) {
  const [expanded, setExpanded] = useState(true);

  const handleToggle = useCallback(() => {
    setExpanded((prev) => !prev);
  }, []);

  const handleSelect = useCallback(() => {
    if (node.artifact) {
      onSelect(node.artifact);
    }
  }, [node.artifact, onSelect]);

  const isSelected = node.artifact ? selectedId === node.artifact.id : false;

  if (node.isFile) {
    const Icon = getFileIcon(node.name);
    return (
      <button
        type="button"
        onClick={handleSelect}
        className={cn(
          "flex w-full items-center gap-1.5 rounded px-2 py-1 text-left hover:bg-accent/50 transition-colors",
          isSelected && "bg-accent text-accent-foreground",
        )}
        style={{ paddingLeft: `${depth * 16 + 8}px` }}
      >
        <Icon className="h-4 w-4 shrink-0 text-muted-foreground" />
        <span className="truncate">{node.name}</span>
      </button>
    );
  }

  // 文件夹节点
  const sortedChildren = Array.from(node.children.values()).sort((a, b) => {
    if (a.isFile !== b.isFile) return a.isFile ? 1 : -1;
    return a.name.localeCompare(b.name);
  });

  return (
    <div>
      <button
        type="button"
        onClick={handleToggle}
        className="flex w-full items-center gap-1.5 rounded px-2 py-1 text-left hover:bg-accent/50 transition-colors"
        style={{ paddingLeft: `${depth * 16 + 8}px` }}
      >
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
        )}
        {expanded ? (
          <FolderOpen className="h-4 w-4 shrink-0 text-blue-400" />
        ) : (
          <Folder className="h-4 w-4 shrink-0 text-blue-400" />
        )}
        <span className="truncate font-medium">{node.name}</span>
      </button>
      {expanded && (
        <div>
          {sortedChildren.map((child) => (
            <TreeNodeItem
              key={child.name}
              node={child}
              depth={depth + 1}
              selectedId={selectedId}
              onSelect={onSelect}
            />
          ))}
        </div>
      )}
    </div>
  );
}
