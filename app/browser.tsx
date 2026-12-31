"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type ReactNode, startTransition, useCallback, useEffect, useState } from "react";
import { browseUrl, contentsLabel, countLabel, formFields, foundLabel, isPreset, mainGroups, messageOf, otherCount, post, request, selectionRef, sizeLabel, sourcePath, usages } from "./api";
import { areaFilter, areaOf, groupLabel, partsOf, sourceLabel } from "./areas";
import { AssetDialog } from "./asset-dialog";
import { favorites, SelectButton, SelectionBar } from "./collections";
import { PackCard, packUrl } from "./preset-pack";
import { usePaged } from "./paged";
import { ModelsCard, ProjectCard } from "./project-card";
import { type Reference, usePresetReference } from "./preset-preview";
import { PresetBar, PresetTile } from "./preset-tile";
import { SaveSearch } from "./saved-searches";
import { RightsLabel, SourceDialog, UsedIn } from "./rights";
import { FontCard, FontLine, SpecimenBar } from "./specimen";
import { facetTitles } from "./sound-labels";
import { SoundLine } from "./sound-line";
import { colorLabel, Swatch } from "./swatch";
import { FileLine, MediaTile } from "./tiles";
import type { Area, Browse, Color, FileItem, Group, Item, Source, Restrictions, SoundFacet, SourceLink, Usage } from "./types";
import { useWorkspace } from "./workspace-state";

type Kind = "font" | "pack" | "project" | "models" | "preset" | "media" | "sound" | "file";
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
  if (item.project) return "project";
  if (item.models) return "models";
  if (isPreset(item)) return "preset";
  if (["Images", "Vectors", "Design", "3D", "Video", "Add-ons"].includes(item.group) && ["image", "video", "model"].includes(item.preview)) return "media";
  return item.group === "Audio" ? "sound" : "file";
};
const listClass = { font: "font-cards", pack: "pack-grid", project: "project-grid", models: "project-grid", preset: "preset-grid", media: "media-grid", sound: "sound-lines", file: "file-lines" };

export function Browser() {
  const query = useSearchParams().toString();
  // A new query starts a fresh list, so results and open assets never mix between views.
  return <Results key={query} query={query} />;
}

