"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { browseUrl, countLabel, displayName, isPreset, request } from "./api";
import { SelectButton } from "./collections";
import { readPresetAsset, type Reference } from "./preset-preview";
import { enqueue, PresetTile, useNear } from "./preset-tile";
import { renderPreset } from "./preset-render";
import { RightsLabel } from "./rights";
import type { Browse, FileItem, PackItem, PresetFile } from "./types";
import type { ParsedXmp } from "./xmp-settings";

const ratio = 2;
const shownChapters = 8;
const nearby = 8;

export const packUrl = (source: string, folder?: string) => browseUrl({ source, group: "Presets", folder });

// One photo, cut into strips. Each strip shows a different preset of the pack.
function Cover({ covers, reference }: { covers: PresetFile[]; reference: Reference | null }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const near = useNear(canvas);
  const [presets, setPresets] = useState<(ParsedXmp | null)[] | null>(null);

  useEffect(() => {
    if (!near || presets) return;
    const abort = new AbortController();
    // A preset that cannot be read leaves its strip of the photo unchanged.
    Promise.all(covers.map((cover) => readPresetAsset(cover, abort.signal).then(({ parsed }) => parsed, () => null)))
      .then((next) => { if (!abort.signal.aborted) setPresets(next); });
    return () => abort.abort();
  }, [near, presets, covers]);
  useEffect(() => {
    if (!near || !presets || !reference) return;
    let active = true;
    const { original } = reference;
    const { width, height } = original;
    const element = canvas.current!;
    const context = element.getContext("2d")!;
    element.width = width;
    element.height = height;
    context.putImageData(original, 0, 0);
    // The frame crops wide photos at the sides, so strips divide only the visible part.
    const visible = Math.min(width, height * ratio);
    const edge = (index: number) => Math.round((width - visible) / 2 + visible * index / presets.length);
    presets.forEach((preset, index) => preset && enqueue(() => {
      if (!active) return;
      const result = context.createImageData(width, height);
      renderPreset(original.data, result.data, width, preset.values, preset.curves);
      context.putImageData(result, 0, 0, edge(index), 0, edge(index + 1) - edge(index), height);
    }));
    return () => { active = false; };
  }, [near, presets, reference]);

  return <canvas ref={canvas} aria-hidden="true" />;
}

export function PackCard({ item, reference }: { item: PackItem; reference: Reference | null }) {
  const { id, name, count, chapters, covers } = item.set;
  const more = chapters.length - shownChapters;
  return <li className="pack-card">
    <Link className="pack-cover" href={packUrl(id)} style={{ aspectRatio: ratio }} aria-label={`Open ${name}`}>
      {covers.length > 0 ? <>
        <Cover covers={covers} reference={reference} />
        <span className="pack-strips" aria-hidden="true">{covers.map((cover) => <span key={cover.id}><i>{displayName(cover)}</i></span>)}</span>
      </> : <span className="tile-note">No browser preview for these presets</span>}
    </Link>
    <div className="pack-foot">
      <p><Link href={packUrl(id)}>{name}</Link><span>{countLabel("Presets", count)}</span></p>
      <RightsLabel usage={item.usage} expires={item.expires} />
      <SelectButton item={item} name={name} />
    </div>
    {chapters.length > 0 && <ul className="pack-chapters">
      {chapters.slice(0, shownChapters).map(({ path, count: size }) => <li key={path}>
        <Link href={packUrl(id, path)}><span>{path.split("/").at(-1)}</span><small>{size}</small></Link></li>)}
      {more > 0 && <li><Link href={packUrl(id)}>{more} more</Link></li>}
    </ul>}
  </li>;
}

export function PresetPlace({ source, folder }: { source: { id: string; name: string }; folder: string }) {
  const parts = folder ? folder.split("/") : [];
  return <nav className="preset-place" aria-label="Pack">
    <Link href={packUrl(source.id)}>{source.name}</Link>
    {parts.map((part, index) => <Link key={index} href={packUrl(source.id, parts.slice(0, index + 1).join("/"))}>{part}</Link>)}
  </nav>;
}

// The presets that follow this one in the same folder.
export function PresetNeighbors({ id, source, folder, reference }: { id: string; source: { id: string; name: string }; folder: string; reference: Reference | null }) {
  const [data, setData] = useState<Browse | null>(null);
  useEffect(() => {
    let active = true;
    request<Browse>("assets?" + new URLSearchParams({ source: source.id, group: "Presets", folder })).then((result) => { if (active) setData(result); })
      .catch(() => { /* the page works without its neighbors */ });
    return () => { active = false; };
  }, [source.id, folder]);
  if (!data) return null;
  const at = data.items.findIndex((item) => item.id === id);
  const others = [...data.items.slice(at + 1), ...data.items.slice(0, Math.max(0, at))]
    .filter((item): item is FileItem => !item.set && !item.family && isPreset(item)).slice(0, nearby);
  if (!others.length) return null;
  return <section className="preset-neighbors">
    <div className="title-row"><h2>More in {folder ? folder.split("/").at(-1) : source.name}</h2>
      <Link className="button" href={packUrl(source.id, folder)}>Show all {data.matches}</Link></div>
    <ul className="preset-grid">{others.map((item) => <PresetTile key={item.id} item={item} reference={reference} />)}</ul>
  </section>;
}
