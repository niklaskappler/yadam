"use client";

import { useEffect, useRef, useState } from "react";
import { request } from "./api";
import { type Look, SplitView } from "./preset-preview";
import type { Browse, FileItem } from "./types";

interface Footage {
  url: string;
  name: string;
  /** In the library, or empty for a file that was only opened here. */
  id: string;
}

// Every frame is computed anew, so it has to stay small enough to play smoothly.
const maxWidth = 800;
// The chosen video carries over to the next LUT.
let lastFootage: Footage | null = null;

export function LutVideo({ look, hint }: { look: Look; hint: string }) {
  const [videos, setVideos] = useState<FileItem[] | null>(null);
  const [footage, setFootage] = useState(lastFootage);
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);

  function choose(next: Footage) {
    if (lastFootage && !lastFootage.id) URL.revokeObjectURL(lastFootage.url);
    lastFootage = next;
    setFootage(next);
    setError("");
  }
  const fromLibrary = ({ id, name }: FileItem) => choose({ id, name, url: "/api/preview/" + id });

  useEffect(() => {
    let active = true;
    request<Browse>("assets?group=Video&extras=1").then(({ items }) => {
      if (!active) return;
      const playable = items.filter((item): item is FileItem => !item.family && !item.set && !item.project && !item.models && item.preview === "video");
      setVideos(playable);
      if (!lastFootage && playable.length) fromLibrary(playable[Math.floor(Math.random() * playable.length)]);
    }).catch(() => { if (active) setVideos([]); });
    return () => { active = false; };
  }, []);

  const others = videos?.filter(({ id }) => id !== footage?.id) ?? [];
  return <>
    {footage ? <Player key={footage.url} footage={footage} look={look} onError={() => setError("This browser cannot play this video. Try an MP4 file.")} />
      : <div className="lut-empty"><p>{videos ? "There is no video in your library yet. Choose one from your computer." : "Loading…"}</p></div>}
    <div className="preset-bar">
      <p>{error || (footage ? footage.name : "")}<span>{hint}</span></p>
      <div className="button-row">
        {others.length > 0 && <button type="button" className="button" onClick={() => {
          const at = videos!.findIndex(({ id }) => id === footage?.id);
          fromLibrary(videos![(at + 1) % videos!.length]);
        }}>Next video</button>}
        <button type="button" className="button" onClick={() => input.current!.click()}>Use your video</button>
        <input ref={input} type="file" accept="video/*" hidden onChange={(event) => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (file) choose({ id: "", name: file.name, url: URL.createObjectURL(file) });
        }} />
      </div>
    </div>
  </>;
}

function Player({ footage, look, onError }: { footage: Footage; look: Look; onError: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ width: 16, height: 9 });
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    const player = video.current!;
    const context = canvas.current!.getContext("2d", { willReadFrequently: true })!;
    let request = 0;
    const draw = () => {
      const { width, height } = context.canvas;
      if (player.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || width < 32) return;
      context.drawImage(player, 0, 0, width, height);
      const frame = context.getImageData(0, 0, width, height);
      look(frame.data, frame.data, width);
      context.putImageData(frame, 0, 0);
    };
    const next = () => { draw(); request = player.requestVideoFrameCallback(next); };
    draw();
    request = player.requestVideoFrameCallback(next);
    return () => player.cancelVideoFrameCallback(request);
  }, [look, size]);

  return <SplitView width={size.width} height={size.height} name="With LUT"
    before={<video ref={video} className="xmp-before" src={footage.url} muted loop playsInline autoPlay aria-label="Video before applying the LUT"
      onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onError={onError}
      onLoadedMetadata={({ currentTarget: { videoWidth, videoHeight } }) => {
        if (!videoWidth) { onError(); return; }
        const scale = Math.min(1, maxWidth / videoWidth, maxWidth / videoHeight);
        setSize({ width: Math.round(videoWidth * scale), height: Math.round(videoHeight * scale) });
      }} />}
    after={<canvas ref={canvas} width={size.width} height={size.height} aria-label="Video with the LUT applied" />}>
    <button type="button" className="text-button" onClick={() => playing ? video.current!.pause() : video.current!.play().catch(onError)}>{playing ? "Pause" : "Play"}</button>
  </SplitView>;
}
