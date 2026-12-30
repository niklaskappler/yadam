"use client";

import Link from "next/link";
import { useState } from "react";
import { browseUrl, contentsLabel, countLabel, dateLabel, isExpired, mainGroups } from "./api";
import { CollectionDialog } from "./collections";
import { DuplicatesNote } from "./duplicate-list";
import { Originals } from "./integrity";
import { OldFolders } from "./old-folders";
import { RightsLabel } from "./rights";
import { SavedSearches } from "./saved-searches";
import { useWorkspace } from "./workspace-state";

export default function Home() {
  const { overview } = useWorkspace();
  const [creating, setCreating] = useState(false);
  const counts: [group: string, count: number][] = [...mainGroups.map((group): [string, number] => [group, overview.groups[group] ?? 0]), ["Files", overview.files]];
  const types = counts.filter(([, count]) => count > 0);

  return <main className="page home">
    <h1 className="visually-hidden">Yadam library</h1>
    {overview.error && <p role="status">{overview.error}</p>}
    {overview.ready && !types.length && !overview.error && <section className="home-empty">
      <p className="display">Nothing here yet.</p>
      <p>Drop an archive of fonts or presets anywhere on this page.</p>
      <button type="button" className="button solid" onClick={() => window.dispatchEvent(new Event("yadam:add"))}>Add assets</button>
    </section>}
    <ul className="type-index">
      {types.map(([group, count]) => <li key={group}><Link href={group === "Files" ? "/files" : browseUrl({ group })}>
        <span>{group}</span><small>{count.toLocaleString("en")}</small></Link></li>)}
    </ul>
    {overview.expiring.length > 0 && <section className="home-section" aria-labelledby="expiring">
      <h2 id="expiring">Licenses to renew</h2>
      <ul className="table">{overview.expiring.map(({ id, name, expires }) => <li key={id}><Link href={browseUrl({ source: id })}>
        <strong>{name}</strong><span>{isExpired(expires) ? "Ended" : "Ends"} {dateLabel(expires)}</span>{isExpired(expires) && <RightsLabel expires={expires} />}</Link></li>)}</ul>
    </section>}
    {overview.sources.length > 0 && <section className="home-section" aria-labelledby="sources">
      <h2 id="sources">Sources</h2>
      <ul className="table">{overview.sources.map((source) => <li key={source.id}>
        <Link href={browseUrl({ source: source.id })}>
          <strong>{source.name}</strong><span>{contentsLabel(source.groups)}</span><RightsLabel {...source.rights} />
        </Link></li>)}</ul>
    </section>}
    {overview.ready && types.length > 0 && <section className="home-section" aria-labelledby="collections">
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
