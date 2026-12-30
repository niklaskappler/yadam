"use client";

import { useEffect, useState } from "react";
import { displayName, sizeLabel } from "./api";
import { TagEditor } from "./asset-dialog";
import { FavoriteButton, SelectButton } from "./collections";
import { PresetNeighbors, PresetPlace } from "./preset-pack";
import { type Look, PresetComparison, readLook, type usePresetReference } from "./preset-preview";
import { PresetBar } from "./preset-tile";
import { SourceFacts } from "./rights";
import type { AssetDetail } from "./types";

export function LutPage({ detail, photo, onSaved }: { detail: AssetDetail; photo: ReturnType<typeof usePresetReference>; onSaved: () => void }) {
  const [look, setLook] = useState<{ apply: Look } | null>(null);
  const [error, setError] = useState("");
  const { id, name: file, ext, develop } = detail;
  useEffect(() => {
    const abort = new AbortController();
    readLook({ id, name: file, ext, develop, size: detail.size }, abort.signal).then((apply) => { if (!abort.signal.aborted) setLook({ apply }); })
      .catch((failure) => { if (!abort.signal.aborted) setError(failure.message); });
    return () => abort.abort();
  }, [id, file, ext, develop, detail.size]);
  const name = displayName(detail);
  const inPack = detail.source.original || detail.source.id.startsWith("folder:");
  return <>
    {inPack && <PresetPlace source={detail.source} folder={detail.folder} />}
    <header className="title-row">
      <h1>{name}</h1>
      <div className="button-row"><SelectButton item={detail} name={name} /><FavoriteButton item={detail} name={name} />
        <a className="button solid" href={"/api/download/" + id}>Download</a></div>
    </header>
    <section className="lut-preview" aria-label="LUT comparison">
      {error ? <p role="status">{error}</p> : look && photo.reference ? <PresetComparison reference={photo.reference} look={look.apply} name="With LUT" /> : <p role="status">Loading…</p>}
      <PresetBar {...photo} hint={`${ext.toUpperCase()}, ${sizeLabel(detail.size)}. A LUT for log footage looks too strong on a normal photo.`} />
    </section>
    {inPack && <PresetNeighbors id={id} source={detail.source} folder={detail.folder} reference={photo.reference} />}
    <section className="split"><h2>Source and rights</h2><div>
      <SourceFacts source={detail.source} folder={detail.folder} path={detail.archivePath} collections={detail.collections} onSaved={onSaved} />
      <TagEditor key={id} item={detail} onSaved={onSaved} />
    </div></section>
  </>;
}
