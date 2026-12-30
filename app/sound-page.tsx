"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { browseUrl, messageOf, request, sizeLabel } from "./api";
import { TagEditor, Versions } from "./asset-dialog";
import { FavoriteButton, SelectButton, SelectionBar } from "./collections";
import { Cover, Elapsed, Length, PlayButton, Seek, usePlayer, useShowsPlayer } from "./player";
import { SourceFacts } from "./rights";
import { SoundDialog } from "./sound-dialog";
import { about, categories, facetTitles, soundUrl, timeLabel, titleOf } from "./sound-labels";
import type { AssetDetail, Sound } from "./types";
import { useWorkspace } from "./workspace-state";

export function SoundPage({ id }: { id: string }) {
  const { revision, refresh, moveToTrash } = useWorkspace();
  const player = usePlayer();
  const router = useRouter();
  const [detail, setDetail] = useState<AssetDetail | null>(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  useEffect(() => {
    let active = true;
    request<AssetDetail>("assets/" + id).then((result) => { if (active) setDetail(result); }).catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [id, revision]);

  if (!detail?.sound) return <main className="page"><p role="status">{error || (detail ? "This is not a sound." : "Loading…")}</p></main>;
  const { sound } = detail;
  return <main className="page sound-page">
    <header className="sound-heading">
      <div><p className="trail"><Link href={browseUrl({ group: "Audio" })}>Audio</Link></p>
        <h1 className="display">{titleOf(detail)}</h1>
        <p className="lead">{[sound.artist, sound.album, sound.year].filter(Boolean).join(", ")}</p>
        <div className="button-row">
          <a className="button solid" href={"/api/download/" + id}>Download</a>
          <FavoriteButton item={{ id }} name={detail.name} /><SelectButton item={{ id }} name={detail.name} />
          <button type="button" className="button" onClick={() => setEditing(true)}>Edit details</button>
          <button type="button" className="button" onClick={async () => {
            try { if ((await moveToTrash([id])).items.length) { if (player.track?.id === id) player.close(); router.push(browseUrl({ group: "Audio" })); } } catch (failure) { setError(messageOf(failure)); }
          }}>Move to trash</button></div>
        {error && <p role="status">{error}</p>}</div>
      {sound.art && <Cover track={detail} />}
    </header>
    {detail.preview === "audio" ? <LargePlayer detail={detail} /> : <p className="hint">Browsers cannot play {detail.ext.toUpperCase()} files. Download it to listen.</p>}
    <div className="sound-details">
      <section><h2>Sound</h2><Facts sound={sound} />
        {sound.measured.length > 0 && <p className="hint">≈ was measured and can be off, most often by half or double the tempo, or a related key. Edit the details to correct it.</p>}</section>
      <section><h2>Categories</h2><dl className="sound-categories">{categories.map((name) => <div key={name}><dt>{facetTitles[name]}</dt>
        <dd>{sound[name].map((value) => <Link key={value} className="button" href={browseUrl({ group: "Audio", [name]: value })}>{value}</Link>)}
          {!sound[name].length && <button type="button" className="text-button" onClick={() => setEditing(true)}>Add</button>}</dd></div>)}</dl></section>
      <section><h2>File</h2>
        <p>{detail.ext.toUpperCase()}, {sizeLabel(detail.size)}</p>
        <SourceFacts source={detail.source} folder={detail.folder} path={detail.archivePath} collections={detail.collections} onSaved={refresh} />
        {detail.versions.length > 0 && <Versions detail={detail} onOpen={(version) => router.push(soundUrl(version.id))} onSaved={refresh} />}
        <TagEditor key={detail.id} item={detail} onSaved={refresh} /></section>
    </div>
    {editing && <SoundDialog id={id} sound={sound} onClose={() => setEditing(false)} onDone={() => { setEditing(false); refresh(); }} />}
    <SelectionBar />
  </main>;
}

function LargePlayer({ detail }: { detail: AssetDetail }) {
  const box = useRef<HTMLDivElement>(null);
  const { track, error } = usePlayer();
  useShowsPlayer(box, detail.id);
  // Coming from a list, the sounds before and after it stay what they were.
  return <div ref={box} className="large-player"><PlayButton track={detail} /><Elapsed track={detail} /><Seek track={detail} /><Length track={detail} />
    {track?.id === detail.id && error && <p role="status">{error}</p>}</div>;
}

function Facts({ sound }: { sound: Sound }) {
  const facts = { Length: sound.duration !== null && timeLabel(sound.duration), Tempo: sound.bpm && `${about(sound, "bpm")}${sound.bpm} BPM`, Key: sound.key && about(sound, "key") + sound.key,
    Loudness: sound.loudness !== null && `${sound.loudness} LUFS` };
  if (!Object.values(facts).some(Boolean)) return <p>Not measured yet. This happens while Yadam is open in a browser on a computer. Very large files are left out.</p>;
  return <dl className="facts">{Object.entries(facts).map(([label, value]) => value && <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
}
