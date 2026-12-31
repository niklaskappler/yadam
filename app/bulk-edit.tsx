"use client";

import { type SubmitEvent, useEffect, useState } from "react";
import { countLabel, formFields, messageOf, post, request, usages } from "./api";
import { Dialog } from "./dialog";
import type { Selection } from "./types";

interface BulkProps {
  refs: string[];
  onClose: () => void;
  onDone: () => void;
}

function useSelection(refs: string[]) {
  const [selection, setSelection] = useState<Selection | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    request<Selection>("selection", post({ items: refs })).then((result) => { if (active) setSelection(result); })
      .catch((error) => { if (active) setMessage(messageOf(error)); });
    return () => { active = false; };
  // The selection cannot change while the dialog is open.
  }, []);
  async function change(fields: object, done: () => void) {
    setBusy(true);
    try { await request("selection/change", post({ items: refs, ...fields })); done(); } catch (error) { setMessage(messageOf(error)); setBusy(false); }
  }
  return { selection, message, busy, change };
}

export function TagsDialog({ refs, onClose, onDone }: BulkProps) {
  const { selection, message, busy, change } = useSelection(refs);
  const save = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    change({ addTags: String(form.get("add")).split(","), removeTags: form.getAll("remove") }, onDone);
  };
  return <Dialog title={selection ? `Tag ${countLabel("Files", selection.files)}` : "Tag files"} onClose={onClose}>
    <form className="form" onSubmit={save}>
      <label>Add tags<input name="add" placeholder="Separate with commas" data-focus /></label>
      {selection && Object.keys(selection.tags).length > 0 && <fieldset><legend>Remove tags</legend>
        <div className="choices">{Object.entries(selection.tags).map(([tag, count]) => <label key={tag}>
          <input type="checkbox" name="remove" value={tag} /><span>{tag} {count}</span></label>)}</div></fieldset>}
      <div className="form-end"><p role="status">{message}</p><button className="button solid" disabled={busy || !selection}>Save</button></div>
    </form>
  </Dialog>;
}

const shownSources = 6;

export function RightsDialog({ refs, onClose, onDone }: BulkProps) {
  const { selection, message, busy, change } = useSelection(refs);
  const sources = selection?.sources ?? [];
  const save = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    change({ rights: formFields(event.currentTarget) }, onDone);
  };
  return <Dialog title="Set rights" onClose={onClose}>
    <form className="form" onSubmit={save}>
      {selection && <p>Rights belong to a source. This changes every file of {sources.slice(0, shownSources).map(({ name }) => name).join(", ")}
        {sources.length > shownSources && ` and ${sources.length - shownSources} more`}.</p>}
      <fieldset><legend>Usage</legend><div className="choices">{Object.entries({ ...usages, "": "Keep as it is" }).map(([value, label]) => <label key={value}>
        <input type="radio" name="usage" value={value} defaultChecked={!value} /><span>{label}</span></label>)}</div></fieldset>
      <label>License<input name="license" placeholder="CC BY 4.0, desktop license…" /></label>
      <div className="form-pair"><label>Rights holder<input name="holder" /></label><label>Expires<input name="expires" type="date" /></label></div>
      <p className="hint">Fields that you leave empty stay as they are.</p>
      <div className="form-end"><p role="status">{message}</p><button className="button solid" disabled={busy || !selection}>Save</button></div>
    </form>
  </Dialog>;
}
