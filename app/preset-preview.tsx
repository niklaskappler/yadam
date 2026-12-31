"use client";

import { type PointerEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { displayName, isLut, isPreset } from "./api";
import { templateToXmp } from "./lrtemplate";
import { applyLut, parse3dl, parseCube } from "./lut";
import { PhotoCredit } from "./photo-credit";
import { renderPreset } from "./preset-render";
import { livePhoto, type Photo, photos } from "./specimen-photos";
import type { PresetFile } from "./types";
import { readXmp } from "./xmp-settings";

export interface Reference {
  photo: Photo;
  original: ImageData;
}

/** Draws a photo with a preset or a LUT. */
export type Look = (source: Uint8ClampedArray, target: Uint8ClampedArray, width: number) => void;

const maxSize = 2 * 1024 * 1024;
const maxLut = 16 * 1024 * 1024;

export async function readPresetAsset<Asset extends PresetFile>(asset: Asset, signal: AbortSignal) {
  if (!isPreset(asset)) throw new Error("This file is not an accessible develop preset.");
  if (asset.size > maxSize) throw new Error("This preset is too large to preview.");
  const original = await fetch("/api/download/" + encodeURIComponent(asset.id), { signal });
  if (!original.ok) throw new Error("The preset file could not be opened.");
  const bytes = await original.arrayBuffer();
  const octets = new Uint8Array(bytes);
  const encoding = octets[0] === 255 && octets[1] === 254 ? "utf-16le" :
    octets[0] === 254 && octets[1] === 255 ? "utf-16be" : "utf-8";
  const raw = new TextDecoder(encoding).decode(bytes);
  return { asset, raw, parsed: readXmp(asset.ext === "lrtemplate" ? templateToXmp(raw, displayName(asset)) : raw) };
}

export async function readLook(asset: PresetFile, signal: AbortSignal): Promise<Look> {
  if (!isLut(asset)) {
    const { parsed: { values, curves } } = await readPresetAsset(asset, signal);
    return (source, target, width) => renderPreset(source, target, width, values, curves);
  }
  if (asset.size > maxLut) throw new Error("This LUT is too large to preview.");
  const response = await fetch("/api/download/" + encodeURIComponent(asset.id), { signal });
  if (!response.ok) throw new Error("The LUT could not be opened.");
  const text = await response.text();
  const lut = asset.ext === "cube" ? parseCube(text) : parse3dl(text);
  return (source, target) => applyLut(source, target, lut);
}

async function loadReference(photo: Photo, maxEdge: number): Promise<Reference> {
  const img = new Image();
  img.crossOrigin = "anonymous";
  img.src = photo.image;
  await img.decode();
  const scratch = document.createElement("canvas");
  const scale = Math.min(1, maxEdge / Math.max(img.naturalWidth, img.naturalHeight));
  scratch.width = Math.max(1, Math.round(img.naturalWidth * scale));
  scratch.height = Math.max(1, Math.round(img.naturalHeight * scale));
  const drawing = scratch.getContext("2d", { willReadFrequently: true })!;
  drawing.drawImage(img, 0, 0, scratch.width, scratch.height);
  return { photo, original: drawing.getImageData(0, 0, scratch.width, scratch.height) };
}

// The chosen photo carries over from the grid to a preset's page.
let lastPhoto: Photo | null = null;

export function usePresetReference(maxEdge = 960) {
  const [reference, setReference] = useState<Reference | null>(null);
  const [photoError, setPhotoError] = useState("");
  const [busy, setBusy] = useState(true);
  const deck = useRef<Photo[]>([]);
  const liveSeen = useRef<string[]>([]);
  const active = useRef(false);

  function takeLocalPhoto(previous?: string) {
    if (!deck.current.length) deck.current = photos.filter((photo) => photo.image !== previous);
    const index = Math.floor(Math.random() * deck.current.length);
    return deck.current.splice(index, 1)[0];
  }

  useEffect(() => {
    let current = true;
    active.current = true;
    loadReference(lastPhoto ??= takeLocalPhoto(), maxEdge).then((next) => {
      if (current) { setReference(next); setBusy(false); }
    }).catch(() => {
      if (current) { setPhotoError("The reference photo could not be opened. Try another."); setBusy(false); }
    });
    return () => { current = false; active.current = false; };
  }, [maxEdge]);

  async function changePhoto() {
    setBusy(true);
    setPhotoError("");
    try {
      const photo = await livePhoto(liveSeen.current);
      let next: Reference | undefined;
      if (photo) {
        liveSeen.current = [...liveSeen.current, photo.id].slice(-256);
        try { next = await loadReference(photo, maxEdge); } catch { /* use the local deck if the photo cannot be decoded */ }
      }
      next ||= await loadReference(takeLocalPhoto(reference?.photo.image), maxEdge);
      lastPhoto = next.photo;
      if (active.current) setReference(next);
    } catch {
      if (active.current) setPhotoError("The next photo could not be opened. Try again.");
    } finally {
      if (active.current) setBusy(false);
    }
  }

  async function choosePhoto(file: File) {
    const image = URL.createObjectURL(file);
    setBusy(true);
    setPhotoError("");
    try {
      const next = await loadReference({ image }, maxEdge);
      lastPhoto = next.photo;
      if (active.current) setReference(next);
    } catch {
      URL.revokeObjectURL(image);
      if (active.current) setPhotoError("This photo could not be opened. Try a JPEG, PNG or WebP.");
    }
    if (active.current) setBusy(false);
  }

  return { reference, photoError, busy, changePhoto, choosePhoto };
}

export function PresetComparison({ reference, look, name }: { reference: Reference; look: Look; name: string }) {
  const before = useRef<HTMLCanvasElement>(null);
  const after = useRef<HTMLCanvasElement>(null);
  const { original, photo } = reference;
  useEffect(() => {
    before.current!.getContext("2d")!.putImageData(original, 0, 0);
  }, [original]);
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      const context = after.current?.getContext("2d");
      if (!context) return;
      const result = context.createImageData(original.width, original.height);
      look(original.data, result.data, original.width);
      context.putImageData(result, 0, 0);
    });
    return () => cancelAnimationFrame(frame);
  }, [original, look]);

  return <SplitView width={original.width} height={original.height} name={name}
    after={<canvas ref={after} width={original.width} height={original.height} aria-label="Reference image with preset applied" />}
    before={<canvas className="xmp-before" ref={before} width={original.width} height={original.height} aria-label="Reference image before applying the preset" />}>
    {photo.author ? <PhotoCredit photo={photo} /> : "Your photo"}
  </SplitView>;
}

