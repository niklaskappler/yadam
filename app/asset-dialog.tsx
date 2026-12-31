"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { browseUrl, countLabel, dateLabel, displayName, formFields, messageOf, post, request, sizeLabel } from "./api";
import { FavoriteButton } from "./collections";
import { Dialog } from "./dialog";
import { dimensions } from "./model-parts";
import { ModelViewer } from "./model-viewer";
import { SourceFacts } from "./rights";
import { soundUrl } from "./sound-labels";
import { colorLabel, Swatch } from "./swatch";
import type { AssetDetail, Color, FileItem, ModelFacts, PhotoDetails, Version } from "./types";
import { useWorkspace } from "./workspace-state";
import { ZoomImage } from "./zoom-image";

const readable = new Set(["txt", "md", "csv", "html", "htm", "css", "js", "ts", "theme", "liquid", "json", "yml", "py", "sh", "cube", "lrtemplate", "webloc", ""]);

export function TagEditor({ item, onSaved }: { item: Pick<AssetDetail, "id" | "tags">; onSaved: () => void }) {
  const [message, setMessage] = useState("");
  return <form className="form tag-editor" onSubmit={async (event) => {
    event.preventDefault();
    const { tags } = formFields(event.currentTarget);
    try {
      await request("assets/" + item.id, post({ tags: tags.split(",") }));
      setMessage("Saved.");
      onSaved();
    } catch (error) { setMessage(messageOf(error)); }
  }}>
    <label>Tags<input name="tags" defaultValue={item.tags.join(", ")} placeholder="Separate with commas" onChange={() => setMessage("")} /></label>
    <div className="form-end"><p role="status">{message}</p><button className="button">Save tags</button></div>
  </form>;
}

