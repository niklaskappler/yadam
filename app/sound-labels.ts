import type { FileItem, Sound, SoundFacet } from "./types";

export const soundUrl = (id: string) => "/sounds/" + encodeURIComponent(id);

export const titleOf = ({ name, sound }: Pick<FileItem, "name" | "sound">) => sound?.title || name.replace(/\.[^.]+$/, "");

export function timeLabel(seconds?: number | null) {
  if (seconds === undefined || seconds === null) return "–:––";
  const whole = Math.floor(seconds);
  const [hours, minutes, rest] = [Math.floor(whole / 3600), Math.floor(whole / 60) % 60, whole % 60];
  return `${hours ? hours + ":" + String(minutes).padStart(2, "0") : minutes}:${String(rest).padStart(2, "0")}`;
}

/** Measured values are good estimates, so they are marked. */
export const about = (sound: Sound, field: "bpm" | "key") => sound.measured.includes(field) ? "≈ " : "";

export const facetTitles: Record<SoundFacet, string> = { genre: "Genre", mood: "Mood", instrument: "Instrument", theme: "Theme", tempo: "Tempo", key: "Key", length: "Length" };
export const categories = ["genre", "mood", "instrument", "theme"] as const;
