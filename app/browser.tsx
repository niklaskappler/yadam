"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type ReactNode, startTransition, useCallback, useEffect, useRef, useState } from "react";
import { browseUrl, contentsLabel, foundLabel, formFields, isPreset, mainGroups, messageOf, otherCount, post, request, sizeLabel, sourcePath, usages } from "./api";
import { AssetDialog } from "./asset-dialog";
import { SelectButton, SelectionBar } from "./collections";
import { PackCard, packUrl } from "./preset-pack";
import { type Reference, usePresetReference } from "./preset-preview";
import { PresetBar, PresetTile } from "./preset-tile";
import { RightsLabel, SourceDialog, UsedIn } from "./rights";
import { FontCard, FontLine, SpecimenBar } from "./specimen";
import { FileLine, MediaTile } from "./tiles";
import type { Browse, Collection, FileItem, Group, Item, Source, SourceLink, Usage } from "./types";
import { useWorkspace } from "./workspace-state";

type Kind = "font" | "pack" | "preset" | "media" | "file";
type Filters = Partial<Record<string, string>>;
type LinkTo = (changes: Filters) => string;
type Open = (item: FileItem) => void;
/** Neighboring items of the same kind and folder. */
interface SectionData {
  kind: Kind;
  group: Group;
  pack: SourceLink | null;
  folder: string;
  items: Item[];
  newGroup?: boolean;
}

const kindOf = (item: Item): Kind => {
  if (item.family) return "font";
  if (item.set) return "pack";
  if (isPreset(item)) return "preset";
  if (["Images", "Vectors", "Design", "Video"].includes(item.group) && ["image", "video"].includes(item.preview)) return "media";
  return "file";
};
const listClass = { font: "font-cards", pack: "pack-grid", preset: "preset-grid", media: "media-grid", file: "file-lines" };

export function Browser() {
  const query = useSearchParams().toString();
  // A new query starts a fresh list, so results and open assets never mix between views.
  return <Results key={query} query={query} />;
}

// Going back to a view shows what was already loaded, at the same scroll position.
const visited = new Map<string, Browse>();

function Results({ query }: { query: string }) {
  const router = useRouter();
  const { revision, refresh } = useWorkspace();
  const params: Filters = Object.fromEntries(new URLSearchParams(query));
  const { view = "", ...filters } = params;
  const listParams = new URLSearchParams(query);
  listParams.delete("view");
  const listQuery = listParams.toString();
  const [data, setData] = useState(() => visited.get(listQuery) ?? null);
  const [error, setError] = useState("");
  const [opened, setOpened] = useState<FileItem | null>(null);
  const loading = useRef(false);
  const sentinel = useRef<HTMLParagraphElement>(null);
  const pages = useRef(data?.page ?? 1);
  const link: LinkTo = (changes) => browseUrl({ ...params, ...changes });

  useEffect(() => {
    let active = true;
    loading.current = true;
    const wanted = Array.from({ length: pages.current }, (_, index) => request<Browse>(`assets?${listQuery}&page=${index + 1}`));
    Promise.all(wanted).then((results) => {
      if (!active) return;
      const next = { ...results.at(-1)!, items: results.flatMap(({ items }) => items) };
      visited.set(listQuery, next);
      if (visited.size > 20) visited.delete([...visited.keys()][0]);
      setData(next);
      setError("");
    }).catch((failure) => { if (active) setError(failure.message); }).finally(() => { if (active) loading.current = false; });
    return () => { active = false; };
  }, [listQuery, revision]);

  const more = useCallback(async () => {
    if (loading.current || !data || data.page >= data.pages) return;
    loading.current = true;
    try {
      const next = await request<Browse>(`assets?${listQuery}&page=${data.page + 1}`);
      const merged = { ...next, items: [...data.items, ...next.items] };
      pages.current = next.page;
      visited.set(listQuery, merged);
      setData(merged);
    } catch (failure) { setError(messageOf(failure)); }
    loading.current = false;
  }, [data, listQuery]);
  useEffect(() => {
    if (!sentinel.current) return;
    const observer = new IntersectionObserver(([entry]) => { if (entry.isIntersecting) more(); }, { rootMargin: "900px" });
    observer.observe(sentinel.current);
    return () => observer.disconnect();
  }, [more]);

  const browsable = data?.items.filter((item): item is FileItem => ["media", "file"].includes(kindOf(item))) ?? [];
  const move = useCallback((step: number) => setOpened((current) => {
    const next = browsable[browsable.findIndex(({ id }) => id === current?.id) + step];
    return next ?? current;
  // Only the loaded items decide which asset comes next.
  }), [data]);

  if (!data) return <main className="page"><p role="status">{error || "Loading…"}</p></main>;
  const only = filters.group && filters.group !== "Files";
  return <main className="page browse">
    <Heading filters={filters} data={data} onSaved={refresh} />
    <Index filters={filters} data={data} link={link} />
    <div className="results">
      {error && <p role="status">{error}</p>}
      {filters.group === "Fonts" && data.matches > 0 && <SpecimenBar view={view} setView={(value) => router.replace(link({ view: value }), { scroll: false })} />}
      {data.matches === 0 && <section className="no-results"><p className="display">Nothing found.</p>
        <p>{filters.collection && data.collection?.count === 0 ? "Select assets with + while browsing, then add them to this collection." : "Try another word or remove a filter."}</p>
        {filters.q && <Link className="button" href={link({ q: "" })}>Clear search</Link>}</section>}
      <Sections items={data.items} view={view} showGroup={!only} showFolder={Boolean(filters.source)} onOpen={setOpened} />
      {data.page < data.pages && <p ref={sentinel} className="loading-more">Loading more…</p>}
    </div>
    {opened && <AssetDialog item={opened} onClose={() => setOpened(null)} onMove={move} />}
    <SelectionBar collection={filters.collection} onChanged={refresh} />
  </main>;
}

