"use client";

import Link from "next/link";
import { createContext, type ReactNode, type RefObject, useContext, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { FavoriteButton } from "./collections";
import type { FileItem } from "./types";
import { soundUrl, timeLabel, titleOf } from "./sound-labels";
import { Waveform } from "./waveform";

export type Track = Pick<FileItem, "id" | "name" | "sound">;
/** Longer sounds are music, so the next one follows. Effects are played one at a time. */
const MUSIC = 60;

interface Player {
  track: Track | null;
  playing: boolean;
  error: string;
  /** Plays a sound, from a place between 0 and 1 if one is given. The others are what comes before and after. */
  play: (track: Track, others?: Track[], from?: number) => void;
  toggle: () => void;
  seek: (seconds: number) => void;
  step: (by: number) => void;
  close: () => void;
  canStep: (by: number) => boolean;
  /** Players on the page tell when they show the current sound. */
  setInView: (id: symbol, inView: boolean) => void;
  time: Clock;
}

interface Clock {
  subscribe: (listener: () => void) => () => void;
  now: () => number;
  /** The length in seconds, or 0 while it is not known. */
  length: () => number;
}

const PlayerContext = createContext<Player | null>(null);

export function usePlayer() {
  const player = useContext(PlayerContext);
  if (!player) throw new Error("usePlayer needs a PlayerProvider.");
  return player;
}

/** One sound element for the whole app, so it goes on playing from page to page. */
export function PlayerProvider({ children }: { children: ReactNode }) {
  const audio = useRef<HTMLAudioElement>(null);
  const [track, setTrack] = useState<Track | null>(null);
  const [queue, setQueue] = useState<Track[]>([]);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState("");
  const [shown, setShown] = useState<ReadonlySet<symbol>>(() => new Set());
  const start = useRef(0);
  // The time changes many times a second. Only what shows it is drawn again.
  const [time] = useState<Clock>(() => ({
    subscribe: (listener) => {
      const element = audio.current;
      if (!element) return () => {};
      const events = ["timeupdate", "seeking", "loadedmetadata", "emptied"];
      let frame = 0;
      const tick = () => { listener(); frame = element.paused ? 0 : requestAnimationFrame(tick); };
      const run = () => { if (!frame) tick(); };
      for (const name of events) element.addEventListener(name, listener);
      element.addEventListener("play", run);
      if (!element.paused) run();
      return () => {
        cancelAnimationFrame(frame);
        for (const name of events) element.removeEventListener(name, listener);
        element.removeEventListener("play", run);
      };
    },
    now: () => audio.current?.currentTime ?? 0,
    length: () => { const length = audio.current?.duration ?? 0; return Number.isFinite(length) ? length : 0; },
  }));

  const place = queue.findIndex(({ id }) => id === track?.id);
  const resume = () => audio.current!.play().catch((failure: Error) => { if (failure.name !== "AbortError") setError("This sound could not be played."); });
  function play(next: Track, others?: Track[], from?: number) {
    const element = audio.current!;
    if (others) setQueue(others);
    setError("");
    if (next.id !== track?.id) {
      setTrack(next);
      start.current = from ?? 0;
      element.src = "/api/preview/" + next.id;
    } else if (from !== undefined && element.duration) element.currentTime = from * element.duration;
    resume();
  }
  const toggle = () => { if (audio.current!.paused) resume(); else audio.current!.pause(); };
  const canStep = (by: number) => place >= 0 && Boolean(queue[place + by]);
  const step = (by: number) => {
    // Like on every player, the first step back goes to the beginning.
    if (by < 0 && (audio.current!.currentTime > 3 || !canStep(by))) audio.current!.currentTime = 0;
    else if (canStep(by)) play(queue[place + by]);
  };
  const seek = (seconds: number) => { audio.current!.currentTime = seconds; };
  function close() {
    audio.current!.pause();
    audio.current!.removeAttribute("src");
    audio.current!.load();
    setTrack(null);
    setError("");
  }
  const [setInView] = useState(() => (id: symbol, inView: boolean) => setShown((current) => {
    if (current.has(id) === inView) return current;
    const next = new Set(current);
    if (inView) next.add(id); else next.delete(id);
    return next;
  }));

  const controls = { toggle, step, seek };
  const latest = useRef(controls);
  useEffect(() => { latest.current = controls; });
  useEffect(() => {
    function press(event: KeyboardEvent) {
      if (event.key !== " " || event.defaultPrevented || !audio.current?.src || (event.target as HTMLElement).closest("a, button, input, textarea, select, summary, video, pre, dialog")) return;
      event.preventDefault();
      latest.current.toggle();
    }
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, []);
  useEffect(() => {
    // Shows the sound on the lock screen, and makes the keys on a keyboard or headphones work.
    if (!("mediaSession" in navigator)) return;
    navigator.mediaSession.metadata = track && new MediaMetadata({ title: titleOf(track), artist: track.sound?.artist, album: track.sound?.album,
      artwork: track.sound?.art ? [{ src: "/api/thumbnail/" + track.id }] : [] });
    const actions: [MediaSessionAction, () => void][] = [["play", () => latest.current.toggle()], ["pause", () => latest.current.toggle()],
      ["previoustrack", () => latest.current.step(-1)], ["nexttrack", () => latest.current.step(1)]];
    for (const [name, action] of actions) navigator.mediaSession.setActionHandler(name, track && action);
  }, [track]);

  return <PlayerContext.Provider value={{ track, playing, error, play, toggle, seek, step, close, canStep, setInView, time }}>
    {children}
    <audio ref={audio} hidden preload="metadata" onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
      onLoadedMetadata={(event) => { if (start.current) event.currentTarget.currentTime = start.current * event.currentTarget.duration; start.current = 0; }}
      onError={() => { if (track) setError("This sound could not be played."); }}
      onEnded={(event) => { if (event.currentTarget.duration >= MUSIC && canStep(1)) step(1); }} />
    {track && !shown.size && <MiniPlayer track={track} />}
  </PlayerContext.Provider>;
}

/** While this element shows the current sound, the small player at the bottom is not needed. */
export function useShowsPlayer(ref: RefObject<Element | null>, id: string) {
  const { track, setInView } = usePlayer();
  const current = track?.id === id;
  useEffect(() => {
    if (!current || !ref.current) return;
    const own = Symbol(id);
    // The bar at the top covers what is behind it.
    const observer = new IntersectionObserver(([entry]) => setInView(own, entry.isIntersecting), { rootMargin: "-80px 0px 0px 0px", threshold: .5 });
    observer.observe(ref.current);
    return () => { observer.disconnect(); setInView(own, false); };
  }, [current, id, ref, setInView]);
}

export function PlayButton({ track, others }: { track: Track; others?: Track[] }) {
  const player = usePlayer();
  const playing = player.track?.id === track.id && player.playing;
  return <button type="button" className="play" aria-label={`${playing ? "Pause" : "Play"} ${titleOf(track)}`}
    onClick={() => player.track?.id === track.id ? player.toggle() : player.play(track, others ?? [track])}><i data-playing={playing || undefined} /></button>;
}

/** The current place in seconds, or 0 for sounds that are not playing. */
function useTime(active: boolean) {
  const { time } = usePlayer();
  return useSyncExternalStore(active ? time.subscribe : quiet, () => active ? time.now() : 0, () => 0);
}
const quiet = () => () => {};

/** Sounds that were not measured tell their length once they are loaded. */
function useLength(track: Track, active: boolean) {
  const { time } = usePlayer();
  const loaded = useSyncExternalStore(active ? time.subscribe : quiet, () => active ? time.length() : 0, () => 0);
  return track.sound?.duration || loaded;
}

export function Seek({ track, others, bars }: { track: Track; others?: Track[]; bars?: number }) {
  const player = usePlayer();
  const active = player.track?.id === track.id;
  const now = useTime(active);
  const length = useLength(track, active);
  const done = length ? Math.min(1, now / length) : 0;
  return <span className="seek">
    <Waveform peaks={track.sound?.peaks ?? ""} bars={bars} done={done} />
    {length > 0 && <input type="range" min={0} max={length} step={length / 1000} value={Math.min(now, length)} aria-label={`Position in ${titleOf(track)}`} aria-valuetext={`${timeLabel(now)} of ${timeLabel(length)}`}
      onChange={(event) => active ? player.seek(Number(event.target.value)) : player.play(track, others ?? [track], Number(event.target.value) / length)} />}
  </span>;
}

export function Elapsed({ track }: { track: Track }) {
  const { track: current } = usePlayer();
  return <time>{timeLabel(useTime(current?.id === track.id))}</time>;
}

export function Length({ track }: { track: Track }) {
  const { track: current } = usePlayer();
  return <time>{timeLabel(useLength(track, current?.id === track.id) || null)}</time>;
}

export function Cover({ track }: { track: Track }) {
  const [failed, setFailed] = useState(false);
  return <span className="cover">{track.sound?.art && !failed ? <img src={"/api/thumbnail/" + track.id} alt="" loading="lazy" draggable={false} onError={() => setFailed(true)} />
    : <Waveform peaks={track.sound?.peaks ?? ""} bars={5} done={0} />}</span>;
}

function MiniPlayer({ track }: { track: Track }) {
  const { step, canStep, close, error } = usePlayer();
  return <section className="mini-player" aria-label="Player">
    <Link href={soundUrl(track.id)} className="mini-title"><Cover track={track} /><span><strong>{titleOf(track)}</strong><small>{error || track.sound?.artist || track.sound?.genre.join(", ")}</small></span></Link>
    <div className="mini-controls">
      <button type="button" aria-label="Previous sound" onClick={() => step(-1)}>⏮&#xFE0E;</button><PlayButton track={track} />
      <button type="button" aria-label="Next sound" disabled={!canStep(1)} onClick={() => step(1)}>⏭&#xFE0E;</button></div>
    <span className="mini-time"><Elapsed track={track} /> / <Length track={track} /></span>
    <Seek track={track} bars={120} />
    <FavoriteButton item={{ id: track.id }} name={titleOf(track)} />
    <button type="button" className="select-button" aria-label="Close player" onClick={close}>×</button>
  </section>;
}
