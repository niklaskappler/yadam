"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { icons, groups, standardCollections } from "./icons";
import { PhotoCredit } from "./photo-credit";
import { initialFilters, useWorkspace } from "./workspace-state";
import { PresetListRow, PresetListToolbar } from "./preset-list";
import { usePresetReference } from "./preset-preview";

const initialLibrary = { items: [], total: 0, matches: 0, pageSize: 48, groups: {}, collections: {}, folders: [], presetCollections: [] };
const specimenText = "The quick brown fox jumps over the lazy dog.";
const samples = { pangram: specimenText, alphabet: "ABCDEFGHIJKLMNOPQRSTUVWXYZ\nabcdefghijklmnopqrstuvwxyz",
  numbers: "0123456789  !? & @ # % / ( ) + - = € $" };

const leadingOf = (specimen) => Math.min(220, Math.max(75, Number(specimen.leading) || 118));
const trackingOf = (specimen) => Math.min(200, Math.max(-100, Number(specimen.tracking) || 0));

function specimenName(item) {
  const name = item.family?.name || item.fontFamily || item.name;
  return name.replace(/\s+(?:unlicensed\s+trial|trial|demo)$/i, "") || name;
}

function SpecimenFrame({ background, className = "", children }) {
  return <div className={`specimen-frame ${className}`}>
    {children}
    {background?.mode === "photo" && background.photo && <span className="photo-credit"><PhotoCredit photo={background.photo} /></span>}
  </div>;
}