function Sections({ items, view, showGroup, showFolder, onOpen }: { items: Item[]; view: string; showGroup: boolean; showFolder: boolean; onOpen: Open }) {
  const hasPresets = items.some((item) => ["pack", "preset"].includes(kindOf(item)));
  const sections: SectionData[] = [];
  for (const item of items) {
    const kind = kindOf(item);
    // Presets found across packs keep the name of the pack they belong to.
    const pack = !showFolder && item.group === "Presets" && kind !== "pack" && !item.source.single ? item.source : null;
    const folder = (showFolder || pack) && kind !== "font" ? item.folder : "";
    const last = sections.at(-1);
    if (last && last.kind === kind && last.group === item.group && last.folder === folder && last.pack?.id === pack?.id) last.items.push(item);
    else sections.push({ kind, group: item.group, pack, folder, items: [item] });
  }
  const list = sections.map((section, index) => ({ ...section, newGroup: showGroup && section.group !== sections[index - 1]?.group }));
  return hasPresets ? <PresetSections list={list} view={view} onOpen={onOpen} /> : list.map((section) =>
    <Section key={sectionKey(section)} section={section} view={view} onOpen={onOpen} />);
}

const sectionKey = ({ group, pack, folder, kind }: SectionData) => [group, pack?.id, folder, kind].join("|");

function PresetSections({ list, view, onOpen }: { list: SectionData[]; view: string; onOpen: Open }) {
  // Pack covers are larger than preset tiles and need a sharper photo.
  const photo = usePresetReference(list.some(({ kind }) => kind === "pack") ? 960 : 560);
  const first = list.findIndex(({ kind }) => ["pack", "preset"].includes(kind));
  return list.map((section, index) => <Section key={sectionKey(section)} section={section} view={view} onOpen={onOpen}
    reference={photo.reference} bar={index === first && <PresetBar {...photo} hint={section.kind === "pack" ? "Each strip shows a different preset from the pack." : undefined} />} />);
}

