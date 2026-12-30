"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { browseUrl, countLabel, post, request } from "./api";
import { Dialog } from "./dialog";
import { useWorkspace } from "./workspace-state";

const shownDuplicates = 100;

function selectedFiles(files) {
  return [...files].map((file) => ({ file, path: file.webkitRelativePath || file.name }));
}

async function droppedFiles(transfer) {
  const entries = [...transfer.items]
    .map((item) => item.webkitGetAsEntry?.()).filter(Boolean);
  if (!entries.length) return selectedFiles(transfer.files);
  const files = [];
  async function visit(entry) {
    if (entry.isFile) {
      const file = await new Promise((resolve, reject) => entry.file(resolve, reject));
      files.push({ file, path: entry.fullPath.replace(/^\//, "") });
    } else if (entry.isDirectory) {
      const reader = entry.createReader();
      while (true) {
        const batch = await new Promise((resolve, reject) => reader.readEntries(resolve, reject));
        if (!batch.length) break;
        for (const child of batch) await visit(child);
      }
    }
  }
  for (const entry of entries) await visit(entry);
  return files;
}

export function ImportDialog({ transfer, onClose }) {
  const { refresh } = useWorkspace();
  const [status, setStatus] = useState("");
  const [added, setAdded] = useState("");
  const [duplicates, setDuplicates] = useState([]);
  const [copies, setCopies] = useState(0);
  const [inbox, setInbox] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const files = useRef(null);
  const folder = useRef(null);
  const started = useRef(false);

  async function run(action) {
    setBusy(true);
    setAdded("");
    setDuplicates([]);
    setCopies(0);
    try { setStatus(await action()); } catch (error) { setStatus(error.message || "The import failed."); }
    setBusy(false);
    refresh();
    // A new archive can turn a folder that was already in the library into a copy.
    request("duplicates").then((groups) => setCopies(groups.reduce((sum, { count }) => sum + count, 0))).catch(() => {});
  }

  const upload = (reading) => run(async () => {
    // Archives go first, so files unpacked next to them are recognized. Documents need the other files to be known.
    const isArchive = ({ path }) => /\.(zip|rar|7z)$/i.test(path);
    const order = (entry) => isArchive(entry) ? 0 : /\.(pdf|txt|md|rtf|docx?|pages|csv)$/i.test(entry.path) ? 2 : 1;
    const chosen = (await reading).sort((left, right) => order(left) - order(right));
    const matches = [];
    const counts = { added: 0, existing: 0 };
    const failed = [];
    let archive = "";
    for (const [index, { file, path }] of chosen.entries()) {
      setStatus(`Adding ${index + 1} of ${chosen.length}: ${path}`);
      try {
        const result = await request("upload?" + new URLSearchParams({ path }), { method: "PUT", body: file });
        counts[result.added ? "added" : "existing"]++;
        if (result.match) matches.push({ path, match: result.match });
        if (isArchive({ path })) archive = result.id;
      } catch (error) { failed.push(`${path}: ${error.message}`); }
    }
    if (chosen.length === 1) setAdded(archive);
    setDuplicates(matches);
    return summary(counts.added, counts.existing, failed);
  });

  const scan = () => run(async () => {
    setStatus("Reading the input folder…");
    let progress = await request("inbox", post());
    while (progress.running) {
      await new Promise((resolve) => setTimeout(resolve, 600));
      progress = await request("inbox");
    }
    setDuplicates(progress.duplicates ?? []);
    return summary(progress.added, progress.skipped, progress.errors);
  });

  useEffect(() => {
    request("inbox").then(({ path }) => setInbox(path)).catch((error) => setStatus(error.message));
    if (transfer && !started.current) {
      started.current = true;
      upload(droppedFiles(transfer));
    }
    // The dropped files are read once, when the dialog opens.
  }, []);

  return <Dialog title="Add assets" onClose={onClose}>
    <div className={"drop-zone" + (dragging ? " dragging" : "")}
      onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        if (!busy) upload(droppedFiles(event.dataTransfer));
      }}>
      <p>Drop archives, files or folders here</p>
      <div className="button-row">
        <button type="button" className="button solid" disabled={busy} onClick={() => files.current.click()}>Choose files</button>
        <button type="button" className="button" disabled={busy} onClick={() => folder.current.click()}>Choose folder</button>
      </div>
      <input ref={files} type="file" multiple hidden
        onChange={(event) => { upload(selectedFiles(event.currentTarget.files)); event.currentTarget.value = ""; }} />
      <input ref={(input) => { folder.current = input; input?.setAttribute("webkitdirectory", ""); }} type="file" hidden
        onChange={(event) => { upload(selectedFiles(event.currentTarget.files)); event.currentTarget.value = ""; }} />
    </div>
    <p className="import-status" role="status">{status}{" "}
      {added && <Link href={browseUrl({ source: added })} onClick={onClose}>Open source</Link>}</p>
    {duplicates.length > 0 && <details className="duplicates" open={duplicates.length <= 5}>
      <summary>{duplicates.length === 1 ? "1 duplicate" : `${duplicates.length} duplicates`} not stored again</summary>
      <ul>{duplicates.slice(0, shownDuplicates).map(({ path, match }) => <li key={path}><span>{path}</span>
        <Link href={browseUrl({ source: match.source, folder: match.folder })} onClick={onClose}>
          {[match.name, match.folder, path.split("/").at(-1) === match.file ? "" : match.file].filter(Boolean).join(" / ")}</Link></li>)}</ul>
      {duplicates.length > shownDuplicates && <p className="hint">and {duplicates.length - shownDuplicates} more</p>}
    </details>}
    {copies > 0 && <p className="import-status">{countLabel("Files", copies)} in the library {copies === 1 ? "is" : "are"} also inside an archive.{" "}
      <Link href="/duplicates" onClick={onClose}>Review duplicates</Link></p>}
    <p className="hint">ZIP, RAR and 7z archives are kept as read-only originals. Their contents are extracted into folders by type and source.</p>
    <div className="import-option"><div><h3>Input folder</h3><p className="path">{inbox}</p></div>
      <button type="button" className="button" disabled={busy} onClick={scan}>Import</button></div>
    <details className="link-option">
      <summary>Add a link to Figma or another design file</summary>
      <form className="form" onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const fields = Object.fromEntries(new FormData(form));
        run(async () => { await request("links", post(fields)); form.reset(); return "Link added."; });
      }}>
        <label>Title<input name="title" required maxLength={180} /></label>
        <label>URL<input name="url" type="url" required placeholder="https://" /></label>
        <div className="form-end"><span /><button className="button" disabled={busy}>Add link</button></div>
      </form>
    </details>
  </Dialog>;
}

function summary(added, existing, failed) {
  return [`${added} added`, ...(existing ? [`${existing} already in the library`] : []), ...failed].join(". ") + ".";
}
