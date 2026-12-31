"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type MouseEvent, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { browseUrl, countLabel, dateLabel, displayName, filesUrl, isPreset, mainGroups, messageOf, post, request, sizeLabel } from "./api";
import { AssetDialog } from "./asset-dialog";
import { Facet } from "./browser";
import { RightsDialog, TagsDialog } from "./bulk-edit";
import { CollectionDialog } from "./collections";
import { NameDialog, TargetDialog } from "./file-dialogs";
import { FilePicture, FolderPicture } from "./file-picture";
import { Disclosure, FolderName, FolderTree, parentOf, startDrag, useDropTarget } from "./folder-tree";
import { OldFolders } from "./old-folders";
import { usePlayer } from "./player";
import { usePaged } from "./paged";
import { type Reference, usePresetReference } from "./preset-preview";
import { PresetBar } from "./preset-tile";
import { SoundDialog } from "./sound-dialog";
import { soundUrl } from "./sound-labels";
import type { Folder, FolderEntry, Group, Kept, ListedFile, PathAnswer, Removed, Transferred } from "./types";
import { useWorkspace } from "./workspace-state";

type Entry = FolderEntry | ListedFile;
const isFolder = (entry: Entry): entry is FolderEntry => "samples" in entry;
const isFile = (entry: Entry): entry is ListedFile => !isFolder(entry);
const nameOf = (path: string) => path.slice(path.lastIndexOf("/") + 1);
const refOf = (file: ListedFile) => file.archive ? "source:" + file.id : file.id;
const itemsLabel = (count: number) => `${count.toLocaleString("en")} ${count === 1 ? "item" : "items"}`;

const columns = { name: "Name", type: "Type", size: "Size", added: "Added" };
const views = { "": "List", tree: "Tree", preview: "Preview" };
const pageOf = (item: ListedFile) => item.archive ? browseUrl({ source: item.id })
  : item.fontKey ? "/fonts/" + encodeURIComponent(item.fontKey) + "?style=" + encodeURIComponent(item.id)
    : item.group === "Audio" ? soundUrl(item.id) : isPreset(item) ? "/presets/" + encodeURIComponent(item.id) : "";

const areas = {
  raw: "Originals. Sort them into folders as you like. They stay with their type, and their content never changes.",
  unpacked: "The contents of your archives, sorted by Yadam. You can move files to the trash, but not rename or rearrange them.",
  "": "",
};

/** What the entries of every view share. */
interface Desk {
  selected: Set<string>;
  cut: Set<string>;
  /** Folders that are open in the tree. */
  unfolded: Set<string>;
  sort: string;
  reference: Reference | null;
  know: (entries: Entry[]) => void;
  toggle: (path: string) => void;
  pick: (event: MouseEvent, entry: Entry) => void;
  open: (entry: Entry) => void;
  drag: (event: React.DragEvent, entry: Entry) => void;
  drop: (paths: string[], to: string, copy: boolean) => void;
}

export function FileBrowser() {
  const query = useSearchParams().toString();
  const params: Partial<Record<string, string>> = Object.fromEntries(new URLSearchParams(query));
  const link = (changes: Partial<Record<string, string>>) => filesUrl({ ...params, ...changes });
  // What was copied stays while someone walks to another folder.
  const [clipboard, setClipboard] = useState<{ paths: string[]; copy: boolean } | null>(null);
  const { refresh } = useWorkspace();
  const [notice, setNotice] = useState("");
  const transfer = async (paths: string[], to: string, copy: boolean): Promise<Transferred | string> => {
    try {
      const result = await request<Transferred>("files/" + (copy ? "copy" : "move"), post({ paths, to }));
      const label = result.paths.length ? `${itemsLabel(result.paths.length)} ${copy ? "copied" : "moved"} to ${nameOf(to)}.` : "";
      setNotice([label, keptLabel(result.kept)].filter(Boolean).join(" "));
      refresh();
      return result;
    } catch (error) { return messageOf(error); }
  };
  const drop = async (paths: string[], to: string, copy: boolean) => {
    const result = await transfer(paths, to, copy);
    if (typeof result === "string") setNotice(result);
  };
  return <main className="page browse files">
    <Files key={[params.path, params.q, params.deep, params.group].join("\n")} params={params} link={link} clipboard={clipboard} setClipboard={setClipboard}
      notice={notice} setNotice={setNotice} transfer={transfer} drop={drop}>
      <section><h2>Folders</h2><FolderTree current={params.path ?? ""} href={(path) => link({ path, q: "", deep: "", group: "" })} onDrop={drop} /></section>
    </Files>
  </main>;
}

