"use client";

import { useRef, useState } from "react";
import { countLabel, displayName, sizeLabel } from "./api";
import { SelectButton } from "./collections";
import type { FileItem } from "./types";

interface TileProps {
  item: FileItem;
  onOpen: () => void;
}

export function MediaTile({ item, onOpen }: TileProps) {
  const [ratio, setRatio] = useState(item.preview === "video" ? 16 / 9 : 1.3);
  const [failed, setFailed] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const url = "/api/preview/" + item.id;
  const fit = (width: number, height: number) => { if (width && height) setRatio(Math.min(2.6, Math.max(.55, width / height))); };
  return <li className={`media-tile media-${item.group.toLowerCase()}`} style={{ "--ratio": ratio }}>
    <button type="button" className="media-open" onClick={onOpen} aria-label={`Open ${item.name}`}
      onPointerEnter={() => video.current?.play().catch(() => {})} onPointerLeave={() => video.current?.pause()}>
      {failed || item.preview === "model" && !item.drawn ? <span>{item.ext.toUpperCase()}</span> : item.preview === "video" ?
        <video ref={video} src={url} muted loop playsInline preload="metadata" onError={() => setFailed(true)}
          onLoadedMetadata={(event) => fit(event.currentTarget.videoWidth, event.currentTarget.videoHeight)} /> :
        <img src={"/api/thumbnail/" + item.id} alt="" loading="lazy" decoding="async" onError={() => setFailed(true)}
          onLoad={(event) => fit(event.currentTarget.naturalWidth, event.currentTarget.naturalHeight)} />}
    </button>
    <p title={item.name}>{item.name}{item.versions && <small>, {countLabel("Versions", item.versions)}</small>}</p>
    <SelectButton item={item} name={item.name} />
  </li>;
}

export function FileLine({ item, onOpen }: TileProps) {
  return <li className="file-line">
    <button type="button" className="file-open" onClick={onOpen}>
      <strong>{displayName(item)}{item.versions && <small>, {countLabel("Versions", item.versions)}</small>}</strong><span>{item.folder || item.source.name}</span><span>{item.ext.toUpperCase()}</span><span>{sizeLabel(item.size)}</span>
    </button>
    <SelectButton item={item} name={item.name} />
  </li>;
}