async function request(path, options) {
  const response = await fetch("/api/" + path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request failed.");
  return data;
}

const post = (body) => ({
  method: "POST",
  ...(body && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
});

function sizeLabel(size) {
  for (const [unit, scale] of [["GB", 1024 ** 3], ["MB", 1024 ** 2], ["KB", 1024]]) {
    if (size >= scale) return (size / scale).toFixed(1) + " " + unit;
  }
  return size + " B";
}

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

function Icon({ name }) {
  return <span className="icon" aria-hidden="true">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.55"
      strokeLinecap="round" strokeLinejoin="round" dangerouslySetInnerHTML={{ __html: icons[name] || icons.Other }} />
  </span>;
}

function Navigation({ label, symbol, count, active, onClick }) {
  return <button type="button" className="nav-item" aria-current={active ? "page" : undefined} onClick={onClick}>
    <Icon name={symbol} /><span>{label}</span>{count > 0 && <small>{count}</small>}
  </button>;
}

function FolderTree({ paths, active, onSelect }) {
  const [expansion, setExpansion] = useState({});
  const children = new Map();
  for (const path of paths) {
    const parent = path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
    if (!children.has(parent)) children.set(parent, []);
    children.get(parent).push(path);
  }
  function branch(parent) {
    return <ul>{children.get(parent)?.map((path) => {
      const name = path.split("/").at(-1);
      const open = expansion[path] ?? (active === path || active.startsWith(path + "/"));
      return <li key={path}>
        <div className="folder-node">
          {children.has(path) ? <button className="folder-expand" type="button" aria-expanded={open}
            aria-label={`${open ? "Collapse" : "Expand"} ${name}`}
            onClick={() => setExpansion((current) => ({ ...current, [path]: !open }))}>{open ? "▾" : "▸"}</button> :
            <span className="folder-expand" aria-hidden="true" />}
          <Navigation label={name} symbol="Folder" active={path === active} onClick={() => {
            setExpansion((current) => ({ ...current, [path]: true }));
            onSelect(path);
          }} />
        </div>
        {open && children.has(path) && branch(path)}
      </li>;
    })}</ul>;
  }
  return <nav className="folder-tree" aria-label="Archive folders">
    <div className="side-label">Folders</div>
    <Navigation label="Archive root" symbol="Folder" active={active === "."} onClick={() => onSelect(".")} />
    {branch("")}
  </nav>;
}

function BackgroundControl({ name, mode, pending, onCycle }) {
  const label = { white: "White", black: "Black", photo: "Photo" }[mode];
  return <button className="quiet background-cycle" type="button" onClick={onCycle} aria-busy={pending}
    aria-label={`Cycle background for ${name}. Current: ${label}.`} title="Cycle White, Black, and Photo">
    <span className={`background-swatch background-swatch-${mode}`} aria-hidden="true" />
    <span>{label}</span><span className="cycle-arrow" aria-hidden="true">{pending ? "…" : "↻"}</span>
  </button>;
}

function FontRow({ item }) {
  const { backgroundFor, cycleBackground, specimenFor, updateFamilySpecimen } = useWorkspace();
  const key = item.family?.key ?? item.fontKey;
  const name = item.family?.name || item.name;
  const background = backgroundFor(key);
  const href = "/fonts/" + encodeURIComponent(key) + (item.family ? "" : "?style=" + encodeURIComponent(item.id));
  return <li className="font-row">
    <SpecimenFrame background={item.preview === "font" ? background : null}>
      <Preview item={item} specimen={specimenFor(key)} background={background} row
        editText={(text) => updateFamilySpecimen(key, { text })} />
    </SpecimenFrame>
    <div className="font-row-rail">
      <div className="font-row-label">
        <Link href={href} className="font-family-link" aria-label={`Open ${name}`}>{name} <span aria-hidden="true">↗</span></Link>
        <small>{item.family ? `${item.family.variants.length} ${item.family.variants.length === 1 ? "file" : "files"}` : item.ext.toUpperCase()}</small>
      </div>
      <BackgroundControl name={name} mode={background.mode} pending={background.pending} onCycle={() => cycleBackground(key)} />
    </div>
  </li>;
}

function AssetRows({ items, open, presetReference, comparePresets = false }) {
  return <div className="asset-list">
    {!comparePresets && !items.every((item) => item.group === "Fonts") && <div className="file-list-heading file-columns" aria-hidden="true">
      <span>Name</span><span>Folder or pack</span><span>Type</span><span>Size</span><span />
    </div>}
    <ul className="asset-rows">
      {items.map((item) => {
        if (item.group === "Fonts" && item.fontKey) return <FontRow key={item.id} item={item} />;
        const source = item.pack || (item.location === "/" ? "Archive root" : item.location);
        const xmp = item.ext === "xmp" && !item.locked;
        if (comparePresets && xmp) return <PresetListRow key={item.id} asset={item} reference={presetReference} />;
        const FileRow = xmp ? Link : "button";
        const action = xmp ? { href: "/presets/" + encodeURIComponent(item.id), prefetch: false } :
          { type: "button", onClick: () => open(item.id) };
        return <li key={item.id} className="file-row">
          <FileRow {...action} className="asset-open file-columns" aria-label={`Open ${item.name}`}>
            <span className="file-row-name">
              {item.preview === "image" ? <Preview item={item} /> : <Icon name={item.group} />}
              <strong title={item.name}>{item.name}</strong>
            </span>
            <span className="file-location" title={source}>{source}</span>
            <span className="file-format">{item.ext.toUpperCase() || item.group}</span>
            <span className="file-size">{sizeLabel(item.size)}</span>
            <span className="row-arrow" aria-hidden="true">›</span>
          </FileRow>
        </li>;
      })}
    </ul>
  </div>;
}

function PresetResults({ items, open, empty }) {
  const photo = usePresetReference(640);
  const comparePresets = items.some((item) => item.ext === "xmp" && !item.locked);
  if (!items.length) return empty;
  return <>
    {comparePresets && <PresetListToolbar {...photo} />}
    <AssetRows items={items} open={open}
      comparePresets={comparePresets} presetReference={photo.reference} />
  </>;
}

function SpecimenControls({ specimen, update, chooseImage, background, onCycle, name, dock = false, stylePicker }) {
  const imageInput = useRef(null);
  const preset = specimen.text === null ? "" : Object.keys(samples).find((key) => samples[key] === specimen.text) || "custom";
  return <section className={`specimen-controls${dock ? " specimen-dock" : ""}`} aria-label="Font preview controls">
    {!dock && <label className="specimen-field specimen-sample">Sample text
      <textarea rows={2} placeholder={specimenText} maxLength={500}
        value={specimen.text ?? ""} onChange={(event) => update({ text: event.target.value || null })} />
    </label>}
    <div className="specimen-options">
      {stylePicker}
      <label className="specimen-field specimen-preset">Sample
        <select value={preset} onChange={(event) => update({ text: samples[event.target.value] ?? null })}>
          <option value="">Default</option>
          <option value="pangram">Pangram</option>
          <option value="alphabet">Alphabet</option>
          <option value="numbers">Numbers &amp; symbols</option>
          <option value="custom" disabled>Custom text</option>
        </select>
      </label>
      <label className="specimen-field specimen-size">
        <span>Size <span className="specimen-value">{specimen.size} px</span></span>
        <input type="range" min="14" max="180" value={specimen.size} aria-label="Font size"
          aria-valuetext={`${specimen.size} pixels`} onChange={(event) => update({ size: Number(event.target.value) })} />
      </label>
      <label className="specimen-field specimen-number">Line height
        <input type="number" min="75" max="220" step="1" value={specimen.leading}
          onChange={(event) => update({ leading: event.target.value })}
          onBlur={() => update({ leading: leadingOf(specimen) })} />
      </label>
      <label className="specimen-field specimen-number">Tracking
        <input type="number" min="-100" max="200" step="1" value={specimen.tracking}
          onChange={(event) => update({ tracking: event.target.value })}
          onBlur={() => update({ tracking: trackingOf(specimen) })} />
      </label>
      {background && <div className="specimen-field">
        <span>Background</span>
        <div className="photo-actions">
          <BackgroundControl name={name} mode={background.mode} pending={background.pending} onCycle={onCycle} />
          <button type="button" className="quiet specimen-image-button" onClick={() => imageInput.current.click()}>Use own image</button>
        </div>
        <input ref={imageInput} type="file" accept="image/*" hidden onChange={(event) => {
          const file = event.currentTarget.files[0];
          event.currentTarget.value = "";
          if (file) chooseImage(file);
        }} />
      </div>}
    </div>
    {background?.error && <p className="specimen-error" role="status">{background.error}</p>}
  </section>;
}

function FontCanvas({ specimen, background, className = "", nameWidth, onClick, children }) {
  const image = background.mode === "photo" && background.image;
  const color = background.mode === "white" ? "white" : "black";
  const style = {
    "--specimen-size": `${specimen.size}px`,
    "--specimen-leading": leadingOf(specimen) / 100,
    "--specimen-tracking": `${trackingOf(specimen) / 1000}em`,
    ...(image && { "--specimen-image": `url("${image}")` }),
    ...(nameWidth && { "--specimen-name-width": nameWidth }),
  };
  return <div className={`preview font-preview-stage specimen-${color}${image ? " has-specimen-image" : ""} ${className}`}
    style={style} onClick={onClick}>{children}</div>;
}

function SampleEditor({ text, style, label, onChange, inputRef }) {
  return <div className="specimen-editor font-specimen" style={style}>
    <span aria-hidden="true">{(text || "Type a sample") + " "}</span>
    <textarea ref={inputRef} rows={1} value={text} placeholder="Type a sample" aria-label={label}
      maxLength={500} spellCheck={false} onChange={(event) => onChange(event.target.value)} />
  </div>;
}

function Preview({ item, specimen, background, full = false, waterfall = false, row = false, sampleOnly = false, editText }) {
  const [unavailable, setUnavailable] = useState(false);
  const editor = useRef(null);
  const family = "asset-" + item.id;
  const url = "/api/preview/" + item.id;

  useEffect(() => {
    if (item.preview !== "font") return;
    let active = true;
    const face = new FontFace(family, `url(${url})`);
    document.fonts.add(face);
    face.load().catch(() => { if (active) setUnavailable(true); });
    return () => { active = false; document.fonts.delete(face); };
  }, [family, item.preview, url]);

  let content = <><Icon name={item.group} /><span className="file-kind">{item.ext.toUpperCase() || "FILE"}</span></>;
  if (item.preview === "image" && !unavailable) {
    content = <img alt={full ? item.name : ""} loading={full ? "eager" : "lazy"} src={url} onError={() => setUnavailable(true)} />;
  }
  if (item.preview === "font") {
    const text = specimen.text ?? (sampleOnly || waterfall ? specimenText : specimenName(item));
    const fitName = row && specimen.text === null;
    const sample = { fontFamily: unavailable ? undefined : `"${family}", Georgia, serif` };
    if (sampleOnly) return unavailable ? <span className="specimen-unavailable">Font preview unavailable</span> :
      <SampleEditor text={text} style={sample} label={`Edit ${item.fontStyle} sample`} onChange={editText} />;
    const sizes = [1.5, 1, .67, .42, .29].map((factor) => Math.round(specimen.size * factor));
    const classes = [full && "detail-preview", waterfall && "waterfall", !waterfall && "editable-specimen", fitName && "fit-specimen-name"];
    return <FontCanvas specimen={specimen} background={background} className={classes.filter(Boolean).join(" ")}
      nameWidth={fitName && Math.max(4, Array.from(text).length * .7)}
      onClick={waterfall ? undefined : () => editor.current?.focus()}>
      {unavailable ? <p className="specimen-unavailable">Font preview unavailable</p> : waterfall ?
        sizes.map((size) => <div key={size} className="waterfall-row">
          <SampleEditor text={text} style={{ ...sample, fontSize: `${size}px` }}
            label={`Edit ${size} pixel sample`} onChange={editText} />
          <span className="waterfall-size">{size} px</span>
        </div>) :
        <div className="specimen-text-box">
          <SampleEditor text={text} style={sample} label={row ? `Edit ${specimenName(item)} sample` : "Edit specimen text"}
            inputRef={editor} onChange={editText} />
        </div>}
    </FontCanvas>;
  }
  if (sampleOnly) return <span className="specimen-unavailable">Font preview unavailable</span>;
  if (row) return <p className="font-row-unavailable">Browser preview unavailable</p>;
  if (full && item.preview === "video") content = <video src={url} controls preload="metadata" />;
  if (full && item.preview === "audio") content = <audio src={url} controls preload="metadata" />;
  return <div className={`preview tone-${item.group.toLowerCase()}${full ? " detail-preview" : ""}`}>{content}</div>;
}

function EmptyLibrary({ filtered, onAction }) {
  return <div className="empty">
    <div className="empty-art" aria-hidden="true">
      <span className="art-sheet art-back" /><span className="art-sheet art-middle" />
      <span className="art-sheet art-front"><Icon name={filtered ? "Search" : "Archives"} /></span>
    </div>
    <h2>{filtered ? "No matching assets" : "Add your first assets"}</h2>
    <p>{filtered ? "Try a different search or clear the current filters." :
      "Upload files or import your input folder. ZIPs stay intact and their contents become searchable."}</p>
    <button className="primary" onClick={onAction}>{filtered ? "Clear filters" : "Add assets"}</button>
  </div>;
}

function AssetDetail({ item, close, onSaved, browsePack }) {
  return <>
    <div className="dialog-header">
      <div><h2 id="detail-title">{item.name}</h2><p>{item.group} · {sizeLabel(item.size)}</p></div>
      <button className="close" type="button" aria-label="Close" onClick={close}>×</button>
    </div>
    <FileDetail key={item.id} item={item} onSaved={onSaved} browsePack={browsePack} />
  </>;
}

const detailViews = ["Specimen", "Styles", "Waterfall"];

function FamilyDetail({ item, family, specimen, background, updateSpecimen, chooseImage, onCycle, onSaved, browsePack, changeVariant }) {
  const [view, setView] = useState("Specimen");
  const tabsId = useId();
  const stylePicker = <label className="specimen-field variant-picker">Font style
    <select value={item.id} onChange={(event) => changeVariant(event.target.value)}>
      {family.variants.map((variant) => <option key={variant.id} value={variant.id}>
        {variant.fontStyle} · {variant.ext.toUpperCase()} · {variant.name}{variant.pack ? ` (${variant.pack})` : ""}
      </option>)}
    </select>
  </label>;
  const floating = view === "Specimen" && item.preview === "font";
  const controls = <SpecimenControls specimen={specimen} update={updateSpecimen} chooseImage={chooseImage}
    background={background} onCycle={onCycle} name={family.name}
    dock={view === "Specimen"} stylePicker={view !== "Styles" && stylePicker} />;
  return <>
    <div className="dialog-header">
      <div><h1>{family.name}</h1><p>{family.variants.length} font files</p></div>
    </div>
    <div className="specimen-views" role="tablist" aria-label="Font preview">
      {detailViews.map((layout, index) =>
        <button type="button" role="tab" key={layout} id={`${tabsId}-tab-${layout}`}
          aria-selected={view === layout} aria-controls={`${tabsId}-panel-${layout}`}
          tabIndex={view === layout ? 0 : -1} onClick={() => setView(layout)} onKeyDown={(event) => {
            const next = {
              ArrowLeft: (index + detailViews.length - 1) % detailViews.length,
              ArrowRight: (index + 1) % detailViews.length,
              Home: 0,
              End: detailViews.length - 1,
            }[event.key];
            if (!Number.isInteger(next)) return;
            event.preventDefault();
            setView(detailViews[next]);
            event.currentTarget.parentElement.children[next].focus();
          }}>
          <Icon name={layout} />{layout}
        </button>)}
    </div>
    {detailViews.map((layout) => <div key={layout} role="tabpanel" hidden={view !== layout}
      id={`${tabsId}-panel-${layout}`} aria-labelledby={`${tabsId}-tab-${layout}`}>
      {view === layout && <>
        {layout === "Specimen" && <SpecimenFrame background={floating ? background : null}
          className={floating ? "family-preview-frame" : ""}>
          <Preview key={item.id} specimen={specimen} background={background} item={item} full
            editText={(text) => updateSpecimen({ text })} />
          {floating && <div className="family-preview-dock">{controls}</div>}
        </SpecimenFrame>}
        {!floating && <div className={`comparison-controls${layout !== "Specimen" ? " comparison-dock" : ""}`}>{controls}</div>}
        {layout === "Styles" && <SpecimenFrame background={background} className="family-style-frame">
          <FontCanvas specimen={specimen} background={background} className="family-style-canvas">
            <ul className="style-list">{family.variants.map((variant) => <li key={variant.id} className="style-preview-row">
              <button type="button" className="style-preview-name" aria-label={`Open ${variant.fontStyle} · ${variant.ext.toUpperCase()} in Specimen`}
                onClick={() => {
                  changeVariant(variant.id);
                  setView("Specimen");
                  document.getElementById(`${tabsId}-tab-Specimen`)?.focus();
                }}>
                <strong>{variant.fontStyle}</strong><small>{variant.ext.toUpperCase()}</small>
                <span className="style-preview-arrow" aria-hidden="true">↗</span>
              </button>
              <Preview specimen={specimen} item={{ ...variant, group: "Fonts" }} sampleOnly
                editText={(text) => updateSpecimen({ text })} />
            </li>)}</ul>
          </FontCanvas>
        </SpecimenFrame>}
        {layout === "Waterfall" && <SpecimenFrame background={item.preview === "font" ? background : null}>
          <Preview key={item.id} specimen={specimen} background={background} item={item} full waterfall
            editText={(text) => updateSpecimen({ text })} />
        </SpecimenFrame>}
      </>}
    </div>)}
    <FileDetail key={item.id} item={item} onSaved={onSaved} browsePack={browsePack} />
  </>;
}

function FileDetail({ item, onSaved, browsePack }) {
  const [notice, setNotice] = useState("");
  const [source, setSource] = useState(item.source);
  const isOriginal = item.id === item.root.id;
  return <>
    {item.group !== "Fonts" && <Preview item={item} full />}
    <div className="button-row detail-actions">
      {!item.locked && <a className="primary" href={"/api/download/" + item.id}>{isOriginal ? "Download original" : "Download file"}</a>}
      {!isOriginal && <a className="quiet" href={"/api/download/" + item.root.id}>Download original pack</a>}
      {item.members > 0 && <button className="quiet" onClick={() => browsePack(item.root.id)}>Browse pack</button>}
      {source && <a className="quiet" href={source} target="_blank" rel="noopener noreferrer">Open source</a>}
      {(item.preview === "pdf" || item.companion) && <a className="quiet" target="_blank" rel="noopener noreferrer"
        href={"/api/preview/" + (item.preview === "pdf" ? item.id : item.companion)}>
        {item.preview === "pdf" ? "Open PDF preview" : "Open companion preview"}
      </a>}
    </div>
    {item.warning && <p className="origin">{item.warning}</p>}
    {item.group === "Fonts" && <details className="font-file-details">
      <summary>Font file details</summary>
      <dl>
        {Object.entries({ File: item.name, Style: item.fontStyle, Format: item.ext.toUpperCase(),
          Size: sizeLabel(item.size), ...item.fontDetails }).map(([label, value]) => value &&
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
    </details>}
    {item.rightsFiles.length > 0 && <div className="rights">
      <h3>Documents in this pack</h3>
      {item.rightsFiles.map((file) => file.locked ? <span key={file.id}>{file.name} (encrypted)</span> :
        <a key={file.id} href={"/api/download/" + file.id}>{file.name}</a>)}
    </div>}
    <form className="metadata" onSubmit={async (event) => {
      event.preventDefault();
      const fields = Object.fromEntries(new FormData(event.currentTarget));
      try {
        await request("assets/" + item.id, post(fields));
        setSource(fields.source.trim());
        setNotice("Details saved.");
        onSaved();
      } catch (error) { setNotice(error.message); }
    }}>
      <h3>Provenance</h3>
      <p className="origin">{item.origins.join(" · ")}</p>
      {item.archivePaths.length > 0 && <p className="origin">Archive location: {item.archivePaths.join(" · ")}</p>}
      <label>Source URL<input name="source" type="url" defaultValue={item.source} /></label>
      <label>Collection tags (comma separated)<input name="tags" defaultValue={(isOriginal ? item.tags : item.assetTags).join(", ")} /></label>
      <label>Creator, purchase details or notes<textarea name="notes" defaultValue={item.notes} /></label>
      {item.inferred.length > 0 && <small>Suggested collections: {item.inferred.join(", ")}</small>}
      <button className="quiet">Save details</button>
      <p className="form-status" role="status">{notice}</p>
    </form>
  </>;
}

export default function LibraryPage() {
  const { filters, setFilters, specimen, updateSpecimen } = useWorkspace();
  const [data, setData] = useState(initialLibrary);
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const [status, setStatus] = useState("");
  const [importStatus, setImportStatus] = useState("");
  const [inbox, setInbox] = useState("");
  const [scanning, setScanning] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [item, setItem] = useState(null);
  const search = useRef(null);
  const importDialog = useRef(null);
  const detailDialog = useRef(null);
  const fileInput = useRef(null);
  const folderInput = useRef(null);
  const uploading = useRef(false);
  const detailRequest = useRef(0);

  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const results = await request("assets?" + new URLSearchParams(filters));
        if (active) setData(results);
      } catch (error) {
        if (active) setStatus(error.message);
      } finally {
        if (active) setLoading(false);
      }
    }, filters.q ? 140 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [filters, revision]);

  useEffect(() => {
    function keyboard(event) {
      if (event.key === "/" && !event.target.matches("input, textarea, select, [contenteditable]")
          && !document.querySelector("dialog[open]")) {
        event.preventDefault();
        search.current?.focus();
      }
    }
    document.addEventListener("keydown", keyboard);
    return () => document.removeEventListener("keydown", keyboard);
  }, []);

  useEffect(() => {
    if (item && !detailDialog.current.open) detailDialog.current.showModal();
  }, [item]);

  const reload = () => setRevision((value) => value + 1);
  const filter = (value) => setFilters({ ...initialFilters, q: filters.q, ...value });
  async function openImport() {
    importDialog.current.showModal();
    try { setInbox((await request("inbox")).path); }
    catch (error) { setImportStatus(error.message); }
  }

  async function openDetail(id) {
    const version = ++detailRequest.current;
    try {
      const result = await request("assets/" + id);
      if (version === detailRequest.current) setItem(result);
    } catch (error) { setStatus(error.message); }
  }

  function closeDetail() {
    detailRequest.current++;
    detailDialog.current.close();
    setItem(null);
  }

  async function upload(files) {
    if (!files.length || uploading.current) return;
    uploading.current = true;
    let added = 0;
    let existing = 0;
    const failed = [];
    for (const [index, { file, path }] of files.entries()) {
      setImportStatus(`Importing ${index + 1} of ${files.length} · ${path}`);
      try {
        const query = new URLSearchParams({ path });
        const result = await request("upload?" + query, { method: "PUT", body: file });
        if (result.added) added++;
        else existing++;
      } catch (error) { failed.push(path + ": " + error.message); }
    }
    uploading.current = false;
    const message = [added + " added", existing + " already archived", ...failed].join(" · ");
    setImportStatus(message);
    if (!importDialog.current.open) setStatus(message);
    reload();
  }

  async function scanInbox() {
    if (scanning) return;
    setScanning(true);
    function report(message) { setStatus(message); setImportStatus(message); }
    try {
      report("Importing the input folder…");
      let progress = await request("inbox", post());
      while (progress.running) {
        await new Promise((resolve) => setTimeout(resolve, 600));
        progress = await request("inbox");
      }
      report([progress.added + " added", progress.skipped + " already archived", ...progress.errors].join(" · "));
      reload();
    } catch (error) {
      report(error.message);
    } finally { setScanning(false); }
  }

  const { presetCollections } = data;
  const activePresetCollection = presetCollections.find((entry) => entry.id === filters.presetCollection);
  const collections = [...new Set([...standardCollections, ...Object.keys(data.collections).sort()])];
  const pages = Math.ceil(data.matches / data.pageSize);
  const filtered = Boolean(data.total || filters.group || filters.collection || filters.q || filters.pack || filters.folder);
  const fontWorkspace = filters.group === "Fonts" || Boolean(filters.collection && data.items.length
    && data.items.every((asset) => asset.group === "Fonts"));
  const hasFontPreviews = data.items.some((asset) => asset.preview === "font");
  const empty = <EmptyLibrary filtered={filtered} onAction={filtered ? () => setFilters(initialFilters) : openImport} />;

  return <div className={`shell${fontWorkspace ? " font-workspace" : ""}`}>
    <aside className="sidebar">
      <a className="brand" href="/" aria-label="Yadam home"><span className="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">
          <path d="m3 8 9-5 9 5-9 5-9-5Zm0 4 9 5 9-5M3 16l9 5 9-5" />
        </svg>
      </span><span>Yadam<small>Asset library</small></span></a>
      <nav aria-label="Library">
        <div className="side-label">Browse</div>
        <Navigation label="All assets" symbol="Library" count={data.total}
          active={!filters.group && !filters.collection && !filters.pack && !filters.folder} onClick={() => filter({})} />
        {groups.filter((group, index) => data.groups[group] || index < 8 || group === "Archives")
          .map((group) => <Navigation key={group} label={group} symbol={group} count={data.groups[group]}
            active={filters.group === group && !filters.presetCollection} onClick={() => filter({ group })} />)}
      </nav>
      <div className="side-section">
        <div className="side-label">Collections</div>
        <div id="collections">{collections.map((collection) => <Navigation key={collection} label={collection} symbol="Collection"
          count={data.collections[collection]} active={filters.collection === collection} onClick={() => filter({ collection })} />)}</div>
      </div>
      {filters.group === "Presets" && presetCollections.length > 0 && <nav aria-label="Preset collections">
        <div className="side-label">Preset collections</div>
        {presetCollections.map((entry) => <Navigation key={entry.id} label={entry.name} symbol="Collection" count={entry.count}
          active={filters.presetCollection === entry.id} onClick={() => filter({ group: "Presets", presetCollection: entry.id })} />)}
      </nav>}
      <FolderTree paths={data.folders} active={filters.folder} onSelect={(folder) => filter({ folder })} />
      <div className="side-foot"><span /> Local workspace</div>
    </aside>
    <main>
      <header className="topbar">
        <form id="search-form" role="search" onSubmit={(event) => event.preventDefault()}>
          <Icon name="Search" />
          <input ref={search} id="search" type="search" placeholder="Search your library…" aria-label="Search your library"
            value={filters.q} onChange={(event) => setFilters({ ...filters, q: event.target.value, page: 1 })} />
          <kbd aria-hidden="true">/</kbd>
        </form>
        <button className="primary" onClick={openImport}><Icon name="Plus" />Add assets</button>
      </header>
      <section className="workspace" aria-labelledby="heading">
        <div className="heading-row">
          <div>
            <h1 id="heading">{activePresetCollection?.name || filters.collection || filters.group || (filters.folder ? (filters.folder === "." ? "Archive root" : filters.folder.split("/").at(-1)) :
              filters.pack ? "Pack contents" : "Your library")}</h1>
            <p>{fontWorkspace ? "Browse and try your typefaces." : filters.pack ? "Browse the files in this original pack." :
              filters.folder ? (filters.folder === "." ? "Assets imported at the top level." : filters.folder) :
              filters.group || filters.collection ? "Browse and preview assets in this collection." :
              "Browse your creative assets and original packs."}</p>
          </div>
          <button type="button" className="quiet" disabled={scanning} onClick={scanInbox}>Import inbox</button>
        </div>
        {data.total > 0 && <div className="toolbar">
          <p>{data.matches.toLocaleString()} {filters.group === "Fonts" ?
            (data.matches === 1 ? "family" : "families") : (data.matches === 1 ? "asset" : "assets")}</p>
          {filters.pack && <button className="quiet" onClick={() => filter({})}>Clear pack filter</button>}
        </div>}
        {hasFontPreviews && <SpecimenControls specimen={specimen} update={updateSpecimen} dock />}
        <div id="status" role="status">{status}</div>
        {loading ? <p role="status">Loading library…</p> : filters.group === "Presets" ?
          <PresetResults items={data.items} open={openDetail} empty={empty} /> :
          data.items.length > 0 ? <AssetRows items={data.items} open={openDetail} /> : empty}
        {pages > 1 && <div className="pagination">
          <button className="quiet" disabled={filters.page <= 1} onClick={() => setFilters({ ...filters, page: filters.page - 1 })}>Previous</button>
          <span>{filters.page} / {pages}</span>
          <button className="quiet" disabled={filters.page >= pages} onClick={() => setFilters({ ...filters, page: filters.page + 1 })}>Next</button>
        </div>}
      </section>
      {hasFontPreviews && <label className="sample-bar">
        <span>Sample text</span>
        <textarea rows={1} aria-label="Preview sample text" value={specimen.text ?? ""} placeholder="Family name" maxLength={500}
          onChange={(event) => updateSpecimen({ text: event.target.value || null })} />
      </label>}
    </main>
    <dialog ref={importDialog} aria-labelledby="import-title">
      <div className="dialog-header">
        <div><h2 id="import-title">Add assets</h2><p>Originals are copied into your archive.</p></div>
        <button className="close" type="button" aria-label="Close" onClick={() => importDialog.current.close()}>×</button>
      </div>
      <div className={"drop-zone" + (dragging ? " dragging" : "")}
        onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={async (event) => {
          event.preventDefault();
          setDragging(false);
          try { await upload(await droppedFiles(event.dataTransfer)); }
          catch (error) { setImportStatus(error.message || "Could not read the dropped folder."); }
        }}>
        <div className="option-icon"><Icon name="Upload" /></div>
        <h3>Drop files or folders here</h3>
        <div className="button-row">
          <button type="button" className="primary" onClick={() => fileInput.current.click()}>Choose files</button>
          <button type="button" className="quiet" onClick={() => folderInput.current.click()}>Choose folder</button>
        </div>
        <input ref={fileInput} type="file" multiple hidden
          onChange={(event) => { upload(selectedFiles(event.currentTarget.files)); event.currentTarget.value = ""; }} />
        <input ref={(input) => {
          folderInput.current = input;
          if (input) input.setAttribute("webkitdirectory", "");
        }} type="file" hidden
          onChange={(event) => { upload(selectedFiles(event.currentTarget.files)); event.currentTarget.value = ""; }} />
      </div>
      <section className="import-option"><div><h3>Input folder</h3><code>{inbox}</code></div>
        <button className="quiet" disabled={scanning} onClick={scanInbox}>Import</button>
      </section>
      <details className="link-option">
        <summary>Add a Figma or other design link</summary>
        <form onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          try {
            await request("links", post(Object.fromEntries(new FormData(form))));
            form.reset();
            setImportStatus("Link saved.");
            reload();
          } catch (error) { setImportStatus(error.message); }
        }}>
          <label>Title<input name="title" required maxLength={180} /></label>
          <label>URL<input name="url" type="url" required /></label>
          <button className="quiet">Add link</button>
        </form>
      </details>
      <p id="import-status" role="status">{importStatus}</p>
    </dialog>
    <dialog ref={detailDialog} aria-labelledby="detail-title" id="detail-dialog" onCancel={(event) => {
      event.preventDefault();
      closeDetail();
    }}>
      {item && <AssetDetail item={item} close={closeDetail} onSaved={reload}
        browsePack={(pack) => { closeDetail(); setFilters({ ...initialFilters, pack }); }} />}
    </dialog>
  </div>;
}