const keptLabel = (kept: Kept[]) => kept.length ? `${nameOf(kept[0].path)} was kept. ${kept[0].reason}${kept.length > 1 ? ` ${kept.length - 1} more were kept.` : ""}` : "";

interface FilesProps {
  params: Partial<Record<string, string>>;
  link: (changes: Partial<Record<string, string>>) => string;
  clipboard: { paths: string[]; copy: boolean } | null;
  setClipboard: (clipboard: FilesProps["clipboard"]) => void;
  notice: string;
  setNotice: (notice: string) => void;
  transfer: (paths: string[], to: string, copy: boolean) => Promise<Transferred | string>;
  drop: Desk["drop"];
  children: ReactNode;
}

type Asking = "" | "folder" | "rename" | "move" | "copy" | "collection" | "tags" | "rights" | "sounds";

function Files({ params, link, clipboard, setClipboard, notice, setNotice, transfer, drop, children }: FilesProps) {
  const router = useRouter();
  const { refresh, showTrashed } = useWorkspace();
  const player = usePlayer();
  const { path = "", view = "", sort = "" } = params;
  const deep = Boolean(params.deep || params.q);
  const query = new URLSearchParams(Object.entries(params).filter((entry): entry is [string, string] => entry[0] !== "view" && Boolean(entry[1])));
  const { data, error, sentinel } = usePaged<Folder>("files?" + query);
  const [selected, setSelected] = useState(() => new Set<string>());
  const [unfolded, setUnfolded] = useState(() => new Set<string>());
  const [selecting, setSelecting] = useState(false);
  const [asking, setAsking] = useState<Asking>("");
  const [opened, setOpened] = useState<ListedFile | null>(null);
  const anchor = useRef("");
  const list = useRef<HTMLDivElement>(null);
  const known = useRef(new Map<string, Entry>());
  const know = useCallback((entries: Entry[]) => { for (const entry of entries) known.current.set(entry.path, entry); }, []);

  // The selection only holds paths. This is where it finds what they are.
  if (data) know([...data.folders, ...data.items]);
  const chosen = [...selected].map((entry) => known.current.get(entry)).filter((entry) => entry !== undefined);
  const files = chosen.filter(isFile);
  const movable = chosen.length > 0 && chosen.every((entry) => entry.movable);
  const removable = chosen.length > 0 && chosen.every((entry) => entry.removable);
  const sound = files.length === 1 && chosen.length === 1 && files[0].preview === "audio" ? files[0] : null;
  const listen = () => {
    if (sound) player.track?.id === sound.id ? player.toggle() : player.play(sound, data?.items.filter((item) => item.preview === "audio"));
  };
  const paths = chosen.map((entry) => entry.path);
  // Reading the order from the page covers every view, and folders that are open in the tree.
  const rows = () => [...list.current?.querySelectorAll<HTMLElement>("[data-path]") ?? []];
  const shown = () => rows().map((row) => row.dataset.path!);
  const clear = () => { setSelected(new Set()); setSelecting(false); };

  function range(to: string) {
    const order = shown();
    const [from, until] = [order.indexOf(anchor.current), order.indexOf(to)].sort((left, right) => left - right);
    setSelected(new Set(order.slice(Math.max(0, from), until + 1)));
  }
  function pickOnly(entry: string) {
    anchor.current = entry;
    setSelected(new Set([entry]));
  }
  function open(entry: Entry) {
    setNotice("");
    if (isFolder(entry)) router.push(link({ path: entry.path, q: "", deep: "", group: "" }));
    else if (pageOf(entry)) router.push(pageOf(entry));
    else setOpened(entry);
  }
  function pick(event: MouseEvent, entry: Entry) {
    setNotice("");
    if (event.shiftKey && anchor.current) range(entry.path);
    else if (event.metaKey || event.ctrlKey || selecting) {
      anchor.current = entry.path;
      setSelected((current) => {
        const next = new Set(current);
        if (!next.delete(entry.path)) next.add(entry.path);
        return next;
      });
    // Fingers have no double click, so one tap opens. Screen readers and keyboards click without a pointer.
    } else if (matchMedia("(hover: none)").matches) open(entry);
    else pickOnly(entry.path);
  }

  async function trash() {
    try {
      const result = await request<Removed>("files/trash", post({ paths }));
      clear();
      if (result.items.length) showTrashed(result);
      else refresh();
      const copies = result.copies ? `${itemsLabel(result.copies)} deleted. The same ${result.copies === 1 ? "file is" : "files are"} still in another folder.` : "";
      setNotice([copies, result.items.length ? "" : keptLabel(result.kept)].filter(Boolean).join(" "));
    } catch (failure) { setNotice(messageOf(failure)); }
  }
  async function put(target: string, sources: string[], copy: boolean) {
    const result = await transfer(sources, target, copy);
    if (typeof result === "string") return result;
    setSelected(new Set(target === path ? result.paths : []));
    setAsking("");
    return "";
  }
  async function paste() {
    if (!clipboard || !data?.writable) return;
    const failure = await put(path, clipboard.paths, clipboard.copy);
    if (failure) setNotice(failure);
    // Something can be copied many times, but only be moved once.
    else if (!clipboard.copy) setClipboard(null);
  }
  function remember(copy: boolean) {
    if (!movable) { setNotice("Only originals in raw can be copied or moved."); return; }
    setClipboard({ paths, copy });
    setNotice(`${itemsLabel(paths.length)} ready. Open a folder and paste.`);
  }
  async function named(action: "folder" | "rename", name: string) {
    try {
      const target = action === "folder" ? path : paths[0];
      const result = await request<PathAnswer>("files/" + action, post({ path: target, name }));
      refresh();
      setNotice("");
      setAsking("");
      pickOnly(result.path);
      return "";
    } catch (failure) { return messageOf(failure); }
  }

  function step(event: KeyboardEvent) {
    const entries = rows();
    const active = entries.findIndex((row) => row.contains(document.activeElement));
    const from = active >= 0 ? active : entries.findIndex((row) => row.dataset.path === anchor.current);
    if (from < 0 && !selected.size && active < 0) return false;
    const entry = known.current.get(entries[from]?.dataset.path ?? "");
    const forward = event.key === "ArrowDown" || event.key === "ArrowRight";
    let next = from + (forward ? 1 : -1);
    if (view !== "preview" && (event.key === "ArrowLeft" || event.key === "ArrowRight")) {
      if (view === "tree" && entry && isFolder(entry) && unfolded.has(entry.path) !== forward) toggle(entry.path);
      return view === "tree";
    }
    if (view === "preview" && (event.key === "ArrowUp" || event.key === "ArrowDown") && entries[from]) {
      // The next line starts where the vertical position changes. The closest tile in it is the target.
      const place = entries[from].getBoundingClientRect();
      const others = entries.map((row, index) => ({ index, box: row.getBoundingClientRect() }))
        .filter(({ box }) => forward ? box.top > place.top + 4 : box.top < place.top - 4);
      const line = others.length ? (forward ? Math.min : Math.max)(...others.map(({ box }) => box.top)) : 0;
      next = others.filter(({ box }) => Math.abs(box.top - line) < 4).sort((left, right) => Math.abs(left.box.left - place.left) - Math.abs(right.box.left - place.left))[0]?.index ?? from;
    }
    const target = entries[Math.max(0, Math.min(entries.length - 1, next))];
    if (!target) return false;
    target.querySelector<HTMLElement>(".entry-open")?.focus();
    target.scrollIntoView({ block: "nearest" });
    if (event.shiftKey) range(target.dataset.path!); else pickOnly(target.dataset.path!);
    return true;
  }
  const toggle = (entry: string) => setUnfolded((current) => {
    const next = new Set(current);
    if (!next.delete(entry)) next.add(entry);
    return next;
  });

  function press(event: KeyboardEvent) {
    const target = event.target as HTMLElement;
    if (event.defaultPrevented || target.closest("input, textarea, select, dialog") || document.querySelector("dialog[open]")) return;
    const command = event.metaKey || event.ctrlKey;
    const inList = Boolean(list.current?.contains(target));
    const run = (): unknown => {
      if (command && event.key === "a") { setSelected(new Set(shown())); return true; }
      if (command && event.key === "v") { if (!clipboard) return false; paste(); return true; }
      if (command && event.key === "ArrowUp") { if (!path) return false; router.push(link({ path: parentOf(path), q: "", deep: "", group: "" })); return true; }
      if (event.key.startsWith("Arrow") && !command && !event.altKey) return (inList || target === document.body) && step(event);
      if (!chosen.length) return false;
      if (command && event.key === "c") { if (getSelection()?.toString()) return false; remember(true); return true; }
      if (command && event.key === "x") { remember(false); return true; }
      if (event.key === "Escape") { clear(); return true; }
      if (!inList && target !== document.body) return false;
      if (sound && event.key === " ") { listen(); return true; }
      if (chosen.length === 1 && (event.key === "Enter" || command && event.key === "ArrowDown")) { open(chosen[0]); return true; }
      if (chosen.length === 1 && event.key === "F2" && movable) { setAsking("rename"); return true; }
      if (event.key === "Delete" || event.key === "Backspace") { if (removable) trash(); else setNotice("This folder belongs to the structure of the library and cannot be deleted."); return true; }
      return false;
    };
    if (run()) event.preventDefault();
  }
  const latest = useRef(press);
  useEffect(() => { latest.current = press; });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => latest.current(event);
    // Before the player, which also listens for the space bar.
    window.addEventListener("keydown", listen, true);
    return () => window.removeEventListener("keydown", listen, true);
  }, []);

  // A message belongs to the folder it was shown in.
  useEffect(() => () => setNotice(""), []);

  const move = useCallback((by: number) => setOpened((current) => {
    const others = data?.items.filter((item) => !pageOf(item)) ?? [];
    return others[others.findIndex((item) => item.path === current?.path) + by] ?? current;
  }), [data]);

  const parts = path ? path.split("/") : [];
  const trail = [{ name: "Files", path: "" }, ...parts.map((name, index) => ({ name, path: parts.slice(0, index + 1).join("/") }))];
  const groups = data ? (Object.entries(data.groups) as [Group, number][]).sort(([left], [right]) => order(left) - order(right) || left.localeCompare(right)) : [];
  const desk = { selected, cut: new Set(clipboard && !clipboard.copy ? clipboard.paths : []), unfolded, sort, know, toggle, pick, open, drop,
    drag: (event: React.DragEvent, entry: Entry) => {
      const taken = selected.has(entry.path) ? chosen : [entry];
      if (!taken.every((one) => one.movable)) { event.preventDefault(); setNotice("Only originals in raw can be moved."); return; }
      if (!selected.has(entry.path)) pickOnly(entry.path);
      startDrag(event, taken.map((one) => one.path));
    } };
  const single = chosen.length === 1 ? chosen[0] : null;
  const close = () => setAsking("");

  return <>
    <header className="files-heading">
      <div className="title-row"><h1>{trail.at(-1)!.name}</h1>{data && <p>{countLabel("Files", data.files)}, {sizeLabel(data.size)}</p>}</div>
      {trail.length > 1 && <nav className="trail" aria-label="Folders above">{trail.slice(0, -1).map((step) =>
        <TrailLink key={step.path} {...step} href={link({ path: step.path, q: "", deep: "", group: "" })} onDrop={drop} />)}</nav>}
      {data?.area && <p className="hint">{areas[data.area]}</p>}
    </header>
    <nav className="index" aria-label="Folders and filters">
      {children}
      {deep && <Facet title="Type" entries={groups.map(([value, count]) => ({ value, label: value, count }))} current={params.group} href={(group) => link({ group })} />}
    </nav>
    <div className="results">
      {!path && <OldFolders />}
      <div className="files-bar">
        <div className="button-row">
          <div className="segments" role="group" aria-label="View">{Object.entries(views).map(([value, label]) =>
            <Link key={value} href={link({ view: value })} scroll={false} aria-current={view === value ? "true" : undefined}>{label}</Link>)}</div>
          {!params.q && <div className="segments" role="group" aria-label="Contents">
            <Link href={link({ deep: "", group: "" })} scroll={false} aria-current={deep ? undefined : "true"}>Folders</Link>
            <Link href={link({ deep: "1" })} scroll={false} aria-current={deep ? "true" : undefined}>All files</Link>
          </div>}
        </div>
        <div className="button-row">
          <button type="button" className="button touch-only" aria-pressed={selecting} onClick={() => selecting ? clear() : setSelecting(true)}>{selecting ? "Done" : "Select"}</button>
          {clipboard && data?.writable && <button type="button" className="button" onClick={paste}>{clipboard.copy ? "Paste" : "Move"} {itemsLabel(clipboard.paths.length)} here</button>}
          {data?.writable && !deep && <button type="button" className="button" onClick={() => setAsking("folder")}>New folder</button>}
        </div>
      </div>
      {!data && <section className="no-results"><p role="status">{error ? "This folder no longer exists." : "Loading…"}</p>{error && <Link className="button" href="/files">Show all files</Link>}</section>}
      {data && <>
        {error && <p role="status">{error}</p>}
        {!data.folders.length && !data.items.length && <section className="no-results"><p className="display">{params.q || params.group ? "Nothing found." : "This folder is empty."}</p>
          <p>{params.q || params.group ? "Try another word or remove a filter." : data.writable ? "Drag files here, or paste what you copied." : "Add files to fill your library."}</p></section>}
        <div ref={list} className="entries" onClick={(event) => { if (!(event.target as HTMLElement).closest("[data-path], a, button")) clear(); }}>
          <WithReference needed={view === "preview" && data.items.some(isPreset)}>{(reference) => <>
            <div className="entry-columns" role="group" aria-label="Sort by">{Object.entries(columns).map(([value, label]) =>
              <Link key={value} href={link({ sort: value === "name" ? "" : value })} scroll={false} aria-current={(sort || "name") === value ? "true" : undefined}>{label}</Link>)}</div>
            <ul className={view === "preview" ? "entry-grid" : undefined}>
              {path && !deep && <Parent path={parentOf(path)} href={link({ path: parentOf(path), group: "" })} view={view} onDrop={drop} />}
              <Entries folder={data} desk={{ ...desk, reference }} view={view} deep={deep} depth={0} /></ul></>}</WithReference>
          {data.page < data.pages && <p ref={sentinel} className="loading-more">Loading more…</p>}
        </div>
      </>}
    </div>
    {opened && <AssetDialog item={opened} onClose={() => setOpened(null)} onMove={move} />}
    {chosen.length > 0 ? <div className="selection-bar" role="region" aria-label="Selection">
      <span>{notice || (single && !removable ? `${single.name} belongs to the structure of the library` : `${itemsLabel(chosen.length)} selected`)}</span>
      {single && <button type="button" onClick={() => open(single)}>Open</button>}
      {sound && <button type="button" onClick={listen}>{player.playing && player.track?.id === sound.id ? "Pause" : "Play"}</button>}
      {movable && <button type="button" onClick={() => setAsking("move")}>Move</button>}
      {movable && <button type="button" onClick={() => setAsking("copy")}>Copy</button>}
      {movable && single && <button type="button" onClick={() => setAsking("rename")}>Rename</button>}
      {files.length === chosen.length && <>
        {files.every((file) => !file.archive) && <button type="button" onClick={() => setAsking("collection")}>Add to collection</button>}
        <button type="button" onClick={() => setAsking("tags")}>Tag</button>
        {files.every((file) => file.group === "Audio") && <button type="button" onClick={() => setAsking("sounds")}>Categorize</button>}
        <button type="button" onClick={() => setAsking("rights")}>Set rights</button></>}
      {single && !isFolder(single) && <a href={"/api/download/" + single.id} download>Download</a>}
      {removable && <button type="button" onClick={trash}>Move to trash</button>}
      <button type="button" onClick={clear}>Clear</button>
    </div> : notice && <div className="selection-bar" role="status"><span>{notice}</span><button type="button" onClick={() => setNotice("")}>Close</button></div>}
    {asking === "folder" && <NameDialog title="New folder" action="Create" onSubmit={(name) => named("folder", name)} onClose={close} />}
    {asking === "rename" && single && <NameDialog title={`Rename ${single.name}`} action="Rename" name={single.name} onSubmit={(name) => named("rename", name)} onClose={close} />}
    {(asking === "move" || asking === "copy") && <TargetDialog title={`${asking === "move" ? "Move" : "Copy"} ${itemsLabel(chosen.length)}`} action={asking === "move" ? "Move here" : "Copy here"}
      start={data?.writable ? path : ""} onSubmit={(target) => put(target, paths, asking === "copy")} onClose={close} />}
    {asking === "collection" && <CollectionDialog refs={files.map(refOf)} onClose={close} onDone={clear} />}
    {asking === "tags" && <TagsDialog refs={files.map(refOf)} onClose={close} onDone={() => { close(); refresh(); }} />}
    {asking === "sounds" && <SoundDialog refs={files.map(refOf)} onClose={close} onDone={() => { close(); refresh(); }} />}
    {asking === "rights" && <RightsDialog refs={files.map(refOf)} onClose={close} onDone={() => { close(); refresh(); }} />}
  </>;
}

