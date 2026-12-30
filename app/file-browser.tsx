"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useRef, useState } from "react";
import { countLabel, dateLabel, displayName, filesUrl, isPreset, mainGroups, selectionRef, sizeLabel } from "./api";
import { AssetDialog } from "./asset-dialog";
import { Facet } from "./browser";
import { SelectButton, SelectionBar } from "./collections";
import { usePaged } from "./paged";
import { type Reference, usePresetReference } from "./preset-preview";
import { PresetBar, PresetTile, useNear } from "./preset-tile";
import { useFont } from "./specimen";
import type { Folder, Group, ListedFile } from "./types";
import { useWorkspace } from "./workspace-state";

const sorts = { name: "Name", type: "Type", size: "Size", added: "Added" };
const pageOf = (item: ListedFile) => item.fontKey ? "/fonts/" + encodeURIComponent(item.fontKey) + "?style=" + encodeURIComponent(item.id)
  : isPreset(item) ? "/presets/" + encodeURIComponent(item.id) : "";

export function FileBrowser() {
  const query = useSearchParams().toString();
  return <Files key={query} query={query} />;
}

function Files({ query }: { query: string }) {
  const { refresh } = useWorkspace();
  const params: Partial<Record<string, string>> = Object.fromEntries(new URLSearchParams(query));
  const { view = "" } = params;
  const listParams = new URLSearchParams(query);
  listParams.delete("view");
  const { data, error, sentinel } = usePaged<Folder>("files?" + listParams.toString());
  const [opened, setOpened] = useState<ListedFile | null>(null);
  const link = (changes: Partial<Record<string, string>>) => filesUrl({ ...params, ...changes });
  const move = useCallback((step: number) => setOpened((current) => {
    const files = data?.items.filter((item) => !pageOf(item)) ?? [];
    return files[files.findIndex(({ id }) => id === current?.id) + step] ?? current;
  }), [data]);

  if (!data) return <main className="page no-results"><p role="status">{error ? "This folder is empty or no longer exists." : "Loading…"}</p>
    {error && <Link className="button" href="/files">Show all files</Link>}</main>;
  const parts = data.path ? data.path.split("/") : [];
  const trail = [{ name: "Files", href: link({ source: "", path: "", q: "" }) },
    ...(data.source ? [{ name: data.source.name, href: link({ path: "", q: "" }) }] : []),
    ...parts.map((name, index) => ({ name, href: link({ path: parts.slice(0, index + 1).join("/"), q: "" }) }))];
  const groups = (Object.entries(data.groups) as [Group, number][]).sort(([left], [right]) => order(left) - order(right) || left.localeCompare(right));
  const deep = Boolean(params.deep || params.q);
  return <main className="page browse">
    <header className="files-heading">
      <div className="title-row"><h1>{trail.at(-1)!.name}</h1><p>{countLabel("Files", data.files)}, {sizeLabel(data.size)}</p></div>
      {trail.length > 1 && <nav className="trail" aria-label="Folders above">{trail.slice(0, -1).map(({ name, href }) => <Link key={href} href={href}>{name}</Link>)}</nav>}
    </header>
    <nav className="index" aria-label="Filters">
      <Facet title="Type" entries={groups.map(([value, count]) => ({ value, label: value, count }))} current={params.group} href={(group) => link({ group })} />
      <Facet title="Sort by" entries={Object.entries(sorts).map(([value, label]) => ({ value, label, count: 0 }))} current={params.sort || "name"}
        href={(sort) => link({ sort: sort === "name" ? "" : sort })} />
    </nav>
    <div className="results">
      <div className="files-bar">
        <div className="segments" role="group" aria-label="View">
          <Link href={link({ view: "" })} scroll={false} aria-current={view !== "preview" ? "true" : undefined}>List</Link>
          <Link href={link({ view: "preview" })} scroll={false} aria-current={view === "preview" ? "true" : undefined}>Preview</Link>
        </div>
        {!params.q && <div className="segments" role="group" aria-label="Folders">
          <Link href={link({ deep: "" })} scroll={false} aria-current={deep ? undefined : "true"}>Folders</Link>
          <Link href={link({ deep: "1" })} scroll={false} aria-current={deep ? "true" : undefined}>All files</Link>
        </div>}
      </div>
      {error && <p role="status">{error}</p>}
      {data.files === 0 && <section className="no-results"><p className="display">Nothing found.</p><p>Try another word or remove a filter.</p></section>}
      {data.folders.length > 0 && <ul className={view === "preview" ? "folder-grid" : "file-lines"}>{data.folders.map((folder) => <li key={folder.source + folder.path}>
        <Link className="folder" href={link({ source: folder.source, path: folder.path })}>
          <strong>{folder.name}</strong><span>{countLabel("Files", folder.count)}</span><span>{sizeLabel(folder.size)}</span></Link></li>)}</ul>}
      {data.items.length > 0 && (view !== "preview"
        ? <ul className="file-lines">{data.items.map((item) => <FileRow key={item.id} item={item} deep={deep} onOpen={() => setOpened(item)} />)}</ul>
        : data.items.some(isPreset) ? <PresetFiles items={data.items} onOpen={setOpened} /> : <Tiles items={data.items} onOpen={setOpened} reference={null} />)}
      {data.page < data.pages && <p ref={sentinel} className="loading-more">Loading more…</p>}
    </div>
    {opened && <AssetDialog item={opened} onClose={() => setOpened(null)} onMove={move} />}
    <SelectionBar shown={data.items.map(selectionRef)} onChanged={refresh} />
  </main>;
}