function Results({ query }: { query: string }) {
  const router = useRouter();
  const { refresh } = useWorkspace();
  const params: Filters = Object.fromEntries(new URLSearchParams(query));
  const { view = "", ...filters } = params;
  const listParams = new URLSearchParams(query);
  listParams.delete("view");
  const listQuery = listParams.toString();
  const { data, error, sentinel } = usePaged<Browse>("assets?" + listQuery);
  const [opened, setOpened] = useState<FileItem | null>(null);
  const link: LinkTo = (changes) => browseUrl({ ...params, ...changes });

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
    <Parts filters={filters} />
    <Index filters={filters} data={data} link={link} />
    <div className="results">
      {error && <p role="status">{error}</p>}
      {filters.group === "Fonts" && data.matches > 0 && <SpecimenBar view={view} setView={(value) => router.replace(link({ view: value }), { scroll: false })} />}
      {data.matches === 0 && <section className="no-results"><p className="display">Nothing found.</p>
        <p>{filters.collection && data.collection?.count === 0 ? "Select assets with + while browsing, then add them to this collection." : data.extras && !filters.extras ? "Everything of this kind came with other packs. You can show it at the side." : filters.similar ? "No other picture has similar colors in similar places." : "Try another word or remove a filter."}</p>
        {filters.q && <Link className="button" href={link({ q: "" })}>Clear search</Link>}</section>}
      <Sections items={data.items} view={view} showGroup={!only} showFolder={Boolean(filters.source || filters.project)} onOpen={setOpened} />
      {data.page < data.pages && <p ref={sentinel} className="loading-more">Loading more…</p>}
    </div>
    {opened && <AssetDialog item={opened} onClose={() => setOpened(null)} onMove={move} />}
    <SelectionBar sounds={filters.group === "Audio"} collection={filters.collection} shown={data.items.map(selectionRef)} onChanged={refresh} />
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
  const sounds = items.filter((item): item is FileItem => kind === "sound" && (item as FileItem).preview === "audio");
  const compact = kind === "font" && view === "list";
  return <section className="result-section">
    {section.newGroup && <h2>{groupLabel(section.group)}</h2>}
    {bar}
    {(section.pack || section.folder) && <h3>
      {section.pack && <Link href={packUrl(section.pack.id, section.folder)}>{sourceLabel(section.pack.name)}</Link>}
      {section.folder && section.folder.split("/").map((part, index) => <span key={index}>{part}</span>)}</h3>}
    <ul className={compact ? "font-lines" : listClass[kind]}>{items.map((item) => {
      if (item.family) return compact ? <FontLine key={item.id} item={item} /> : <FontCard key={item.id} item={item} />;
      if (item.set) return <PackCard key={item.id} item={item} reference={reference} />;
      if (item.project) return <ProjectCard key={item.id} item={item} />;
      if (item.models) return <ModelsCard key={item.id} item={item} />;
      if (kind === "preset") return <PresetTile key={item.id} item={item} reference={reference} />;
      if (kind === "media") return <MediaTile key={item.id} item={item} onOpen={() => onOpen(item)} />;
      if (kind === "sound") return <SoundLine key={item.id} item={item} others={sounds} />;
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
  if (data.project) return <ProjectHeading project={data.project} count={count} />;
  if (data.similar) return <header className="title-row"><h1>Like {data.similar.name}</h1><p>{count}</p></header>;
  if (data.collection) return <CollectionHeading key={data.collection.id + data.collection.name} collection={data.collection} count={count} onSaved={onSaved} />;
  return <header className="title-row"><h1>{filters.group === "Files" ? "Other files" : filters.app ?? (filters.group && groupLabel(filters.group)) ?? filters.area ?? (filters.q ? `“${filters.q}”` : "Everything")}</h1><p>{count}</p></header>;
}

/** Switches between the kinds of an area. */
function Parts({ filters }: { filters: Filters }) {
  const { overview } = useWorkspace();
  const area = (filters.area ?? areaOf(filters.group)) as Area | undefined;
  if (!area || filters.source || filters.collection || filters.project || filters.similar) return null;
  const parts = partsOf(area, overview);
  if (parts.length < 2) return null;
  const { q, usage, tag, extras } = filters;
  const every = areaFilter(area);
  const current = parts.find(({ group, app }) => group === filters.group && app === filters.app);
  return <nav className="parts" aria-label={`Kinds in ${area}`}>
    <Link href={browseUrl({ ...every, q, usage, tag, extras })} aria-current={!current && filters.group === every.group && !filters.app ? "page" : undefined}>All</Link>
    {parts.map((part) => <Link key={part.label} href={browseUrl({ group: part.group, app: part.app, q, usage, tag, extras })} aria-current={part === current ? "page" : undefined}>
      {part.label} <small>{part.count.toLocaleString("en")}</small></Link>)}
  </nav>;
}

function ProjectHeading({ project, count }: { project: NonNullable<Browse["project"]>; count: string }) {
  return <header className="source-heading">
    <div className="title-row"><h1>{sourceLabel(project.name)}</h1><p>{count}</p><SelectButton item={{ project }} name={project.name} /></div>
    <dl><div><dt>Source</dt><dd><Link href={browseUrl({ source: project.source.id })}>{sourceLabel(project.source.name)}</Link></dd></div></dl>
  </header>;
}

function SourceHeading({ source, count, whole, onSaved }: { source: Source | null; count: string; whole: boolean; onSaved: () => void }) {
  const { moveToTrash } = useWorkspace();
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  if (!source) return <header className="title-row"><h1>&nbsp;</h1><p>{count}</p></header>;
  const parts = sourceLabel(source.name).split("/");
  const isPack = whole && Boolean(source.groups.Presets) && (source.original || source.id.startsWith("folder:"));
  return <header className="source-heading">
    <div className="title-row"><h1>{parts.map((part, index) => <span key={index}>{part}{index < parts.length - 1 && <i>/</i>}<wbr /></span>)}</h1>
      <p>{count}</p>{isPack && <SelectButton item={{ set: source }} name={`all presets of ${source.name}`} />}
      {whole && !isPack && source.original && (source.groups["3D"] ?? 0) > 1 && <SelectButton item={{ id: "source:" + source.id }} name={`everything in ${source.name}`} />}</div>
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
    {whole && <div className="button-row"><button type="button" className="button" onClick={async () => {
      try { if ((await moveToTrash(["source:" + source.id])).items.length) router.push("/"); } catch (failure) { setError(messageOf(failure)); }
    }}>Move source to trash</button><p role="status">{error}</p></div>}
    {editing && <SourceDialog source={source} onClose={() => setEditing(false)} onSaved={onSaved} />}
  </header>;
}

function CollectionHeading({ collection, count, onSaved }: { collection: NonNullable<Browse["collection"]>; count: string; onSaved: () => void }) {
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
    <Restricted counts={collection.restrictions} />
    {mode === "edit" ? <form className="form inline-form" onSubmit={(event) => {
      event.preventDefault();
      const fields = formFields(event.currentTarget);
      run(async () => { await request(path, post(fields)); onSaved(); setMode(""); });
    }}>
      <label>Name<input name="name" required defaultValue={collection.name} /></label>
      <label>Description<input name="description" defaultValue={collection.description} /></label>
      <button className="button solid">Save</button><button type="button" className="button" onClick={() => setMode("")}>Cancel</button>
    </form> : collection.id === favorites ? null : mode === "delete" ? <div className="button-row"><p>Delete this collection? Its assets stay in your library.</p>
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

const reasons: Record<keyof Restrictions, string> = { expired: "with an expired license", blocked: "marked do not use", trial: "for trial only", personal: "for personal use only", none: "not reviewed" };

function Restricted({ counts }: { counts: Restrictions }) {
  const found = (Object.keys(reasons) as (keyof Restrictions)[]).filter((reason) => counts[reason]);
  if (!found.length) return null;
  return <p className="rights-warning"><strong>Not free for commercial use:</strong> {found.map((reason) => `${countLabel("Files", counts[reason] ?? 0)} ${reasons[reason]}`).join(", ")}.</p>;
}

interface FacetEntry {
  value: string;
  label: string;
  mark?: ReactNode;
  count: number;
  depth?: number;
}

export function Facet({ title, entries, current, href }: { title: string; entries: FacetEntry[]; current?: string; href: (value: string) => string }) {
  if (!entries.length) return null;
  return <section><h2>{title}</h2><ul>{entries.map(({ value, label, mark, count, depth = 0 }) => {
    const active = current === value;
    return <li key={value} style={{ "--depth": depth }}><Link href={href(active ? "" : value)} scroll={false} aria-current={active ? "true" : undefined}>
      <span>{mark}{label}</span>{count > 0 && <small>{count.toLocaleString("en")}</small>}</Link></li>;
  })}</ul></section>;
}

const soundFacets = Object.keys(facetTitles) as SoundFacet[];

function Index({ filters, data, link }: { filters: Filters; data: Browse; link: LinkTo }) {
  const files = otherCount(data.groups);
  const types: FacetEntry[] = [...mainGroups.filter((group) => data.groups[group]).map((group) => ({ value: group, label: groupLabel(group), count: data.groups[group] ?? 0 })),
    ...(files ? [{ value: "Files", label: "Other", count: files }] : [])];
  const inside = filters.folder ?? "";
  // A pack of a normal size shows its whole structure. In larger ones, deeper folders appear along the open path.
  const folders = data.folders.filter(({ path }) => {
    if (data.folders.length <= 40) return true;
    const parent = path.slice(0, Math.max(0, path.lastIndexOf("/")));
    return !parent || inside === parent || inside.startsWith(parent + "/");
  }).map(({ path, count }) => ({ value: path, label: path.split("/").at(-1) ?? "", count, depth: path.split("/").length - 1 }));
  return <nav className="index" aria-label="Filters">
    {(filters.source || filters.collection || filters.project || filters.q || filters.similar) && <Facet title="Type" entries={types} current={filters.group}
      href={(group) => link({ group, folder: "", tag: "", app: "", camera: "", year: "", color: "", ...Object.fromEntries(soundFacets.map((facet) => [facet, ""])) })} />}
    {["Design", "Add-ons", "Adobe"].includes(filters.group ?? "") && (filters.source || filters.collection || filters.project || filters.similar) && <Facet title={filters.group === "Add-ons" ? "Kind" : "App"} entries={Object.entries(data.apps).map(([value, count]) => ({ value, label: value, count }))} current={filters.app}
      href={(app) => link({ app })} />}
    {(filters.source || filters.project) && filters.group && filters.group !== "Fonts" && <Facet title="Folder" entries={folders} current={inside} href={(folder) => link({ folder })} />}
    {filters.group === "Audio" && soundFacets.map((facet) => <Facet key={facet} title={facetTitles[facet]} current={filters[facet]} href={(value) => link({ [facet]: value })}
      entries={Object.entries(data.sounds[facet]).map(([value, count]) => ({ value, label: value, count }))} />)}
    {data.extras > 0 && <section className="extras"><h2>From other packs</h2>
      <p>{countLabel(filters.group ?? "", data.extras)} came with fonts, presets and the like.</p>
      <Link className="text-button" href={link({ extras: filters.extras ? "" : "1" })} scroll={false}>{filters.extras ? "Hide them" : "Show them"}</Link></section>}
    {!filters.source && <Facet title="Source" entries={data.sources.map(({ id, name, count }) => ({ value: id, label: sourceLabel(name), count }))}
      href={(source) => link({ source, folder: "", area: "", extras: "" })} />}
    <Facet title="Tag" entries={Object.entries(data.tags).map(([value, count]) => ({ value, label: value, count }))} current={filters.tag} href={(tag) => link({ tag })} />
    {!filters.source && <Facet title="Rights" entries={(Object.entries(usages) as [Usage, string][]).map(([value, label]) => ({ value: value || "none", label, count: data.usages[value || "none"] ?? 0 }))
      .filter(({ value, count }) => count || filters.usage === value)}
      current={filters.usage} href={(usage) => link({ usage })} />}
    {(filters.similar || ["Graphics", "Media"].includes(filters.area ?? "") || ["Images", "Vectors", "Design", "Add-ons"].includes(filters.group ?? "")) && <Facet title="Color" current={filters.color} href={(color) => link({ color })}
      entries={(Object.entries(data.colors) as [Color, number][]).map(([value, count]) => ({ value, label: colorLabel(value), mark: <Swatch color={value} />, count }))} />}
    {filters.group === "Images" && <Facet title="Camera" entries={Object.entries(data.cameras).map(([value, count]) => ({ value, label: value, count }))} current={filters.camera}
      href={(camera) => link({ camera })} />}
    {filters.group === "Images" && <Facet title="Taken" entries={Object.keys(data.years).sort().reverse().map((value) => ({ value, label: value, count: data.years[value] }))} current={filters.year}
      href={(year) => link({ year })} />}
    <SaveSearch filters={filters} />
  </nav>;
}
