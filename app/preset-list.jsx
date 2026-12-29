"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { PhotoCredit } from "./photo-credit";
import { PresetComparison, readPresetAsset } from "./preset-preview";

export function PresetListToolbar({ reference, busy, photoError, changePhoto }) {
  return <div className="preset-list-toolbar">
    <div>
      <strong>Shared reference photo</strong>
      {reference && <p><PhotoCredit photo={reference.photo} /></p>}
      {photoError && <p role="status">{photoError}</p>}
    </div>
    <button className="quiet" type="button" disabled={busy} onClick={changePhoto}>
      {busy ? "Loading photo…" : "Change photo"}
    </button>
  </div>;
}

export function PresetListRow({ asset, reference }) {
  const row = useRef(null);
  const [near, setNear] = useState(false);
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState("");
  const name = asset.name.replace(/\.xmp$/i, "");

  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => {
      setNear(entry.isIntersecting);
    }, { rootMargin: "200px" });
    observer.observe(row.current);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!near || preview || error) return;
    const abort = new AbortController();
    readPresetAsset(asset, abort.signal).then(({ parsed }) => {
      if (!abort.signal.aborted) setPreview({ values: parsed.values, curves: parsed.curves });
    }).catch((failure) => {
      if (!abort.signal.aborted) setError(failure.message);
    });
    return () => abort.abort();
  }, [asset, near, preview, error]);

  return <li ref={row} className="preset-list-row">
    <header className="preset-list-heading">
      <Link href={"/presets/" + encodeURIComponent(asset.id)} prefetch={false} aria-label={`Open ${name} preset`}>{name}</Link>
      {asset.pack && <small>{asset.pack}</small>}
    </header>
    {reference && preview ? <PresetComparison reference={reference} values={preview.values} curves={preview.curves} name={name} compact active={near} /> :
      <p className="preset-list-placeholder">{error || "Preparing preview…"}</p>}
  </li>;
}
