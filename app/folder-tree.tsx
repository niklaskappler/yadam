"use client";

import Link from "next/link";
import { type DragEvent, type ReactNode, useEffect, useState } from "react";
import { request } from "./api";
import type { Folder, FolderEntry } from "./types";
import { useWorkspace } from "./workspace-state";

export const parentOf = (path: string) => path.slice(0, Math.max(0, path.lastIndexOf("/")));
const above = (path: string) => path.split("/").map((_, index, parts) => parts.slice(0, index).join("/"));

const loaded = new Map<string, FolderEntry[]>();

function useFolders(path: string) {
  const { revision } = useWorkspace();
  const [folders, setFolders] = useState(() => loaded.get(path) ?? null);
  useEffect(() => {
    let active = true;
    request<Folder>("files?only=folders&path=" + encodeURIComponent(path)).then((result) => {
      loaded.set(path, result.folders);
      if (active) setFolders(result.folders);
    }).catch(() => { if (active) setFolders([]); });
    return () => { active = false; };
  }, [path, revision]);
  return folders;
}

const dragType = "application/x-yadam-paths";
// While something is dragged, browsers hide what it is. It only ever comes from this page.
let dragged: string[] = [];

export function startDrag(event: DragEvent, paths: string[]) {
  dragged = paths;
  event.dataTransfer.setData(dragType, JSON.stringify(paths));
  event.dataTransfer.effectAllowed = "copyMove";
}

export type OnDrop = (paths: string[], to: string, copy: boolean) => void;

/** Lets people drop files on a folder. With the Alt key, they are copied. */
export function useDropTarget(path: string, writable: boolean, onDrop?: OnDrop) {
  const [over, setOver] = useState(false);
  if (!writable || !onDrop) return {};
  const accepts = (event: DragEvent) => event.dataTransfer.types.includes(dragType)
    && !dragged.some((entry) => entry === path || path.startsWith(entry + "/") || (parentOf(entry) === path && !event.altKey));
  return {
    "data-over": over || undefined,
    onDragOver: (event: DragEvent) => {
      if (!accepts(event)) return;
      event.preventDefault();
      event.stopPropagation();
      event.dataTransfer.dropEffect = event.altKey ? "copy" : "move";
      setOver(true);
    },
    onDragLeave: () => setOver(false),
    onDrop: (event: DragEvent) => {
      setOver(false);
      if (!accepts(event)) return;
      event.preventDefault();
      event.stopPropagation();
      onDrop(dragged, path, event.altKey);
    },
  };
}

/** Folders that hold the originals and the contents of archives. They cannot be moved, renamed or deleted. */
const isLocked = ({ path, removable }: Pick<FolderEntry, "path" | "removable">) => !removable && path.includes("/");

export function FolderName({ folder }: { folder: FolderEntry }) {
  return <>{folder.name}{isLocked(folder) && <svg className="lock" viewBox="0 0 12 14" role="img" aria-label="System folder"><title>System folder. It cannot be moved, renamed or deleted.</title>
    <path d="M3.5 6V4a2.5 2.5 0 0 1 5 0v2" fill="none" stroke="currentColor" strokeWidth="1.4" /><rect x="1.5" y="6" width="9" height="7" rx="1.5" fill="currentColor" /></svg>}</>;
}

interface TreeProps {
  current: string;
  /** Where a folder leads. Without it, folders are chosen instead of opened. */
  href?: (path: string) => string;
  onChoose?: (path: string) => void;
  onDrop?: OnDrop;
}

export function FolderTree({ current, ...props }: TreeProps) {
  // A folder is open if someone opened it, or if it leads to the current one.
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  useEffect(() => setToggled((known) => Object.fromEntries(Object.entries(known).filter(([path]) => !above(current).includes(path)))), [current]);
  const isOpen = (path: string) => toggled[path] ?? (path === current || above(current).includes(path));
  return <Branch path="" depth={0} current={current} isOpen={isOpen} toggle={(path) => setToggled((known) => ({ ...known, [path]: !isOpen(path) }))} {...props} />;
}

interface BranchProps extends TreeProps {
  path: string;
  depth: number;
  isOpen: (path: string) => boolean;
  toggle: (path: string) => void;
}

function Branch({ path, depth, ...props }: BranchProps) {
  const folders = useFolders(path);
  // Nothing can be put into the unpacked folders, so they are no choice.
  const shown = folders?.filter((folder) => props.href || folder.writable || folder.nested && !folder.path.endsWith("/unpacked"));
  return <ul className="folder-tree">{shown?.map((folder) => <Node key={folder.path} folder={folder} depth={depth} {...props} />)}</ul>;
}

function Node({ folder, depth, ...props }: { folder: FolderEntry; depth: number } & Omit<BranchProps, "path">) {
  const { current, href, onChoose, onDrop, isOpen, toggle } = props;
  const { path, name, nested, writable } = folder;
  const drop = useDropTarget(path, writable, onDrop);
  const open = nested && isOpen(path);
  const active = current === path ? "true" : undefined;
  return <li>
    <div className="tree-row" style={{ "--depth": depth }} {...drop}>
      <Disclosure open={open} shown={nested} name={name} onToggle={() => toggle(path)} />
      {href ? <Link href={href(path)} aria-current={active}><FolderName folder={folder} /></Link>
        : <button type="button" aria-pressed={current === path} onClick={() => writable ? onChoose?.(path) : toggle(path)}><FolderName folder={folder} /></button>}
    </div>
    {open && <Branch path={path} depth={depth + 1} {...props} />}
  </li>;
}

export function Disclosure({ open, shown, name, onToggle }: { open: boolean; shown: boolean; name: string; onToggle: () => void }): ReactNode {
  return shown ? <button type="button" className="disclosure" aria-expanded={open} aria-label={`Show folders in ${name}`} onClick={onToggle}>›</button> : <i className="disclosure" />;
}
