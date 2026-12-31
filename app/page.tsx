"use client";

import Link from "next/link";
import { useState } from "react";
import { browseUrl, contentsLabel, countLabel, dateLabel, isExpired } from "./api";
import { areaFilter, areaNames, countOf, partsOf, sourceLabel } from "./areas";
import { CollectionDialog } from "./collections";
import { DuplicatesNote } from "./duplicate-list";
import { FilePicture } from "./file-picture";
import { Originals } from "./integrity";
import { OldFolders } from "./old-folders";
import { RightsLabel } from "./rights";
import { SavedSearches } from "./saved-searches";
import type { FileItem } from "./types";
import { useWorkspace } from "./workspace-state";

const shownSources = 5;
const pageOf = (id: string, item: FileItem) => item.fontKey && item.source.single ? "/fonts/" + item.fontKey : browseUrl({ source: id });

export default function Home() {
  const { overview } = useWorkspace();
  const [creating, setCreating] = useState(false);
  const [allSources, setAllSources] = useState(false);
  const shown = areaNames.filter((area) => countOf(area, overview) > 0);
  const newest = overview.sources.toSorted((left, right) => right.added.localeCompare(left.added));

  return <main className="page home">
    <h1 className="visually-hidden">Yadam library</h1>
    {overview.error && <p role="status">{overview.error}</p>}
    {overview.ready && !overview.files && !overview.error && <section className="home-empty">
      <p className="display">Nothing here yet.</p>
      <p>Drop an archive of fonts or presets anywhere on this page.</p>
      <button type="button" className="button solid" onClick={() => window.dispatchEvent(new Event("yadam:add"))}>Add assets</button>
    </section>}
    <ul className="type-index">
      {shown.map((area) => <li key={area}>
        <Link href={browseUrl(areaFilter(area))}><span>{area}</span><small>{countOf(area, overview).toLocaleString("en")}</small></Link>
        {area !== "Fonts" && <ul className="type-parts">{partsOf(area, overview).map(({ label, group, app, count }) => <li key={label}>
          <Link href={browseUrl({ group, app })}>{label} <small>{count.toLocaleString("en")}</small></Link></li>)}</ul>}
      </li>)}
    </ul>
    {overview.recent.length > 0 && <section className="home-section" aria-labelledby="recent">
      <h2 id="recent">Recently added</h2>
      <ul className="recent">{overview.recent.map(({ id, name, item }) => <li key={id}><Link href={pageOf(id, item)} title={name}><FilePicture item={item} /><span>{sourceLabel(name)}</span></Link></li>)}</ul>
    </section>}
    {overview.expiring.length > 0 && <section className="home-section" aria-labelledby="expiring">
      <h2 id="expiring">Licenses to renew</h2>
      <ul className="table">{overview.expiring.map(({ id, name, expires }) => <li key={id}><Link href={browseUrl({ source: id })}>
        <strong>{name}</strong><span>{isExpired(expires) ? "Ended" : "Ends"} {dateLabel(expires)}</span>{isExpired(expires) && <RightsLabel expires={expires} />}</Link></li>)}</ul>
    </section>}
    {overview.sources.length > 0 && <section className="home-section" aria-labelledby="sources">
      <h2 id="sources">Sources</h2>
      <div><ul className="table">{(allSources ? overview.sources : newest.slice(0, shownSources)).map((source) => <li key={source.id}>
        <Link href={browseUrl({ source: source.id })}>
          <strong title={source.name}>{sourceLabel(source.name)}</strong><span>{contentsLabel(source.groups)}</span><RightsLabel {...source.rights} />
        </Link></li>)}</ul>
        {overview.sources.length > shownSources && <button type="button" className="button" onClick={() => setAllSources(!allSources)}>{allSources ? "Show the newest" : `Show all ${overview.sources.length}`}</button>}</div>
    </section>}
    {overview.ready && overview.files > 0 && <section className="home-section" aria-labelledby="collections">
      <h2 id="collections">Collections</h2>
      <div>
        <ul className="table">{overview.collections.map((entry) => <li key={entry.id}>
          <Link href={browseUrl({ collection: entry.id })}><strong>{entry.name}</strong><span>{entry.description}</span><span>{entry.count}</span></Link></li>)}</ul>
        <button type="button" className="button" onClick={() => setCreating(true)}>New collection</button>
      </div>
    </section>}
    <SavedSearches />
    <DuplicatesNote />
    {overview.trash > 0 && <section className="home-section" aria-labelledby="trash"><h2 id="trash">Trash</h2>
      <ul className="table"><li><Link href="/trash"><strong>{countLabel("Entries", overview.trash)}</strong><span>Restore or delete</span></Link></li></ul></section>}
    <OldFolders />
    <Originals />
    {creating && <CollectionDialog refs={[]} onClose={() => setCreating(false)} />}
  </main>;
}
