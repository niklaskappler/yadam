"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PresetComparison, readPresetAsset, usePresetReference } from "./preset-preview";
import { alteredXmp, basic, curveKeys, effects, gradeBalance, grading, identityCurve, isMonochrome, mixer, presence, supportedKeys } from "./xmp-settings";

const readable = (key) => key.replace(/([a-z])([A-Z])/g, "$1 $2");

function Adjustment({ field, values, update }) {
  const current = Number(values[field.key]);
  const value = Number.isFinite(current) ? current : field.neutral;
  return <label className="xmp-adjustment">
    <span>{field.label}</span>
    <input type="range" min={field.min} max={field.max} step={field.step} value={value}
      onChange={(event) => update({ [field.key]: Number(event.target.value) })} />
    <output>{value > 0 && field.min < 0 ? "+" : ""}{value}</output>
  </label>;
}

function Inspector({ parsed, values, curves, raw, update, updateCurve }) {
  const [mix, setMix] = useState("Hue");
  const [range, setRange] = useState("Midtone");
  const [channel, setChannel] = useState(0);
  const [rawOpen, setRawOpen] = useState(false);
  const curve = curveKeys[channel];
  const points = curves[curve] || identityCurve;
  const whiteBalance = basic.filter(({ key }) =>
    !["Temperature", "Tint"].includes(key) || Object.hasOwn(values, key));
  const extras = Object.entries(values).filter(([key]) => !supportedKeys.has(key))
    .sort(([left], [right]) => left.localeCompare(right));
  const adjustments = (fields) => fields.map((field) => <Adjustment key={field.key} field={field} values={values} update={update} />);
  return <aside className="xmp-inspector" aria-label="XMP preset inspector">
    <header><h2>Preset inspector</h2><span>XMP</span></header>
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
              onChange={(event) => updateCurve(curve, points.map(([x, y], at) =>
                [x, at === index ? Math.max(0, Math.min(255, Number(event.target.value))) : y]))} />
          </label>)}
          <button type="button" className="quiet" disabled={points.some(([x]) => x === 128)}
            onClick={() => updateCurve(curve, [...points, [128, 128]].sort(([left], [right]) => left - right))}>Add midpoint</button>
        </div>
      </div></details>
      <details><summary>Color mixer</summary><div className="xmp-settings">
        <label className="xmp-select">Adjustment <select value={mix} onChange={(event) => setMix(event.target.value)}>
          {Object.keys(mixer).map((name) => <option key={name}>{name}</option>)}
        </select></label>{adjustments(mixer[mix])}
      </div></details>
      <details><summary>Color grading</summary><div className="xmp-settings">
        <label className="xmp-select">Tonal range <select value={range} onChange={(event) => setRange(event.target.value)}>
          {Object.entries({ Shadow: "Shadows", Midtone: "Midtones", Highlight: "Highlights", Global: "Global" })
            .map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select></label>{adjustments(grading[range])}{adjustments(gradeBalance)}
      </div></details>
      <details><summary>Effects</summary><div className="xmp-settings">{adjustments(effects)}</div></details>
      {extras.length > 0 && <details><summary>Other XMP settings</summary><dl className="xmp-extra">
        {extras.map(([name, value]) => <div key={name}><dt>{readable(name)}</dt><dd>{value.slice(0, 240) || "—"}</dd></div>)}
      </dl></details>}
    </> : <p className="xmp-inspector-note">This XMP does not contain editable Camera Raw settings.</p>}
    <details onToggle={(event) => setRawOpen(event.currentTarget.open)}>
      <summary>Original XML</summary>{rawOpen && <pre>{raw}</pre>}
    </details>
  </aside>;
}

export default function PresetWorkspace({ id }) {
  const [preset, setPreset] = useState(null);
  const [error, setError] = useState("");
  const [changes, setChanges] = useState({});
  const [curveChanges, setCurveChanges] = useState({});
  const { reference, photoError, busy, changePhoto } = usePresetReference();

  useEffect(() => {
    const abort = new AbortController();
    async function read() {
      const key = encodeURIComponent(id);
      const response = await fetch("/api/assets/" + key, { signal: abort.signal });
      if (!response.ok) throw new Error("Preset not found.");
      const asset = await response.json();
      const next = await readPresetAsset(asset, abort.signal);
      if (!abort.signal.aborted) setPreset(next);
    }
    read().catch((failure) => { if (!abort.signal.aborted) setError(failure.message); });
    return () => abort.abort();
  }, [id]);

  const values = { ...preset?.parsed.values, ...changes };
  const curves = { ...preset?.parsed.curves, ...curveChanges };
  const edited = Object.keys(changes).length + Object.keys(curveChanges).length;
  const applied = Object.keys(values).some((key) => supportedKeys.has(key)) || Object.keys(curves).length > 0;
  const name = preset?.asset.name.replace(/\.xmp$/i, "");

  function exportFile() {
    const text = alteredXmp(preset.parsed.document, changes, curveChanges);
    const url = URL.createObjectURL(new Blob([text], { type: "application/rdf+xml;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = name + " (Yadam).xmp";
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <main className="font-page preset-page">
    <div className="font-page-nav"><Link className="quiet" href="/">← Library</Link><Link href="/" className="font-page-brand">Yadam</Link></div>
    <div className="font-page-content">
      {error ? <p role="status">{error}</p> : !preset ? <p role="status">Reading XMP…</p> : <>
        <header className="xmp-header">
          <div><h1>{name}</h1>{preset.asset.pack && <p>{preset.asset.pack}</p>}</div>
          <div className="button-row">
            <a className="quiet" href={"/api/download/" + id}>Original XMP</a>
            <button type="button" className="primary" disabled={!edited} onClick={exportFile}>Export edited XMP</button>
          </div>
        </header>
        <div className="xmp-layout">
          <section aria-label="Preset comparison">
            <div className="xmp-toolbar">
              <button type="button" className="quiet" disabled={busy} onClick={changePhoto}>{busy ? "Loading photo…" : "Change photo"}</button>
              {edited > 0 && <button type="button" className="quiet" onClick={() => { setChanges({}); setCurveChanges({}); }}>Reset edits</button>}
            </div>
            {photoError && <p role="status" className="xmp-note">{photoError}</p>}
            {reference ? <PresetComparison reference={reference} values={values} curves={curves} name="With preset" /> :
              <p className="xmp-placeholder" role="status">{busy ? "Preparing reference photo…" : "No reference photo loaded."}</p>}
            <p className="xmp-note">{applied ? "Approximate sRGB preview. Camera profiles, masks, and unsupported settings are preserved in the XMP." :
              "This file has no adjustments the browser can render. Its values are available in the inspector."}</p>
          </section>
          <Inspector parsed={preset.parsed} values={values} curves={curves} raw={preset.raw}
            update={(update) => setChanges((current) => ({ ...current, ...update }))}
            updateCurve={(key, points) => setCurveChanges((current) => ({ ...current, [key]: points }))} />
        </div>
      </>}
    </div>
  </main>;
}
