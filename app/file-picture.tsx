import { useRef, useState } from "react";
import { isPreset } from "./api";
import type { Reference } from "./preset-preview";
import { PresetPicture, useNear } from "./preset-tile";
import { useFont } from "./specimen";
import { Waveform } from "./waveform";
import type { FolderEntry, ListedFile } from "./types";

/** What a file looks like. Without a preview, it shows its type. */
export function FilePicture({ item, reference }: { item: ListedFile; reference?: Reference | null }) {
  return reference !== undefined && isPreset(item) ? <PresetPicture item={item} reference={reference} /> : <Picture item={item} />;
}

function Picture({ item }: { item: ListedFile }) {
  const frame = useRef<HTMLSpanElement>(null);
  const near = useNear(frame);
  const [failed, setFailed] = useState(false);
  const fontFamily = useFont({ id: item.id, preview: near ? item.preview : "" });
  const content = failed ? null
    : item.sound?.art ? <img src={"/api/thumbnail/" + item.id} alt="" loading="lazy" decoding="async" draggable={false} onError={() => setFailed(true)} />
      : item.sound?.peaks ? <Waveform peaks={item.sound.peaks} bars={32} done={0} />
    : item.preview === "image" || item.drawn ? <img src={"/api/thumbnail/" + item.id} alt="" loading="lazy" decoding="async" draggable={false} onError={() => setFailed(true)} />
      : item.preview === "video" && near ? <video src={"/api/preview/" + item.id} muted playsInline preload="metadata" onError={() => setFailed(true)} />
        : fontFamily ? <b style={{ fontFamily }}>Aa</b> : null;
  return <span ref={frame} className="file-picture">{content ?? <small>{item.ext.toUpperCase() || "File"}</small>}</span>;
}

/** A folder shows some of what is inside. */
export function FolderPicture({ folder }: { folder: FolderEntry }) {
  return <span className="file-picture folder-picture" data-count={folder.samples.length}>{folder.samples.map((item) => <FilePicture key={item.path} item={item} />)}</span>;
}