const order = (group: string) => (mainGroups as string[]).includes(group) ? (mainGroups as string[]).indexOf(group) : mainGroups.length;

function TrailLink({ name, path, href, onDrop }: { name: string; path: string; href: string; onDrop: Desk["drop"] }) {
  // Only the folders inside raw take files: the third step of the path and below.
  const drop = useDropTarget(path, path.split("/")[1] === "raw", onDrop);
  return <span><Link href={href} {...drop}>{name}</Link></span>;
}

/** Presets are shown on a photo. It is only loaded if there are any. */
function WithReference({ needed, children }: { needed: boolean; children: (reference: Reference | null) => ReactNode }) {
  return needed ? <WithPhoto>{children}</WithPhoto> : children(null);
}

function WithPhoto({ children }: { children: (reference: Reference | null) => ReactNode }) {
  const photo = usePresetReference(560);
  return <><PresetBar {...photo} />{children(photo.reference)}</>;
}

interface EntriesProps {
  folder: Folder;
  desk: Desk;
  view: string;
  deep: boolean;
  depth: number;
}

/** The way up, as the first entry. It is no real entry, so it cannot be selected. */
function Parent({ path, href, view, onDrop }: { path: string; href: string; view: string; onDrop: Desk["drop"] }) {
  const drop = useDropTarget(path, path.split("/")[1] === "raw", onDrop);
  const tile = view === "preview";
  const picture = <span className="file-picture parent-picture" aria-hidden="true">↑</span>;
  return <li className={tile ? "entry entry-tile" : "entry entry-row"} style={{ "--depth": 0 }} {...drop}>
    {view === "tree" && <i className="disclosure" />}
    <Link className="entry-open" href={href} draggable={false} title={`Up to ${nameOf(path) || "Files"}`} aria-label={`Up to ${nameOf(path) || "Files"}`}>
      {tile ? <>{picture}<span className="entry-label">..</span></> : <span className="entry-name">{picture}<span>..</span></span>}
    </Link>
  </li>;
}

