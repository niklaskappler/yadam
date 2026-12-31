import type { Browse, Counts, FontFamily, Group, MainGroup, PresetFile, Usage } from "./types";

export const mainGroups: MainGroup[] = ["Fonts", "Presets", "Images", "Vectors", "Design", "3D", "Video", "Audio", "Add-ons", "Templates", "Adobe"];
export const usages: Record<Usage, string> = {
  "": "Not reviewed",
  commercial: "Commercial use",
  personal: "Personal use only",
  trial: "Trial",
  blocked: "Do not use",
};

export async function request<Result = unknown>(path: string, options?: RequestInit): Promise<Result> {
  const response = await fetch("/api/" + path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request failed.");
  return data;
}

export const post = (body?: object): RequestInit => ({
  method: "POST",
  ...(body && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
});

export const messageOf = (error: unknown) => error instanceof Error ? error.message : String(error);

/** The text fields of a form. */
export function formFields(form: HTMLFormElement): Record<string, string> {
  return Object.fromEntries([...new FormData(form)].filter((entry): entry is [string, string] => typeof entry[1] === "string"));
}

export const sourcePath = (id: string) => "sources/" + encodeURIComponent(id);

export function browseUrl(params: Record<string, string | undefined>) {
  const query = new URLSearchParams(Object.entries(params).filter((entry): entry is [string, string] => Boolean(entry[1])));
  return "/browse" + (query.size ? "?" + query : "");
}

export function filesUrl(params: Record<string, string | undefined>) {
  return browseUrl(params).replace("/browse", "/files");
}

export function sizeLabel(size: number) {
  for (const [unit, scale] of [["GB", 1024 ** 3], ["MB", 1024 ** 2], ["KB", 1024]] as const) {
    if (size >= scale) return (size / scale).toFixed(1) + " " + unit;
  }
  return size + " B";
}

const units: Partial<Record<string, [one: string, many: string]>> = { Fonts: ["family", "families"], Presets: ["preset", "presets"], Images: ["image", "images"],
  Vectors: ["vector", "vectors"], Design: ["design file", "design files"], "3D": ["3D model", "3D models"], "Add-ons": ["add-on", "add-ons"], Video: ["video", "videos"], Audio: ["sound", "sounds"], Templates: ["website", "websites"], Adobe: ["project file", "project files"], Pages: ["page", "pages"], Files: ["file", "files"], Entries: ["entry", "entries"], Originals: ["original", "originals"], Versions: ["version", "versions"], Other: ["other file", "other files"] };
export function countLabel(group: string, count: number) {
  const [one, many] = units[group] ?? ["asset", "assets"];
  return `${count.toLocaleString("en")} ${count === 1 ? one : many}`;
}

export function foundLabel(group: string, { found, sets }: Pick<Browse, "found" | "sets">) {
  const packs = sets && ["Presets", "3D"].includes(group) ? `${sets.toLocaleString("en")} ${sets === 1 ? "pack" : "packs"}, ` : "";
  return packs + countLabel(group, found);
}

export function contentsLabel(groups: Counts) {
  const parts = mainGroups.filter((group) => groups[group]).map((group) => countLabel(group, groups[group] ?? 0));
  const files = otherCount(groups);
  return [...parts, ...(files ? [countLabel(parts.length ? "Other" : "Files", files)] : [])].join(", ");
}

export const isMainGroup = (group: string): group is MainGroup => (mainGroups as string[]).includes(group);
export const otherCount = (groups: Counts) => (Object.entries(groups) as [Group, number][])
  .reduce((sum, [group, count]) => isMainGroup(group) ? sum : sum + count, 0);

// Lightroom also uses .lrtemplate for export settings, filters and more. Only develop presets have a look to preview.
export const isLut = ({ ext }: Pick<PresetFile, "ext">) => ["cube", "3dl"].includes(ext);
export const isPreset = (item: Omit<PresetFile, "size">) => !item.locked && (item.ext === "xmp" || isLut(item) || (item.ext === "lrtemplate" && item.develop !== false));

export const displayName = (item: Pick<PresetFile, "name" | "ext">) => ["xmp", "lrtemplate", "cube", "3dl"].includes(item.ext)
  ? item.name.replace(/\.(xmp|lrtemplate|cube|3dl)$/i, "").replaceAll("_", " ") : item.name;

/** Anything that can be collected: an asset, a font family, a whole pack or a template. */
export interface Selectable {
  id?: string;
  family?: Pick<FontFamily, "key">;
  set?: { id: string };
  project?: { id: string };
}
export const selectionRef = (item: Selectable) => item.family ? "family:" + item.family.key : item.set ? "set:" + item.set.id : item.project ? "project:" + item.project.id : item.id ?? "";

export const dateLabel = (date: string) => date && new Date(date).toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" });

export const isExpired = (date?: string) => date !== undefined && date !== "" && date < new Date().toISOString().slice(0, 10);
