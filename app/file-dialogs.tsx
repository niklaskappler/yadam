"use client";

import { useState } from "react";
import { formFields } from "./api";
import { Dialog } from "./dialog";
import { FolderTree } from "./folder-tree";

interface Answer {
  /** Answers with what went wrong, if something did. */
  onSubmit: (value: string) => Promise<string>;
  onClose: () => void;
}

export function NameDialog({ title, action, name = "", onSubmit, onClose }: Answer & { title: string; action: string; name?: string }) {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  return <Dialog title={title} onClose={onClose}>
    <form className="form" onSubmit={async (event) => {
      event.preventDefault();
      setBusy(true);
      setMessage(await onSubmit(formFields(event.currentTarget).name));
      setBusy(false);
    }}>
      <label>Name<input name="name" required maxLength={120} defaultValue={name} data-focus autoComplete="off" onChange={() => setMessage("")}
        // The ending of a file stays, so only the part before it is marked.
        onFocus={({ currentTarget: field }) => field.setSelectionRange(0, name.lastIndexOf(".") > 0 ? name.lastIndexOf(".") : name.length)} /></label>
      <div className="form-end"><p role="status">{message}</p><button className="button solid" disabled={busy}>{action}</button></div>
    </form>
  </Dialog>;
}

export function TargetDialog({ title, action, start, onSubmit, onClose }: Answer & { title: string; action: string; start: string }) {
  const [target, setTarget] = useState(start);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  return <Dialog title={title} onClose={onClose}>
    <div className="choose-folder"><FolderTree current={target} onChoose={(path) => { setTarget(path); setMessage(""); }} /></div>
    <div className="form-end"><p role="status">{message || target.replaceAll("/", " / ")}</p>
      <button type="button" className="button solid" disabled={busy || !target} onClick={async () => {
        setBusy(true);
        setMessage(await onSubmit(target));
        setBusy(false);
      }}>{action}</button></div>
  </Dialog>;
}
