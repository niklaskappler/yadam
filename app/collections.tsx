"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { browseUrl, formFields, messageOf, post, request, type Selectable, selectionRef } from "./api";
import { RightsDialog, TagsDialog } from "./bulk-edit";
import { Dialog } from "./dialog";
import { SoundDialog } from "./sound-dialog";
import { useWorkspace } from "./workspace-state";

export function SelectButton({ item, name }: { item: Selectable; name: string }) {
  const { selected, toggleSelected } = useWorkspace();
  const ref = selectionRef(item);
  const active = selected.has(ref);
  return <button type="button" className="select-button" aria-pressed={active} aria-label={`Select ${name}`}
    onClick={() => toggleSelected(ref)}>{active ? "✓" : "+"}</button>;
}

export const favorites = "favorites";

export function FavoriteButton({ item, name }: { item: Selectable; name: string }) {
  const { overview, refresh } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const ref = selectionRef(item);
  const active = overview.favorites.includes(ref);
  return <button type="button" className="select-button" aria-pressed={active} disabled={busy} aria-label={`Favorite ${name}`} title="Favorite" onClick={async () => {
    setBusy(true);
    try { await request("collections/" + favorites, post(active ? { remove: [ref] } : { add: [ref] })); refresh(); } catch { /* the star shows that nothing changed */ }
    setBusy(false);
  }}>{active ? "★" : "☆"}</button>;
}

export function CollectionDialog({ refs, onClose, onDone }: { refs: string[]; onClose: () => void; onDone?: () => void }) {
  const { overview, refresh } = useWorkspace();
  const router = useRouter();
  const [message, setMessage] = useState("");

  async function run(action: () => Promise<string>) {
    try {
      const id = await action();
      refresh();
      onDone?.();
      onClose();
      if (!refs.length) router.push(browseUrl({ collection: id }));
    } catch (error) { setMessage(messageOf(error)); }
  }

  return <Dialog title={refs.length ? "Add to collection" : "New collection"} onClose={onClose}>
    {refs.length > 0 && overview.collections.some(({ id }) => id !== favorites) && <ul className="pick-list">
      {overview.collections.filter(({ id }) => id !== favorites).map((entry) => <li key={entry.id}>
        <button type="button" onClick={() => run(async () => { await request("collections/" + entry.id, post({ add: refs })); return entry.id; })}>
          <span>{entry.name}</span><small>{entry.count}</small></button></li>)}
    </ul>}
    <form className="form" onSubmit={(event) => {
      event.preventDefault();
      const { name } = formFields(event.currentTarget);
      run(async () => (await request<{ id: string }>("collections", post({ name, add: refs }))).id);
    }}>
      <label>{refs.length ? "New collection" : "Name"}<input name="name" required maxLength={120} /></label>
      <div className="form-end"><p role="status">{message}</p><button className="button solid">Create</button></div>
    </form>
  </Dialog>;
}

export function SelectionBar({ collection, sounds, shown = [], onChanged }: { collection?: string; sounds?: boolean; shown?: string[]; onChanged?: () => void }) {
  const { selected, select, clearSelected, moveToTrash, refresh } = useWorkspace();
  const [open, setOpen] = useState("");
  const [message, setMessage] = useState("");
  if (!selected.size) return null;
  const refs = [...selected];
  const close = () => setOpen("");
  const changed = () => { close(); clearSelected(); refresh(); onChanged?.(); };
  return <>
    <div className="selection-bar" role="region" aria-label="Selection">
      <span>{message || `${selected.size} selected`}</span>
      {shown.some((ref) => !selected.has(ref)) && <button type="button" onClick={() => select(shown)}>Select all shown</button>}
      {collection !== favorites && <button type="button" onClick={async () => {
        try { await request("collections/" + favorites, post({ add: refs })); changed(); } catch (error) { setMessage(messageOf(error)); }
      }}>Favorite</button>}
      <button type="button" onClick={() => setOpen("collection")}>Add to collection</button>
      {refs.length > 1 && !refs.some((ref) => /^(family|set):/.test(ref)) && <button type="button" onClick={async () => {
        try { await request("versions", post({ items: refs })); changed(); } catch (error) { setMessage(messageOf(error)); }
      }}>Keep as versions</button>}
      <button type="button" onClick={() => setOpen("tags")}>Tag</button>
      {sounds && <button type="button" onClick={() => setOpen("sounds")}>Categorize</button>}
      <button type="button" onClick={() => setOpen("rights")}>Set rights</button>
      {collection && <button type="button" onClick={async () => {
        try {
          await request("collections/" + collection, post({ remove: refs }));
          clearSelected();
          refresh();
          onChanged?.();
        } catch (error) { setMessage(messageOf(error)); }
      }}>{collection === favorites ? "Remove from favorites" : "Remove from collection"}</button>}
      <button type="button" onClick={async () => {
        try { await moveToTrash(refs); } catch (error) { setMessage(messageOf(error)); }
      }}>Move to trash</button>
      <button type="button" onClick={clearSelected}>Clear</button>
    </div>
    {open === "collection" && <CollectionDialog refs={refs} onClose={close} onDone={clearSelected} />}
    {open === "tags" && <TagsDialog refs={refs} onClose={close} onDone={changed} />}
    {open === "sounds" && <SoundDialog refs={refs} onClose={close} onDone={changed} />}
    {open === "rights" && <RightsDialog refs={refs} onClose={close} onDone={changed} />}
  </>;
}
