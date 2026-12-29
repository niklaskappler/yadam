"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { browseUrl, post, request, selectionRef } from "./api";
import { Dialog } from "./dialog";
import { useWorkspace } from "./workspace-state";

export function SelectButton({ item, name }) {
  const { selected, toggleSelected } = useWorkspace();
  const ref = selectionRef(item);
  const active = selected.has(ref);
  return <button type="button" className="select-button" aria-pressed={active} aria-label={`Select ${name}`}
    onClick={() => toggleSelected(ref)}>{active ? "✓" : "+"}</button>;
}

export function CollectionDialog({ refs, onClose, onDone }) {
  const { overview, refresh } = useWorkspace();
  const router = useRouter();
  const [message, setMessage] = useState("");

  async function run(action) {
    try {
      const id = await action();
      refresh();
      onDone?.();
      onClose();
      if (!refs.length) router.push(browseUrl({ collection: id }));
    } catch (error) { setMessage(error.message); }
  }

  return <Dialog title={refs.length ? "Add to collection" : "New collection"} onClose={onClose}>
    {refs.length > 0 && overview.collections.length > 0 && <ul className="pick-list">
      {overview.collections.map((entry) => <li key={entry.id}>
        <button type="button" onClick={() => run(() => request("collections/" + entry.id, post({ add: refs })))}>
          <span>{entry.name}</span><small>{entry.count}</small></button></li>)}
    </ul>}
    <form className="form" onSubmit={(event) => {
      event.preventDefault();
      const { name } = Object.fromEntries(new FormData(event.currentTarget));
      run(async () => (await request("collections", post({ name, add: refs }))).id);
    }}>
      <label>{refs.length ? "New collection" : "Name"}<input name="name" required maxLength={120} /></label>
      <div className="form-end"><p role="status">{message}</p><button className="button solid">Create</button></div>
    </form>
  </Dialog>;
}

export function SelectionBar({ collection, onChanged }) {
  const { selected, clearSelected, refresh } = useWorkspace();
  const [adding, setAdding] = useState(false);
  const [message, setMessage] = useState("");
  if (!selected.size) return null;
  const refs = [...selected];
  return <>
    <div className="selection-bar" role="region" aria-label="Selection">
      <span>{message || `${selected.size} selected`}</span>
      <button type="button" onClick={() => setAdding(true)}>Add to collection</button>
      {collection && <button type="button" onClick={async () => {
        try {
          await request("collections/" + collection, post({ remove: refs }));
          clearSelected();
          refresh();
          onChanged();
        } catch (error) { setMessage(error.message); }
      }}>Remove from collection</button>}
      <button type="button" onClick={clearSelected}>Clear</button>
    </div>
    {adding && <CollectionDialog refs={refs} onClose={() => setAdding(false)} onDone={clearSelected} />}
  </>;
}