interface SplitViewProps {
  width: number;
  height: number;
  /** What the right side shows. */
  name: string;
  before: ReactNode;
  after: ReactNode;
  children: ReactNode;
}

/** Two pictures on top of each other, with a divider to compare them. */
export function SplitView({ width, height, name, before, after, children }: SplitViewProps) {
  const [split, setSplit] = useState(50);
  function move(event: PointerEvent<HTMLElement>) {
    const bounds = event.currentTarget.getBoundingClientRect();
    setSplit(Math.round(Math.min(100, Math.max(0, (event.clientX - bounds.left) / bounds.width * 100))));
  }

  return <figure className="xmp-figure">
    <div className="xmp-canvas" style={{ aspectRatio: width + " / " + height, "--split": split + "%" }}
      onPointerDown={(event) => {
        if (event.button !== 0 || event.target instanceof HTMLInputElement) return;
        event.currentTarget.querySelector("input")!.focus({ preventScroll: true });
        event.currentTarget.setPointerCapture(event.pointerId);
        move(event);
      }}
      onPointerMove={(event) => { if (event.currentTarget.hasPointerCapture(event.pointerId)) move(event); }}>
      {after}
      {before}
      <span className="xmp-compare-label">Before</span><span className="xmp-compare-label xmp-after-label">{name}</span>
      <span className="xmp-divider" aria-hidden="true" /><span className="xmp-handle" aria-hidden="true">↔</span>
      <input type="range" min="0" max="100" value={split} aria-label={"Before and after divider"}
        aria-valuetext={`${split}% before, ${100 - split}% with preset`} onChange={(event) => setSplit(Number(event.target.value))} />
    </div>
    <figcaption>{children}</figcaption>
  </figure>;
}