function Section({ section, view, onOpen, reference = null, bar }: { section: SectionData; view: string; onOpen: Open; reference?: Reference | null; bar?: ReactNode }) {
  const { kind, items } = section;
  const compact = kind === "font" && view === "list";
  return <section className="result-section">
    {section.newGroup && <h2>{section.group}</h2>}
    {bar}
    {(section.pack || section.folder) && <h3>
      {section.pack && <Link href={packUrl(section.pack.id, section.folder)}>{section.pack.name}</Link>}
      {section.folder && section.folder.split("/").map((part, index) => <span key={index}>{part}</span>)}</h3>}
    <ul className={compact ? "font-lines" : listClass[kind]}>{items.map((item) => {
      if (item.family) return compact ? <FontLine key={item.id} item={item} /> : <FontCard key={item.id} item={item} />;
      if (item.set) return <PackCard key={item.id} item={item} reference={reference} />;
      if (kind === "preset") return <PresetTile key={item.id} item={item} reference={reference} />;
      if (kind === "media") return <MediaTile key={item.id} item={item} onOpen={() => onOpen(item)} />;
      return <FileLine key={item.id} item={item} onOpen={() => onOpen(item)} />;
    })}</ul>
  </section>;
}

function Heading({ filters, data, onSaved }: { filters: Filters; data: Browse; onSaved: () => void }) {
  const { revision } = useWorkspace();
  const [source, setSource] = useState<Source | null>(null);
  useEffect(() => {
    if (!filters.source) return;
    let active = true;
    request<Source>(sourcePath(filters.source)).then((result) => { if (active) setSource(result); }).catch(() => {});
    return () => { active = false; };
  }, [filters.source, revision]);
  const count = foundLabel(filters.group ?? "Everything", data);
  if (filters.source) return <SourceHeading source={source} count={count} whole={!filters.folder} onSaved={onSaved} />;
  if (data.collection) return <CollectionHeading key={data.collection.id + data.collection.name} collection={data.collection} count={count} onSaved={onSaved} />;
  return <header className="title-row"><h1>{filters.group ?? (filters.q ? `“${filters.q}”` : "Everything")}</h1><p>{count}</p></header>;
}

function SourceHeading({ source, count, whole, onSaved }: { source: Source | null; count: string; whole: boolean; onSaved: () => void }) {
  const [editing, setEditing] = useState(false);
  if (!source) return <header className="title-row"><h1>&nbsp;</h1><p>{count}</p></header>;
  const parts = source.name.split("/");
  const isPack = whole && Boolean(source.groups.Presets) && (source.original || source.id.startsWith("folder:"));
  return <header className="source-heading">
    <div className="title-row"><h1>{parts.map((part, index) => <span key={index}>{part}{index < parts.length - 1 && <i>/</i>}<wbr /></span>)}</h1>
      <p>{count}</p>{isPack && <SelectButton item={{ set: source }} name={`all presets of ${source.name}`} />}</div>
    {source.warning && <p role="status">{source.warning}</p>}
    <dl>
      <div><dt>Rights</dt><dd><RightsLabel {...source.rights} />
        {!source.rights.usage && source.detected.license && <small>{source.detected.license} found in {source.detected.file}</small>}
        <button type="button" className="text-button" onClick={() => setEditing(true)}>{source.rights.usage ? "Edit" : "Review rights"}</button></dd></div>
      <div><dt>Original</dt><dd>{source.original ? <><a href={"/api/download/" + source.original.id}>{source.original.name}</a>
        <small>{sizeLabel(source.original.size)}, read-only</small></> : "Loose files"}</dd></div>
      <div><dt>Contains</dt><dd>{contentsLabel(source.groups)}</dd></div>
      {source.url && <div><dt>Downloaded from</dt><dd><a href={source.url} target="_blank" rel="noopener noreferrer">{source.url.replace(/^https?:\/\/(www\.)?/, "")}</a></dd></div>}
      {source.usedIn.length > 0 && <div><dt>Used in</dt><dd><UsedIn entries={source.usedIn} /></dd></div>}
    </dl>
    {editing && <SourceDialog source={source} onClose={() => setEditing(false)} onSaved={onSaved} />}
  </header>;
}

