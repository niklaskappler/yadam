"use client";

import { useEffect, useState } from "react";
import { countLabel, dateLabel, messageOf, post, request, sizeLabel } from "./api";
import type { Emptied, TrashItem } from "./types";
import { useWorkspace } from "./workspace-state";

/** Tells what went to the trash and offers to undo it. */
export function TrashNotice() {
  const { selected, trashed, closeTrashed, refresh } = useWorkspace();
  const [error, setError] = useState("");
  useEffect(() => {
    setError("");
    if (!trashed || trashed.kept.length) return;
    const timer = setTimeout(closeTrashed, 12000);
    return () => clearTimeout(timer);
  }, [trashed]);
  if (!trashed || selected.size) return null;
  const { items, kept } = trashed;
  const moved = items.length === 1 ? "Moved to trash" : `${items.length.toLocaleString("en")} moved to trash`;
  return <div className="selection-bar" role="status">
    <span>{error || [items.length ? moved : "", kept.length ? `${kept[0].path} was kept. ${kept[0].reason}` : ""].filter(Boolean).join(". ")}</span>
    {items.length > 0 && <button type="button" onClick={async () => {
      try { await request("trash/restore", post({ items })); closeTrashed(); refresh(); } catch (failure) { setError(messageOf(failure)); }
    }}>Undo</button>}
    <button type="button" onClick={closeTrashed}>Close</button>
  </div>;
}

function Entry({ item, onRestore, onDelete }: { item: TrashItem; onRestore: () => void; onDelete?: () => void }) {
  const [asking, setAsking] = useState(false);
  return <li>
    <div><strong>{item.name}</strong><small className="path">{item.archive ? `${item.archive} / ${item.place}` : item.place}</small></div>
    <span>{item.files > 1 ? `${countLabel("Files", item.files)}, ` : ""}{sizeLabel(item.size)}</span><span>{dateLabel(item.trashed)}</span>
    <div className="button-row">{asking ? <><button type="button" className="button solid" onClick={onDelete}>Delete for good</button>
      <button type="button" className="button" onClick={() => setAsking(false)}>Keep</button></>
      : <><button type="button" className="button" onClick={onRestore}>Restore</button>
        {onDelete && <button type="button" className="button" onClick={() => setAsking(true)}>Delete</button>}</>}</div>
  </li>;
}

export function TrashList() {
  const { revision, refresh } = useWorkspace();
  const [items, setItems] = useState<TrashItem[] | null>(null);
  const [messages, setMessages] = useState<string[]>([]);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    request<TrashItem[]>("trash").then((result) => { if (active) setItems(result); })
      .catch((error) => { if (active) setMessages([error.message]); });
    return () => { active = false; };
  }, [revision]);

  async function run(action: () => Promise<string[]>) {
    setBusy(true);
    try { setMessages(await action()); } catch (error) { setMessages([messageOf(error)]); }
    setBusy(false);
    setAsking(false);
    refresh();
  }
  const restore = (item: TrashItem) => run(async () => { await request("trash/restore", post({ items: [item.id] })); return [`${item.name} is back in the library.`]; });
  const empty = (id = "") => run(async () => {
    const { deleted, freed, kept } = await request<Emptied>("trash" + (id && "/" + id), { method: "DELETE" });
    return [...(deleted ? [`${deleted} deleted, ${sizeLabel(freed)} freed.`] : []), ...kept.map(({ path, reason }) => `${path} was kept. ${reason}`)];
  });

  const stored = items?.filter(({ archive }) => !archive) ?? [];
  const hidden = items?.filter(({ archive }) => archive) ?? [];
  const size = stored.reduce((sum, item) => sum + item.size, 0);
  return <main className="page trash">
    <header className="title-row"><h1>Trash</h1>{stored.length > 0 && <div className="button-row">{asking ? <>
      <p>Delete {stored.length === 1 ? "this entry" : `these ${stored.length} entries`} for good? This cannot be undone.</p>
      <button type="button" className="button solid" disabled={busy} onClick={() => empty()}>{busy ? "Deleting…" : "Delete for good"}</button>
      <button type="button" className="button" disabled={busy} onClick={() => setAsking(false)}>Keep</button></>
      : <button type="button" className="button" onClick={() => setAsking(true)}>Empty trash, {sizeLabel(size)}</button>}</div>}</header>
    <div role="status" className="duplicate-messages">{messages.map((message) => <p key={message}>{message}</p>)}</div>
    {items?.length === 0 && <p>The trash is empty.</p>}
    {stored.length > 0 && <section className="split"><h2>Files</h2><div>
      <p className="hint">These stay on disk until you delete them here.</p>
      <ul className="trash-lines">{stored.map((item) => <Entry key={item.id} item={item} onRestore={() => restore(item)} onDelete={() => empty(item.id)} />)}</ul></div></section>}
    {hidden.length > 0 && <section className="split"><h2>Hidden in archives</h2><div>
      <p className="hint">Archives never change, so these files are only hidden. To free their space, move the whole archive to the trash.</p>
      <ul className="trash-lines">{hidden.map((item) => <Entry key={item.id} item={item} onRestore={() => restore(item)} />)}</ul></div></section>}
  </main>;
}