const order = (group: string) => (mainGroups as string[]).includes(group) ? (mainGroups as string[]).indexOf(group) : mainGroups.length;

function FileRow({ item, deep, onOpen }: { item: ListedFile; deep: boolean; onOpen: () => void }) {
  const place = [item.source.single ? "" : item.source.name, item.folder].filter(Boolean).join(" / ");
  const content = <><strong>{item.name}</strong><span>{deep ? place : item.group}</span><span>{item.ext.toUpperCase()}</span><span>{sizeLabel(item.size)}</span><span>{dateLabel(item.added)}</span></>;
  return <li className="file-line file-dated">
    {pageOf(item) ? <Link className="file-open" href={pageOf(item)} prefetch={false}>{content}</Link>
      : <button type="button" className="file-open" onClick={onOpen}>{content}</button>}
    <SelectButton item={{ id: item.id }} name={item.name} />
  </li>;
}

function PresetFiles({ items, onOpen }: { items: ListedFile[]; onOpen: (item: ListedFile) => void }) {
  const photo = usePresetReference(560);
  return <><PresetBar {...photo} /><Tiles items={items} onOpen={onOpen} reference={photo.reference} /></>;
}

function Tiles({ items, onOpen, reference }: { items: ListedFile[]; onOpen: (item: ListedFile) => void; reference: Reference | null }) {
  return <ul className="file-grid">{items.map((item) => isPreset(item) ? <PresetTile key={item.id} item={item} reference={reference} />
    : <FileTile key={item.id} item={item} onOpen={() => onOpen(item)} />)}</ul>;
}

function FileTile({ item, onOpen }: { item: ListedFile; onOpen: () => void }) {
  const tile = useRef<HTMLLIElement>(null);
  const near = useNear(tile);
  const [failed, setFailed] = useState(false);
  const fontFamily = useFont({ id: item.id, preview: near ? item.preview : "" });
  const url = "/api/preview/" + item.id;
  const picture = failed ? null : item.preview === "image" ? <img src={"/api/thumbnail/" + item.id} alt="" loading="lazy" decoding="async" onError={() => setFailed(true)} />
    : item.preview === "video" && near ? <video src={url} muted playsInline preload="metadata" onError={() => setFailed(true)} />
      : fontFamily ? <b style={{ fontFamily }}>Aa</b> : null;
  const content = picture ?? <span>{item.ext.toUpperCase() || "File"}</span>;
  const label = `Open ${item.name}`;
  return <li ref={tile} className="media-tile file-tile">
    {pageOf(item) ? <Link className="media-open" href={pageOf(item)} prefetch={false} aria-label={label}>{content}</Link>
      : <button type="button" className="media-open" onClick={onOpen} aria-label={label}>{content}</button>}
    <p title={item.name}>{displayName(item)}</p>
    <SelectButton item={{ id: item.id }} name={item.name} />
  </li>;
}
