"use client";

import Link from "next/link";
import { type RefObject, useEffect, useRef, useState } from "react";
import { displayName } from "./api";
import { SelectButton } from "./collections";
import { PhotoCredit } from "./photo-credit";
import { readPresetAsset, type Reference, type usePresetReference } from "./preset-preview";
import { renderPreset } from "./preset-render";
import type { FileItem } from "./types";
import type { ParsedXmp } from "./xmp-settings";

// Tiles render one after another, so scrolling stays responsive while previews fill in.
let queue = Promise.resolve();
export function enqueue(work: () => void) {
  queue = queue.then(() => new Promise<void>((resolve) => setTimeout(() => { try { work(); } finally { resolve(); } })));
}

export function useNear(ref: RefObject<Element | null>) {
  const [near, setNear] = useState(false);
  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => setNear(entry.isIntersecting), { rootMargin: "400px" });
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, [ref]);
  return near;
}

export function PresetBar({ reference, busy, photoError, changePhoto, choosePhoto, hint = "Hover a preset to compare it with the original." }: ReturnType<typeof usePresetReference> & { hint?: string }) {
  const input = useRef<HTMLInputElement>(null);
  return <div className="preset-bar">
    <p>{photoError || (reference?.photo.author ? <PhotoCredit photo={reference.photo} /> : reference ? "Your photo" : "Loading photo…")}
      <span>{hint}</span></p>
    <div className="button-row">
      <button type="button" className="button" disabled={busy} onClick={changePhoto}>Change photo</button>
      <button type="button" className="button" disabled={busy} onClick={() => input.current!.click()}>Use your photo</button>
      <input ref={input} type="file" accept="image/*" hidden onChange={(event) => {
        const file = event.currentTarget.files?.[0];
        event.currentTarget.value = "";
        if (file) choosePhoto(file);
      }} />
    </div>
  </div>;
}

/** A photo with the settings of a preset. While someone points at it, the part to the left shows the original. */
export function PresetPicture({ item, reference }: { item: FileItem; reference: Reference | null }) {
  const frame = useRef<HTMLSpanElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const near = useNear(frame);
  const [settings, setSettings] = useState<ParsedXmp | null>(null);
  const [error, setError] = useState(item.size ? "" : "This preset file is empty");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!near || settings || error) return;
    const abort = new AbortController();
    readPresetAsset(item, abort.signal).then(({ parsed }) => { if (!abort.signal.aborted) setSettings(parsed); })
      .catch((failure) => { if (!abort.signal.aborted) setError(failure.message); });
    return () => abort.abort();
  }, [item, near, settings, error]);
  useEffect(() => {
    // Canvases exist only near the viewport, which keeps memory flat in libraries with thousands of presets.
    if (!near || !settings || !reference) return;
    let active = true;
    enqueue(() => {
      if (!active || !canvas.current) return;
      const { original } = reference;
      canvas.current.width = original.width;
      canvas.current.height = original.height;
      const context = canvas.current.getContext("2d")!;
      const result = context.createImageData(original.width, original.height);
      renderPreset(original.data, result.data, original.width, settings.values, settings.curves);
      context.putImageData(result, 0, 0);
      setReady(true);
    });
    return () => { active = false; setReady(false); };
  }, [near, settings, reference]);

  return <span ref={frame} className="preset-picture" onPointerMove={(event) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    event.currentTarget.style.setProperty("--split", (event.clientX - bounds.left) / bounds.width * 100 + "%");
  }}>
    {error ? <span className="tile-note">{error}</span> : near && <canvas ref={canvas} className={ready ? "ready" : ""} />}
    {near && ready && reference && <img src={reference.photo.image} alt="" draggable={false} />}
  </span>;
}

export function PresetTile({ item, reference }: { item: FileItem; reference: Reference | null }) {
  const name = displayName(item);
  return <li className="preset-tile">
    <Link href={"/presets/" + encodeURIComponent(item.id)} prefetch={false} aria-label={`Open ${name}`}><PresetPicture item={item} reference={reference} /></Link>
    <p title={name}>{name}</p>
    <SelectButton item={item} name={name} />
  </li>;
}
