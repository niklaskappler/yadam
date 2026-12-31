"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { displayName, isLut } from "./api";
import { TagEditor } from "./asset-dialog";
import { FavoriteButton, SelectButton, SelectionBar } from "./collections";
import { LutPage } from "./lut-page";
import { PresetNeighbors, PresetPlace } from "./preset-pack";
import { type Look, PresetComparison, readPresetAsset, usePresetReference } from "./preset-preview";
import { renderPreset } from "./preset-render";
import { SourceFacts } from "./rights";
import type { AssetDetail } from "./types";
import { useWorkspace } from "./workspace-state";
import { alteredXmp, basic, type Control, type Curve, type Curves, curveKeys, effects, gradeBalance, grading, identityCurve, isMonochrome, type Mix, mixer, type ParsedXmp, presence, type Range, type Settings, supportedKeys } from "./xmp-settings";

const readable = (key: string) => key.replace(/([a-z])([A-Z])/g, "$1 $2");

function Adjustment({ field, values, update }: { field: Control; values: Settings; update: (changes: Settings) => void }) {
  const current = Number(values[field.key]);
  const value = Number.isFinite(current) ? current : field.neutral;
  return <label className="xmp-adjustment">
    <span>{field.label}</span>
    <input type="range" min={field.min} max={field.max} step={field.step} value={value}
      onChange={(event) => update({ [field.key]: Number(event.target.value) })} />
    <output>{value > 0 && field.min < 0 ? "+" : ""}{value}</output>
  </label>;
}

