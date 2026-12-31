// Finds the files a 3D model refers to. It knows nothing about browsers, so tests can run it.
import type { ModelPart } from "./types.ts";

/** Stands in for the folder of a model, because its files have no addresses that match their paths. */
export const FOLDER = "yadam-model:/";

function clean(path: string) {
  const parts: string[] = [];
  for (const part of path.replaceAll("\\", "/").split("/")) {
    if (part === "..") parts.pop();
    else if (part && part !== ".") parts.push(part);
  }
  return parts.join("/").toLowerCase();
}

function decode(value: string) {
  try { return decodeURIComponent(value); } catch { return value; }
}

/** The file at this address. Many models still name the folder on the computer they were made on, so the name alone can decide. */
export function findPart(parts: ModelPart[], model: string, address: string) {
  const wanted = decode(address.startsWith(FOLDER) ? address.slice(FOLDER.length) : address);
  const folder = model.slice(0, model.lastIndexOf("/") + 1);
  const exact = clean(folder + wanted);
  const found = parts.find(({ path }) => clean(path) === exact);
  if (found) return found;
  const name = clean(wanted).split("/").at(-1);
  if (!name) return undefined;
  const near = clean(folder).split("/");
  const shared = (path: string) => {
    const place = clean(path).split("/");
    const end = near.findIndex((part, index) => part !== place[index]);
    return end < 0 ? near.length : end;
  };
  return parts.filter(({ path }) => clean(path).split("/").at(-1) === name).sort((left, right) => shared(right.path) - shared(left.path))[0];
}

const units: Partial<Record<string, string>> = { glb: "m", gltf: "m", stl: "mm", "3mf": "mm" };

/** Only some formats say what one unit is. */
export function dimensions(size: [number, number, number], ext: string) {
  const label = (value: number) => value.toLocaleString("en", { maximumSignificantDigits: 3 });
  return `${size.map(label).join(" × ")} ${units[ext] ?? "units"}`;
}