function TextPreview({ item }: { item: AssetDetail }) {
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

function Pages({ item, count }: { item: AssetDetail; count: number }) {
  const [page, setPage] = useState(1);
  return <>
    <ZoomImage key={page} src={`/api/preview/${item.id}?page=${page}`} alt={`${item.name}, page ${page}`} enlarge={false} />
    <div className="asset-pages" role="group" aria-label="Pages">{Array.from({ length: count }, (_, index) => index + 1).map((number) =>
      <button key={number} type="button" aria-label={`Page ${number}`} aria-pressed={number === page} onClick={() => setPage(number)}>
        <img src={`/api/preview/${item.id}?page=${number}`} alt="" loading="lazy" /></button>)}</div>
  </>;
}

function Stage({ item }: { item: AssetDetail }) {
  const url = "/api/preview/" + item.id;
  if (item.locked) return <p>This file is encrypted. Open the original archive to use it.</p>;
  if (item.pages) return <Pages key={item.id} item={item} count={item.pages} />;
  if (item.preview === "image") return <ZoomImage key={item.id} src={url} alt={item.name} enlarge={!["Design", "Add-ons"].includes(item.group)} vector={item.ext === "svg"} />;
  if (item.preview === "model") return <ModelViewer key={item.id} id={item.id} name={item.name} />;
  if (item.preview === "video") return <video key={item.id} src={url} controls />;
  if (item.preview === "audio") return <p><Link href={soundUrl(item.id)}>Open this sound</Link></p>;
  if (readable.has(item.ext) && item.size < 512 * 1024) return <TextPreview item={item} />;
  if (item.companion?.preview === "video") return <video key={item.id} src={"/api/preview/" + item.companion.id} controls aria-label={`Preview of ${item.name}`} />;
  if (item.companion) return <ZoomImage key={item.id} src={"/api/preview/" + item.companion.id} alt={`Companion preview of ${item.name}`} />;
  if (item.group === "Design") return <p>This file has no preview inside. Download it to open it in its app.</p>;
  if (item.group === "3D") return <p>Browsers cannot show {item.ext.toUpperCase()} files. Add an export as GLB or FBX to see the model here.</p>;
  return <p>No browser preview for {item.ext ? item.ext.toUpperCase() : "this"} files</p>;
}

export function Versions({ detail, onOpen, onSaved }: { detail: AssetDetail; onOpen: (version: Version) => void; onSaved: () => void }) {
  const [message, setMessage] = useState("");
  return <section className="versions"><h3>{countLabel("Versions", detail.versions.length)}</h3>
    <ul className="pick-list">{detail.versions.map((version) => <li key={version.id}>
      <button type="button" aria-current={version.id === detail.id ? "true" : undefined} onClick={() => onOpen(version)}><span>{version.name}</span><small>{dateLabel(version.added)}</small></button></li>)}</ul>
    <button type="button" className="text-button" onClick={async () => {
      try { await request("versions/separate", post({ items: [detail.id] })); onSaved(); } catch (error) { setMessage(messageOf(error)); }
    }}>These are not versions</button><p role="status">{message}</p></section>;
}

function Colors({ detail }: { detail: AssetDetail }) {
  const found = (Object.entries(detail.colors) as [Color, number][]).sort(([, left], [, right]) => right - left);
  return <dl className="facts"><div><dt>Colors</dt><dd className="color-links">{found.map(([color]) =>
    <Link key={color} href={browseUrl({ group: detail.group, color })}><Swatch color={color} />{colorLabel(color)}</Link>)}</dd></div>
    <div><dt>Looks like</dt><dd><Link href={browseUrl({ similar: detail.id })}>Show similar pictures</Link></dd></div></dl>;
}

function ModelNumbers({ model, ext }: { model: ModelFacts; ext: string }) {
  const facts = { Size: dimensions(model.size, ext), Triangles: model.triangles.toLocaleString("en"), Vertices: model.vertices.toLocaleString("en"),
    Materials: model.materials, Animations: model.animations };
  return <dl className="facts">{Object.entries(facts).map(([label, value]) => Boolean(value) && <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
}

function PhotoFacts({ photo }: { photo: PhotoDetails }) {
  const facts = { Size: photo.width && photo.height && `${photo.width} × ${photo.height} pixels`, Camera: photo.camera, Lens: photo.lens, Settings: photo.settings,
    Taken: photo.taken && dateLabel(photo.taken), Keywords: photo.keywords?.join(", ") };
  if (!Object.values(facts).some(Boolean)) return null;
  return <dl className="facts">{Object.entries(facts).map(([label, value]) => value && <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
}

export function AssetDialog({ item: listed, onClose, onMove }: { item: FileItem; onClose: () => void; onMove: (step: number) => void }) {
  const { revision, refresh, moveToTrash } = useWorkspace();
  const [version, setVersion] = useState<{ of: string; file: Version } | null>(null);
  // Another asset starts with its newest version again.
  const item = version?.of === listed.id ? version.file : listed;
  const [detail, setDetail] = useState<AssetDetail | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    request<AssetDetail>("assets/" + item.id).then((result) => { if (active) setDetail(result); })
      .catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [item.id, revision]);
  useEffect(() => {
    function move(event: KeyboardEvent) {
      const step = event.key === "ArrowLeft" ? -1 : event.key === "ArrowRight" ? 1 : 0;
      if (step && !(event.target instanceof Element && event.target.closest("input, textarea, video, audio, pre")) && document.querySelectorAll("dialog[open]").length === 1) onMove(step);
    }
    document.addEventListener("keydown", move);
    return () => document.removeEventListener("keydown", move);
  }, [onMove]);

  const current = detail?.id === item.id ? detail : null;
  return <Dialog title={displayName(item)} onClose={onClose} className="asset-dialog">
    <div className="asset-layout">
      <div className={`asset-stage asset-${item.group === "Design" ? "design" : item.preview || "file"}`}>{current && <Stage item={current} />}
        <div className="asset-steps"><button type="button" aria-label="Previous asset" onClick={() => onMove(-1)}>←</button>
          <button type="button" aria-label="Next asset" onClick={() => onMove(1)}>→</button></div></div>
      <aside>
        <p>{item.ext.toUpperCase() || item.group}, {sizeLabel(item.size)}</p>
        {error && <p role="status">{error}</p>}
        {current && <>
          <div className="button-row">
            <FavoriteButton item={{ id: item.id }} name={item.name} />
            {!item.locked && <a className="button solid" href={"/api/download/" + item.id}>Download</a>}
            {item.preview === "pdf" && <a className="button" href={"/api/preview/" + item.id} target="_blank" rel="noopener noreferrer">Open PDF</a>}
            {item.pdf && <a className="button" href={`/api/preview/${item.id}?as=pdf`} target="_blank" rel="noopener noreferrer">Open as PDF</a>}
            {item.ext === "webloc" && current.source.url && <a className="button" href={current.source.url} target="_blank" rel="noopener noreferrer">Open link</a>}
            <button type="button" className="button" onClick={async () => {
              try { if ((await moveToTrash([item.id])).items.length) onClose(); } catch (failure) { setError(messageOf(failure)); }
            }}>Move to trash</button>
          </div>
          {current.model && <ModelNumbers model={current.model} ext={current.ext} />}
          {current.photo && <PhotoFacts photo={current.photo} />}
          {Object.keys(current.colors).length > 0 && <Colors detail={current} />}
          {current.versions.length > 0 && <Versions detail={current} onOpen={(file) => setVersion({ of: listed.id, file })} onSaved={refresh} />}
          <SourceFacts source={current.source} folder={current.folder} path={current.archivePath} collections={current.collections} onSaved={refresh} />
          <TagEditor key={current.id} item={current} onSaved={refresh} />
        </>}
      </aside>
    </div>
  </Dialog>;
}