function Entries({ folder, desk, view, deep, depth }: EntriesProps) {
  const entries = [...folder.folders, ...folder.items];
  if (depth) desk.know(entries);
  return entries.map((entry) => view === "preview" ? <Tile key={entry.path} entry={entry} desk={desk} deep={deep} /> : <Row key={entry.path} entry={entry} desk={desk} tree={view === "tree" && !deep} deep={deep} depth={depth} />);
}

function Level({ path, desk, depth }: { path: string; desk: Desk; depth: number }) {
  const { data, error, sentinel } = usePaged<Folder>("files?" + new URLSearchParams({ path, ...(desk.sort && { sort: desk.sort }) }));
  if (!data) return <li className="entry-note" style={{ "--depth": depth }}>{error || "Loading…"}</li>;
  return <>
    {!data.folders.length && !data.items.length && <li className="entry-note" style={{ "--depth": depth }}>Empty</li>}
    <Entries folder={data} desk={desk} view="tree" deep={false} depth={depth} />
    {data.page < data.pages && <li className="entry-note" style={{ "--depth": depth }}><p ref={sentinel}>Loading more…</p></li>}
  </>;
}

function useEntry(entry: Entry, { selected, cut, drag, drop, pick, open }: Desk) {
  const target = useDropTarget(entry.path, isFolder(entry) && entry.writable, drop);
  const active = selected.has(entry.path);
  return {
    row: { "data-path": entry.path, "data-selected": active || undefined, "data-cut": cut.has(entry.path) || undefined, draggable: true,
      onDragStart: (event: React.DragEvent) => drag(event, entry), ...target },
    button: { type: "button" as const, className: "entry-open", "aria-pressed": active, title: entry.name,
      onClick: (event: MouseEvent) => pick(event, entry), onDoubleClick: (event: MouseEvent) => { if (!event.shiftKey && !event.metaKey && !event.ctrlKey) open(entry); } },
  };
}