function Inspector({ parsed, values, curves, raw, update, updateCurve }: {
  parsed: ParsedXmp;
  values: Settings;
  curves: Curves;
  raw: string;
  update: (changes: Settings) => void;
  updateCurve: (key: string, points: Curve) => void;
}) {
  const [mix, setMix] = useState<Mix>("Hue");
  const [range, setRange] = useState<Range>("Midtone");
  const [channel, setChannel] = useState(0);
  const [rawOpen, setRawOpen] = useState(false);
  const curve = curveKeys[channel];
  const points = curves[curve] || identityCurve;
  const whiteBalance = basic.filter(({ key }) =>
    !["Temperature", "Tint"].includes(key) || Object.hasOwn(values, key));
  const extras = Object.entries(values).filter(([key]) => !supportedKeys.has(key))
    .sort(([left], [right]) => left.localeCompare(right));
  const adjustments = (fields: Control[]) => fields.map((field) => <Adjustment key={field.key} field={field} values={values} update={update} />);
  return <aside className="xmp-inspector" aria-label="XMP preset inspector">
    <header><h2>Adjustments</h2></header>
    {parsed.cameraRaw ? <>
      <details open><summary>Basic adjustments</summary>
        <div className="xmp-settings">{adjustments(whiteBalance)}
          <label className="xmp-check"><input type="checkbox" checked={isMonochrome(values)}
            onChange={(event) => update({ ConvertToGrayscale: event.target.checked ? "True" : "False",
              Treatment: event.target.checked ? "Black & White" : "Color" })} /> Black and white</label>
        </div>
      </details>
      <details><summary>Presence</summary><div className="xmp-settings">{adjustments(presence)}</div></details>
      <details><summary>Tone curve</summary><div className="xmp-settings">
        <label className="xmp-select">Channel <select value={channel} onChange={(event) => setChannel(Number(event.target.value))}>
          {["RGB", "Red", "Green", "Blue"].map((name, index) => <option key={name} value={index}>{name}</option>)}
        </select></label>
        <svg className="xmp-curve" viewBox="0 0 255 255" role="img" aria-label="Tone curve from input to output">
          <path d="M0 64h255M0 128h255M0 192h255M64 0v255M128 0v255M192 0v255" />
          <polyline points={points.map(([x, y]) => `${x},${255 - y}`).join(" ")} />
          {points.map(([x, y], index) => <circle key={index} cx={x} cy={255 - y} r="4" />)}
        </svg>
        <div className="xmp-curve-points">
          {points.map(([input, output], index) => <label key={index}>
            <span>Input {input}</span><input aria-label={`Output for input ${input}`} type="number" min="0" max="255" value={output}
              onChange={(event) => updateCurve(curve, points.map(([x, y], at): Curve[number] =>
                [x, at === index ? Math.max(0, Math.min(255, Number(event.target.value))) : y]))} />
          </label>)}
          <button type="button" className="button" disabled={points.some(([x]) => x === 128)}
            onClick={() => updateCurve(curve, [...points, [128, 128] satisfies Curve[number]].sort(([left], [right]) => left - right))}>Add midpoint</button>
        </div>
      </div></details>
      <details><summary>Color mixer</summary><div className="xmp-settings">
        <label className="xmp-select">Adjustment <select value={mix} onChange={(event) => setMix(event.target.value as Mix)}>
          {Object.keys(mixer).map((name) => <option key={name}>{name}</option>)}
        </select></label>{adjustments(mixer[mix])}
      </div></details>
      <details><summary>Color grading</summary><div className="xmp-settings">
        <label className="xmp-select">Tonal range <select value={range} onChange={(event) => setRange(event.target.value as Range)}>
          {Object.entries({ Shadow: "Shadows", Midtone: "Midtones", Highlight: "Highlights", Global: "Global" })
            .map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select></label>{adjustments(grading[range])}{adjustments(gradeBalance)}
      </div></details>
      <details><summary>Effects</summary><div className="xmp-settings">{adjustments(effects)}</div></details>
      {extras.length > 0 && <details><summary>Other settings</summary><dl className="xmp-extra">
        {extras.map(([name, value]) => <div key={name}><dt>{readable(name)}</dt><dd>{String(value).slice(0, 240) || "—"}</dd></div>)}
      </dl></details>}
    </> : <p className="xmp-inspector-note">This file does not contain editable Camera Raw settings.</p>}
    <details onToggle={(event) => setRawOpen(event.currentTarget.open)}>
      <summary>Original file</summary>{rawOpen && <pre>{raw}</pre>}
    </details>
  </aside>;
}

export default function PresetWorkspace({ id }: { id: string }) {
  const [preset, setPreset] = useState<Awaited<ReturnType<typeof readPresetAsset<AssetDetail>>> | null>(null);
  const [error, setError] = useState("");
  const [changes, setChanges] = useState<Settings>({});
  const [curveChanges, setCurveChanges] = useState<Curves>({});
  const comparison = usePresetReference();
  const { reference, photoError, busy, changePhoto, choosePhoto } = comparison;
  const { revision, refresh } = useWorkspace();
  const [detail, setDetail] = useState<AssetDetail | null>(null);
  const photo = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const abort = new AbortController();
    async function read() {
      const key = encodeURIComponent(id);
      const response = await fetch("/api/assets/" + key, { signal: abort.signal });
      if (!response.ok) throw new Error("Preset not found.");
      const asset = await response.json() as AssetDetail;
      if (isLut(asset)) { if (!abort.signal.aborted) setDetail(asset); return; }
      const next = await readPresetAsset(asset, abort.signal);
      if (!abort.signal.aborted) setPreset(next);
    }
    read().catch((failure) => { if (!abort.signal.aborted) setError(failure.message); });
    return () => abort.abort();
  }, [id]);

  useEffect(() => {
    let active = true;
    fetch("/api/assets/" + encodeURIComponent(id)).then(async (response) => {
      if (response.ok && active) setDetail(await response.json());
    }).catch(() => { /* the preset request above reports the failure */ });
    return () => { active = false; };
  }, [id, revision]);

  const values = useMemo<Settings>(() => ({ ...preset?.parsed.values, ...changes }), [preset, changes]);
  const curves = useMemo<Curves>(() => ({ ...preset?.parsed.curves, ...curveChanges }), [preset, curveChanges]);
  const look = useMemo<Look>(() => (source, target, width) => renderPreset(source, target, width, values, curves), [values, curves]);
  const edited = Object.keys(changes).length + Object.keys(curveChanges).length;
  const applied = Object.keys(values).some((key) => supportedKeys.has(key)) || Object.keys(curves).length > 0;
  const name = preset ? displayName(preset.asset) : "";
  const template = preset?.asset.ext === "lrtemplate";
  const inPack = detail && (detail.source.original || detail.source.id.startsWith("folder:"));

  function exportFile() {
    if (!preset) return;
    const text = alteredXmp(preset.parsed.document, changes, curveChanges);
    const url = URL.createObjectURL(new Blob([text], { type: "application/rdf+xml;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = name + (edited ? " (Yadam).xmp" : ".xmp");
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  if (detail && isLut(detail)) return <main className="page preset-page"><LutPage detail={detail} photo={comparison} onSaved={refresh} /><SelectionBar /></main>;
  return <main className="page preset-page">
    {error ? <p role="status">{error}</p> : !preset ? <p role="status">Loading…</p> : <>
      {inPack && <PresetPlace source={detail.source} folder={detail.folder} />}
      <header className="title-row">
        <h1>{name}</h1>
        <div className="button-row">
          <SelectButton item={preset.asset} name={name} />
          <FavoriteButton item={preset.asset} name={name} />
          <a className="button" href={"/api/download/" + id}>Download</a>
          <button type="button" className="button solid" disabled={!edited && !template} onClick={exportFile}>{edited ? "Export edited XMP" : template ? "Convert to XMP" : "Export edited XMP"}</button>
        </div>
      </header>
      <div className="xmp-layout">
        <section aria-label="Preset comparison">
          {reference ? <PresetComparison reference={reference} look={look} name="With preset" /> :
            <p className="xmp-placeholder" role="status">{busy ? "Loading photo…" : "No reference photo loaded."}</p>}
          <div className="xmp-toolbar">
            <p>{photoError || (applied && template ? "Approximate sRGB preview of an older Lightroom preset. Its controls are translated to current ones. Local adjustments stay in the original file." : applied ? "Approximate sRGB preview. Camera profiles, masks and unsupported settings stay in the XMP." :
              "This file has no adjustments the browser can render. Its values are listed in the inspector.")}</p>
            <div className="button-row">
              {edited > 0 && <button type="button" className="button" onClick={() => { setChanges({}); setCurveChanges({}); }}>Reset edits</button>}
              <button type="button" className="button" disabled={busy} onClick={changePhoto}>Change photo</button>
              <button type="button" className="button" disabled={busy} onClick={() => photo.current!.click()}>Use your photo</button>
              <input ref={photo} type="file" accept="image/*" hidden onChange={(event) => {
                const file = event.currentTarget.files?.[0];
                event.currentTarget.value = "";
                if (file) choosePhoto(file);
              }} />
            </div>
          </div>
        </section>
        <Inspector parsed={preset.parsed} values={values} curves={curves} raw={preset.raw}
          update={(update) => setChanges((current) => ({ ...current, ...update }))}
          updateCurve={(key, points) => setCurveChanges((current) => ({ ...current, [key]: points }))} />
      </div>
      {inPack && <PresetNeighbors id={id} source={detail.source} folder={detail.folder} reference={reference} />}
      {detail && <section className="split"><h2>Source and rights</h2><div>
        <SourceFacts source={detail.source} folder={detail.folder} path={detail.archivePath} collections={detail.collections} onSaved={refresh} />
        <TagEditor key={detail.id} item={detail} onSaved={refresh} />
      </div></section>}
    </>}
    <SelectionBar />
  </main>;
}
