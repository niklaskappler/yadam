export const mainGroups = ["Fonts", "Presets", "Images", "Vectors", "Video", "Audio"];
export const usages = {
  "": "Not reviewed",
  commercial: "Commercial use",
  personal: "Personal use only",
  trial: "Trial",
  blocked: "Do not use",
};

export async function request(path, options) {
  const response = await fetch("/api/" + path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request failed.");
  return data;
}

export const post = (body) => ({
  method: "POST",
  ...(body && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
});

export const sourcePath = (id) => "sources/" + encodeURIComponent(id);

export function browseUrl(params) {
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value));
  return "/browse" + (query.size ? "?" + query : "");
}

export function sizeLabel(size) {
  for (const [unit, scale] of [["GB", 1024 ** 3], ["MB", 1024 ** 2], ["KB", 1024]]) {
    if (size >= scale) return (size / scale).toFixed(1) + " " + unit;
  }
  return size + " B";
}

const units = { Fonts: ["family", "families"], Presets: ["preset", "presets"], Images: ["image", "images"],
  Vectors: ["vector", "vectors"], Video: ["video", "videos"], Audio: ["sound", "sounds"], Files: ["file", "files"] };
export function countLabel(group, count) {
  const [one, many] = units[group] ?? ["asset", "assets"];
  return `${count.toLocaleString("en")} ${count === 1 ? one : many}`;
}

export function foundLabel(group, { matches, found = matches, sets = 0 }) {
  const packs = sets && group === "Presets" ? `${sets.toLocaleString("en")} ${sets === 1 ? "pack" : "packs"}, ` : "";
  return packs + countLabel(group, found);
}

export function contentsLabel(groups) {
  const parts = mainGroups.filter((group) => groups[group]).map((group) => countLabel(group, groups[group]));
  const files = otherCount(groups);
  return [...parts, ...(files ? [countLabel("Files", files)] : [])].join(", ");
}

export const otherCount = (groups) => Object.entries(groups)
  .reduce((sum, [group, count]) => mainGroups.includes(group) ? sum : sum + count, 0);

// Lightroom also uses .lrtemplate for export settings, filters and more. Only develop presets have a look to preview.
export const isPreset = (item) => !item.locked && (item.ext === "xmp" || (item.ext === "lrtemplate" && item.develop !== false));

export const displayName = (item) => ["xmp", "lrtemplate"].includes(item.ext)
  ? item.name.replace(/\.(xmp|lrtemplate)$/i, "").replaceAll("_", " ") : item.name;

export const selectionRef = (item) => item.family ? "family:" + item.family.key : item.set ? "set:" + item.set.id : item.id;

export const isExpired = (date) => Boolean(date) && date < new Date().toISOString().slice(0, 10);
