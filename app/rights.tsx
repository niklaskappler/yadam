"use client";

import Link from "next/link";
import { type SubmitEvent, useRef, useState } from "react";
import { browseUrl, formFields, isExpired, messageOf, post, request, sizeLabel, sourcePath, usages } from "./api";
import { Dialog } from "./dialog";
import type { AssetDetail, Rights, Source, Upload } from "./types";

export function RightsLabel({ usage = "", expires, license }: Pick<Rights, "usage" | "expires" | "license">) {
  const expired = isExpired(expires);
  return <span className={`rights-label rights-${expired ? "blocked" : usage || "none"}`}>
    {expired ? "License expired" : usages[usage]}{license && !expired ? `, ${license}` : ""}
  </span>;
}

export function SourceFacts({ source, folder, path, collections = [], onSaved }: {
  source: Source;
  folder?: string;
  path?: string;
  collections?: AssetDetail["collections"];
  onSaved?: () => void;
}) {
  const [editing, setEditing] = useState(false);
  return <>
    <dl className="facts">
      <div><dt>Source</dt><dd><Link href={browseUrl({ source: source.id })}>{source.name}</Link></dd></div>
      {folder && <div><dt>Folder</dt><dd>{folder}</dd></div>}
      <div><dt>Rights</dt><dd>
        <RightsLabel {...source.rights} />
        {!source.rights.usage && source.detected.license && <small>{source.detected.license} found in {source.detected.file}</small>}
      </dd></div>
      {source.rights.holder && <div><dt>Rights holder</dt><dd>{source.rights.holder}</dd></div>}
      {source.usedIn.length > 0 && <div><dt>Used in</dt><dd><UsedIn entries={source.usedIn} /></dd></div>}
      {collections.length > 0 && <div><dt>Collections</dt><dd>{collections.map((entry) =>
        <Link key={entry.id} href={browseUrl({ collection: entry.id })}>{entry.name}</Link>)}</dd></div>}
      {path && <div><dt>On disk</dt><dd className="path">{path}</dd></div>}
    </dl>
    <button type="button" className="button" onClick={() => setEditing(true)}>Edit source and rights</button>
    {editing && <SourceDialog source={source} onClose={() => setEditing(false)} onSaved={onSaved} />}
  </>;
}

export function UsedIn({ entries }: { entries: string[] }) {
  return entries.map((entry) => /^https?:\/\//.test(entry)
    ? <a key={entry} href={entry} target="_blank" rel="noopener noreferrer">{entry}</a> : <span key={entry}>{entry}</span>);
}

export function SourceDialog({ source, onClose, onSaved }: { source: Source; onClose: () => void; onSaved?: () => void }) {
  const [license, setLicense] = useState(source.rights.license ?? "");
  const [documents, setDocuments] = useState(source.documents);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const lines = (value: string, separator: string) => value.split(separator).map((entry) => entry.trim()).filter(Boolean);

  async function attach(chosen: File) {
    setBusy(true);
    setMessage(`Adding ${chosen.name}…`);
    try {
      const query = new URLSearchParams({ path: `Rights/${source.name.replaceAll("/", " - ")}/${chosen.name}`, keep: "1" });
      const { id } = await request<Upload>("upload?" + query, { method: "PUT", body: chosen });
      setDocuments((current) => [...current.filter((entry) => entry.id !== id), { id, name: chosen.name }]);
      setMessage("Document added. Save to link it to this source.");
    } catch (error) { setMessage(messageOf(error)); }
    setBusy(false);
  }

  async function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = formFields(event.currentTarget);
    setBusy(true);
    try {
      await request(sourcePath(source.id), post({
        name: form.name, url: form.url, notes: form.notes, tags: lines(form.tags, ","), usedIn: lines(form.usedIn, "\n"),
        documents: documents.map((entry) => entry.id),
        rights: { usage: form.usage, license, holder: form.holder, url: form.licenseUrl, expires: form.expires },
      }));
      onSaved?.();
      onClose();
    } catch (error) { setMessage(messageOf(error)); setBusy(false); }
  }

  return <Dialog title="Source and rights" onClose={onClose}>
    <form className="form" onSubmit={save}>
      <label>Name<input name="name" required defaultValue={source.name} />
        <small>Slashes create folders, for example owner/repository.</small></label>
      <label>Downloaded from<input name="url" type="url" placeholder="https://" defaultValue={source.url} /></label>
      <fieldset>
        <legend>Usage</legend>
        <div className="choices">{Object.entries(usages).map(([value, label]) => <label key={value}>
          <input type="radio" name="usage" value={value} defaultChecked={(source.rights.usage ?? "") === value} /><span>{label}</span>
        </label>)}</div>
      </fieldset>
      <label>License<input value={license} onChange={(event) => setLicense(event.target.value)} placeholder="CC BY 4.0, desktop license…" /></label>
      {source.detected.license && source.detected.license !== license && <p className="hint">
        {source.detected.file} mentions {source.detected.license}.{" "}
        <button type="button" className="text-button" onClick={() => setLicense(source.detected.license ?? "")}>Use this license</button>
      </p>}
      <div className="form-pair">
        <label>Rights holder<input name="holder" defaultValue={source.rights.holder} /></label>
        <label>Expires<input name="expires" type="date" defaultValue={source.rights.expires} /></label>
      </div>
      <label>License link<input name="licenseUrl" type="url" placeholder="https://" defaultValue={source.rights.url} /></label>
      <fieldset>
        <legend>License files and receipts</legend>
        <ul className="documents">
          {source.bundled.map((entry) => <li key={entry.id}>
            {entry.locked ? entry.name : <a href={"/api/download/" + entry.id}>{entry.name}</a>}<small>In the original</small></li>)}
          {documents.map((entry) => <li key={entry.id}><a href={"/api/download/" + entry.id}>{entry.name}</a>
            <button type="button" className="text-button" onClick={() => setDocuments(documents.filter(({ id }) => id !== entry.id))}>Unlink</button></li>)}
        </ul>
        <button type="button" className="button" disabled={busy} onClick={() => file.current!.click()}>Attach file</button>
        <input ref={file} type="file" hidden onChange={(event) => {
          const chosen = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (chosen) attach(chosen);
        }} />
      </fieldset>
      <label>Used in<textarea name="usedIn" rows={3} placeholder="One project or link per line" defaultValue={source.usedIn.join("\n")} /></label>
      <label>Tags<input name="tags" placeholder="Separate with commas" defaultValue={source.tags.join(", ")} /></label>
      <label>Notes<textarea name="notes" rows={3} defaultValue={source.notes} /></label>
      {source.original && <p className="hint">Original {source.original.name}, {sizeLabel(source.original.size)}, stays unchanged.</p>}
      <div className="form-end"><p role="status">{message}</p><button className="button solid" disabled={busy}>Save</button></div>
    </form>
  </Dialog>;
}