function CollectionHeading({ collection, count, onSaved }: { collection: Collection; count: string; onSaved: () => void }) {
  const router = useRouter();
  const [mode, setMode] = useState("");
  const [message, setMessage] = useState("");
  const path = "collections/" + collection.id;
  async function run(action: () => Promise<void>) {
    try { await action(); } catch (error) { setMessage(messageOf(error)); }
  }
  return <header className="source-heading">
    <div className="title-row"><h1>{collection.name}</h1><p>{count}</p></div>
    {collection.description && <p className="lead">{collection.description}</p>}
    {mode === "edit" ? <form className="form inline-form" onSubmit={(event) => {
      event.preventDefault();
      const fields = formFields(event.currentTarget);
      run(async () => { await request(path, post(fields)); onSaved(); setMode(""); });
    }}>
      <label>Name<input name="name" required defaultValue={collection.name} /></label>
      <label>Description<input name="description" defaultValue={collection.description} /></label>
      <button className="button solid">Save</button><button type="button" className="button" onClick={() => setMode("")}>Cancel</button>
    </form> : mode === "delete" ? <div className="button-row"><p>Delete this collection? Its assets stay in your library.</p>
      <button type="button" className="button solid" onClick={() => run(async () => {
        await request(path, { method: "DELETE" });
        // Leaving and refreshing together avoids reloading the collection that was just deleted.
        startTransition(() => { router.push("/"); onSaved(); });
      })}>Delete collection</button>
      <button type="button" className="button" onClick={() => setMode("")}>Keep</button></div> :
      <div className="button-row"><button type="button" className="button" onClick={() => setMode("edit")}>Edit</button>
        <button type="button" className="button" onClick={() => setMode("delete")}>Delete</button></div>}
    <p role="status">{message}</p>
  </header>;
}

interface FacetEntry {
  value: string;
  label: string;
  count: number;
  depth?: number;
}

function Facet({ title, entries, current, href }: { title: string; entries: FacetEntry[]; current?: string; href: (value: string) => string }) {
  if (!entries.length) return null;
  return <section><h2>{title}</h2><ul>{entries.map(({ value, label, count, depth = 0 }) => {
    const active = current === value;
    return <li key={value} style={{ "--depth": depth }}><Link href={href(active ? "" : value)} scroll={false} aria-current={active ? "true" : undefined}>
      <span>{label}</span>{count > 0 && <small>{count.toLocaleString("en")}</small>}</Link></li>;
  })}</ul></section>;
}

function Index({ filters, data, link }: { filters: Filters; data: Browse; link: LinkTo }) {
  const files = otherCount(data.groups);
  const types: FacetEntry[] = [...mainGroups.filter((group) => data.groups[group]).map((group) => ({ value: group, label: group, count: data.groups[group] ?? 0 })),
    ...(files ? [{ value: "Files", label: "Files", count: files }] : [])];
  const inside = filters.folder ?? "";
  // A pack of a normal size shows its whole structure. In larger ones, deeper folders appear along the open path.
  const folders = data.folders.filter(({ path }) => {
    if (data.folders.length <= 40) return true;
    const parent = path.slice(0, Math.max(0, path.lastIndexOf("/")));
    return !parent || inside === parent || inside.startsWith(parent + "/");
  }).map(({ path, count }) => ({ value: path, label: path.split("/").at(-1) ?? "", count, depth: path.split("/").length - 1 }));
  return <nav className="index" aria-label="Filters">
    {(filters.source || filters.collection || filters.q) && <Facet title="Type" entries={types} current={filters.group}
      href={(group) => link({ group, folder: "", tag: "", app: "" })} />}
    {filters.group === "Design" && <Facet title="App" entries={Object.entries(data.apps).map(([value, count]) => ({ value, label: value, count }))} current={filters.app}
      href={(app) => link({ app })} />}
    {filters.source && filters.group && filters.group !== "Fonts" && <Facet title="Folder" entries={folders} current={inside} href={(folder) => link({ folder })} />}
    {!filters.source && <Facet title="Source" entries={data.sources.map(({ id, name, count }) => ({ value: id, label: name, count }))}
      href={(source) => link({ source, folder: "" })} />}
    <Facet title="Tag" entries={Object.entries(data.tags).map(([value, count]) => ({ value, label: value, count }))} current={filters.tag} href={(tag) => link({ tag })} />
    {!filters.source && <Facet title="Rights" entries={(Object.entries(usages) as [Usage, string][]).map(([value, label]) => ({ value: value || "none", label, count: data.usages[value || "none"] ?? 0 }))
      .filter(({ value, count }) => count || filters.usage === value)}
      current={filters.usage} href={(usage) => link({ usage })} />}
  </nav>;
}