export function FamilyPage({ familyKey, initialStyle }) {
  const { specimenFor, updateFamilySpecimen, backgroundFor, chooseImage, cycleBackground, setFilters } = useWorkspace();
  const router = useRouter();
  const [family, setFamily] = useState(null);
  const [style, setStyle] = useState("");
  const [item, setItem] = useState(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let active = true;
    setError("");
    setFamily(null);
    setStyle("");
    request("fonts/" + encodeURIComponent(familyKey)).then((result) => {
      if (!active) return;
      setFamily(result.family);
      setStyle(result.family.variants.some((variant) => variant.id === initialStyle) ? initialStyle : result.id);
    }).catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [familyKey, initialStyle]);

  useEffect(() => {
    if (!style) return;
    let active = true;
    request("assets/" + style).then((result) => {
      if (active) {
        setError("");
        setItem(result);
      }
    }).catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [style, revision]);

  return <main className="font-page font-dialog">
    <div className="font-page-nav">
      <Link href="/" className="quiet">← Library</Link>
      <Link href="/" className="font-page-brand" aria-label="Yadam home">Yadam</Link>
    </div>
    <div className="font-page-content">
      {error ? <p role="status">{error}</p> : family && item && family.variants.some((variant) => variant.id === item.id) ?
        <FamilyDetail key={family.key} item={item} family={family} specimen={specimenFor(familyKey)} background={backgroundFor(familyKey)}
          updateSpecimen={(values) => updateFamilySpecimen(familyKey, values)} chooseImage={(file) => chooseImage(familyKey, file)}
          onCycle={() => cycleBackground(familyKey)}
          onSaved={() => setRevision((value) => value + 1)} changeVariant={setStyle}
          browsePack={(pack) => { setFilters({ ...initialFilters, pack }); router.push("/"); }} />
        : <p role="status">Loading font family…</p>}
    </div>
  </main>;
}
