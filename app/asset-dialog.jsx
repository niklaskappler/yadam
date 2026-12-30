"use client";

import { useEffect, useState } from "react";
import { displayName, post, request, sizeLabel } from "./api";
import { Dialog } from "./dialog";
import { SourceFacts } from "./rights";
import { useWorkspace } from "./workspace-state";

const readable = new Set(["txt", "md", "csv", "html", "htm", "css", "js", "ts", "theme", "liquid", "json", "yml", "py", "sh", "cube", "lrtemplate", "webloc", ""]);

export function TagEditor({ item, onSaved }) {
  const [message, setMessage] = useState("");
  return <form className="form tag-editor" onSubmit={async (event) => {
    event.preventDefault();
    const { tags } = Object.fromEntries(new FormData(event.currentTarget));
    try {
      await request("assets/" + item.id, post({ tags: tags.split(",") }));
      setMessage("Saved.");
      onSaved();
    } catch (error) { setMessage(error.message); }
  }}>
    <label>Tags<input name="tags" defaultValue={item.tags.join(", ")} placeholder="Separate with commas" onChange={() => setMessage("")} /></label>
    <div className="form-end"><p role="status">{message}</p><button className="button">Save tags</button></div>
  </form>;
}

function TextPreview({ item }) {
  const [text, setText] = useState("Loading…");
  useEffect(() => {
    const abort = new AbortController();
    fetch("/api/download/" + item.id, { signal: abort.signal }).then(async (response) => {
      if (!response.ok) throw new Error("This file could not be opened.");
      setText(await response.text() || "This file is empty.");
    }).catch((error) => { if (!abort.signal.aborted) setText(error.message); });
    return () => abort.abort();
  }, [item.id]);
  return <pre tabIndex={0}>{text}</pre>;
}

function Stage({ item }) {
  const url = "/api/preview/" + item.id;
  if (item.locked) return <p>This file is encrypted. Open the original archive to use it.</p>;
  if (item.preview === "image") return <img key={item.id} src={url} alt={item.name} />;
  if (item.preview === "video") return <video key={item.id} src={url} controls />;
  if (item.preview === "audio") return <audio key={item.id} src={url} controls />;
  if (readable.has(item.ext) && item.size < 512 * 1024) return <TextPreview item={item} />;
  if (item.companion) return <img key={item.id} src={"/api/preview/" + item.companion} alt={`Companion preview of ${item.name}`} />;
  return <p>No browser preview for {item.ext ? item.ext.toUpperCase() : "this"} files</p>;
}

export function AssetDialog({ item, onClose, onMove }) {
  const { revision, refresh } = useWorkspace();
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    request("assets/" + item.id).then((result) => { if (active) setDetail(result); })
      .catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [item.id, revision]);
  useEffect(() => {
    function move(event) {
      const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
      if (step && !event.target.closest("input, textarea, video, audio, pre") && document.querySelectorAll("dialog[open]").length === 1) onMove(step);
    }
    document.addEventListener("keydown", move);
    return () => document.removeEventListener("keydown", move);
  }, [onMove]);

  const current = detail?.id === item.id ? detail : null;
  return <Dialog title={displayName(item)} onClose={onClose} className="asset-dialog">
    <div className="asset-layout">
      <div className={`asset-stage asset-${item.preview || "file"}`}>{current && <Stage item={current} />}
        <div className="asset-steps"><button type="button" aria-label="Previous asset" onClick={() => onMove(-1)}>←</button>
          <button type="button" aria-label="Next asset" onClick={() => onMove(1)}>→</button></div></div>
      <aside>
        <p>{item.ext.toUpperCase() || item.group}, {sizeLabel(item.size)}</p>
        {error && <p role="status">{error}</p>}
        {current && <>
          <div className="button-row">
            {!item.locked && <a className="button solid" href={"/api/download/" + item.id}>Download</a>}
            {item.preview === "pdf" && <a className="button" href={"/api/preview/" + item.id} target="_blank" rel="noopener noreferrer">Open PDF</a>}
            {item.ext === "webloc" && current.source.url && <a className="button" href={current.source.url} target="_blank" rel="noopener noreferrer">Open link</a>}
          </div>
          <SourceFacts source={current.source} folder={current.folder} path={current.archivePath} collections={current.collections} onSaved={refresh} />
          <TagEditor key={current.id} item={current} onSaved={refresh} />
        </>}
      </aside>
    </div>
  </Dialog>;
}
