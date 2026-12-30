"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { browseUrl, countLabel, messageOf, post, request, sizeLabel } from "./api";
import type { DuplicateGroup, Resolved } from "./types";
import { useWorkspace } from "./workspace-state";

type SourceGroup = DuplicateGroup & { archives: DuplicateGroup[] };

const shownFiles = 200;

// One folder can match several archives, for example a folder that collects many small downloads.
function bySource(groups: DuplicateGroup[]): SourceGroup[] {
  const sources = new Map<string, DuplicateGroup[]>();
  for (const group of groups) sources.set(group.source, [...(sources.get(group.source) ?? []), group]);
  return [...sources.values()].map((archives) => {
    const sum = (field: "count" | "size") => archives.reduce((total, group) => total + group[field], 0);
    return { ...archives[0], archives, count: sum("count"), size: sum("size") };
  });
}

function useDuplicates() {
  const { revision } = useWorkspace();
  const [state, setState] = useState<{ sources: SourceGroup[] | null; error: string }>({ sources: null, error: "" });
  useEffect(() => {
    let active = true;
    request<DuplicateGroup[]>("duplicates").then((groups) => { if (active) setState({ sources: bySource(groups), error: "" }); })
      .catch((error) => { if (active) setState({ sources: [], error: error.message }); });
    return () => { active = false; };
  }, [revision]);
  return state;
}

export function DuplicatesNote() {
  const { sources } = useDuplicates();
  if (!sources?.length) return null;
  const count = sources.reduce((sum, source) => sum + source.count, 0);
  return <section className="home-section" aria-labelledby="duplicates"><h2 id="duplicates">Duplicates</h2>
    <ul className="table"><li><Link href="/duplicates"><strong>{countLabel("Files", count)} also inside an archive</strong><span>Review</span></Link></li></ul></section>;
}

function DuplicateSource({ group, onResolved }: { group: SourceGroup; onResolved: (name: string, result: Resolved | string) => void }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const { source, name, single, count, total, size, archives } = group;
  const [first] = archives;
  const files = archives.flatMap((archive) => archive.files.map((file) => ({ ...file, archive })));
  const complete = count === total;

  async function resolve() {
    setBusy(true);
    try { onResolved(name, await request<Resolved>("duplicates", post({ source }))); } catch (error) { onResolved(name, messageOf(error)); }
    setBusy(false);
    setAsking(false);
  }

  return <section className="split duplicate-source"><h2><Link href={browseUrl({ source })}>{name}</Link></h2><div>
    <p className="lead">{single ? "This file is" : complete ? `This folder is an unpacked copy. All ${countLabel("Files", total)} are` : `${count} of ${countLabel("Files", total)} are`} also in{" "}
      {archives.length === 1 ? <Link href={browseUrl({ source: first.archive })}>{first.archiveFile}</Link> : `${archives.length} archives`}.</p>
    <details><summary>Show {countLabel("Files", count)}, {sizeLabel(size)}</summary><ul className="duplicate-files">{files.slice(0, shownFiles).map(({ id, path, match, archive }) =>
      <li key={id}><span>{path}</span><small>{archive.archiveFile} / {match}</small></li>)}</ul>
      {count > shownFiles && <p className="hint">and {count - shownFiles} more</p>}</details>
    <div className="button-row">{asking ? <>
      <p>Remove {count === 1 ? "the loose copy" : `${count} loose copies`} from the library? The archive keeps the same content.</p>
      <button type="button" className="button solid" disabled={busy} onClick={resolve}>{busy ? "Checking…" : "Remove"}</button>
      <button type="button" className="button" disabled={busy} onClick={() => setAsking(false)}>Keep</button>
    </> : <button type="button" className="button" onClick={() => setAsking(true)}>Keep only the archive</button>}</div>
  </div></section>;
}

export function Duplicates() {
  const { refresh } = useWorkspace();
  const { sources, error } = useDuplicates();
  const [messages, setMessages] = useState<string[]>([]);
  function resolved(name: string, result: Resolved | string) {
    setMessages(typeof result === "string" ? [`${name}: ${result}`] : [`${name}: ${countLabel("Files", result.removed)} removed.`,
      ...result.kept.map(({ path, reason }) => `${path} was kept. ${reason}`)]);
    refresh();
  }
  return <main className="page">
    <header className="title-row"><h1>Duplicates</h1>{sources && <p>{countLabel("Files", sources.reduce((sum, { count }) => sum + count, 0))}</p>}</header>
    <div role="status" className="duplicate-messages">{error}{messages.map((message) => <p key={message}>{message}</p>)}</div>
    {!sources ? <p>Comparing files…</p> : !sources.length && !error ? <p>No loose file is also inside an archive.</p> :
      <p className="hint">Files are compared by content. Tags, notes, rights and collections move to the archived file.</p>}
    {sources?.map((group) => <DuplicateSource key={group.source} group={group} onResolved={resolved} />)}
  </main>;
}
