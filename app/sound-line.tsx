"use client";

import Link from "next/link";
import { useRef } from "react";
import { countLabel } from "./api";
import { SelectButton } from "./collections";
import { Cover, PlayButton, Seek, type Track, useShowsPlayer } from "./player";
import { about, soundUrl, timeLabel, titleOf } from "./sound-labels";
import type { FileItem } from "./types";

export function SoundLine({ item, others }: { item: FileItem; others: Track[] }) {
  const line = useRef<HTMLLIElement>(null);
  useShowsPlayer(line, item.id);
  const { sound } = item;
  const playable = item.preview === "audio";
  return <li ref={line} className="sound-line">
    {playable ? <PlayButton track={item} others={others} /> : <span className="play" aria-hidden="true" />}
    <Link href={soundUrl(item.id)} prefetch={false} className="sound-title"><Cover track={item} /><span><strong>{titleOf(item)}</strong>
      <small>{[sound?.artist, ...(sound?.genre ?? []), ...(sound?.instrument ?? []), ...(sound?.mood ?? [])].filter(Boolean).join(", ") || item.folder}
        {item.versions && `, ${countLabel("Versions", item.versions)}`}</small></span></Link>
    {playable ? <Seek track={item} others={others} bars={120} /> : <small>Browsers cannot play {item.ext.toUpperCase()} files</small>}
    <span>{sound?.bpm ? `${about(sound, "bpm")}${Math.round(sound.bpm)}` : ""}</span><span>{sound?.key && about(sound, "key") + sound.key}</span><span>{timeLabel(sound?.duration)}</span>
    <SelectButton item={item} name={titleOf(item)} />
  </li>;
}