function Row({ entry, desk, tree, deep, depth }: { entry: Entry; desk: Desk; tree: boolean; deep: boolean; depth: number }) {
  const { row, button } = useEntry(entry, desk);
  const folder = isFolder(entry);
  const unfolded = tree && folder && desk.unfolded.has(entry.path);
  return <>
    <li className="entry entry-row" style={{ "--depth": depth }} {...row}>
      {tree && <Disclosure open={unfolded} shown={folder} name={entry.name} onToggle={() => desk.toggle(entry.path)} />}
      <button {...button}>
        <span className="entry-name">{folder ? <FolderPicture folder={entry} /> : <FilePicture item={entry} />}
          <span>{folder ? <FolderName folder={entry} /> : entry.name}{deep && <small>{parentOf(entry.path).replaceAll("/", " / ")}</small>}</span></span>
        <span>{folder ? countLabel("Files", entry.count) : entry.ext.toUpperCase()}</span><span>{folder && !entry.count ? "" : sizeLabel(entry.size)}</span>
        <span>{folder ? "" : dateLabel(entry.added)}</span>
      </button>
    </li>
    {unfolded && <Level path={entry.path} desk={desk} depth={depth + 1} />}
  </>;
}

function Tile({ entry, desk, deep }: { entry: Entry; desk: Desk; deep: boolean }) {
  const { row, button } = useEntry(entry, desk);
  return <li className="entry entry-tile" {...row}><button {...button}>
    {isFolder(entry) ? <FolderPicture folder={entry} /> : <FilePicture item={entry} reference={desk.reference} />}
    <span className="entry-label">{isFolder(entry) ? <FolderName folder={entry} /> : displayName(entry)}
      {(isFolder(entry) || deep) && <small>{isFolder(entry) ? countLabel("Files", entry.count) : parentOf(entry.path).replaceAll("/", " / ")}</small>}</span>
  </button></li>;
}
