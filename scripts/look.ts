import sharp, { type Sharp } from "sharp";

export const colors = ["red", "orange", "yellow", "green", "teal", "blue", "purple", "pink", "brown", "black", "gray", "white"] as const;
export type Color = typeof colors[number];

export interface Look {
  /** The share of each main color, from 0 to 1. */
  colors: Partial<Record<Color, number>>;
  /** The picture reduced to 8 × 8 fields, for comparing pictures. */
  layout: string;
  /** A small WebP, or null if the original is small enough. */
  thumbnail: string | null;
}

/** Enough for a tile on a screen with a high resolution. */
const EDGE = 720;
const SMALL_FILE = 150 * 1024;
const SMALLEST_SHARE = .04;

/** Oklab matches how people see: equal distances look about equally different. */
export function toOklab(red: number, green: number, blue: number): [lightness: number, a: number, b: number] {
  const linear = (value: number) => value <= 10.31475 ? value / 3294.6 : ((value / 255 + .055) / 1.055) ** 2.4;
  const [r, g, b] = [linear(red), linear(green), linear(blue)];
  const l = Math.cbrt(.4122214708 * r + .5363325363 * g + .0514459929 * b);
  const m = Math.cbrt(.2119034982 * r + .6806995451 * g + .1073969566 * b);
  const s = Math.cbrt(.0883024619 * r + .2817188376 * g + .6299787005 * b);
  return [.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s,
    .0259040371 * l + .7827717662 * m - .808675766 * s];
}

export function nameColor(red: number, green: number, blue: number): Color {
  const [lightness, a, b] = toOklab(red, green, blue);
  const strength = Math.hypot(a, b);
  if (lightness < .22) return "black";
  if (strength < .035) return lightness > .92 ? "white" : lightness < .3 ? "black" : "gray";
  const hue = (Math.atan2(b, a) * 180 / Math.PI + 360) % 360;
  if (hue < 15 || hue >= 325) return lightness > .55 || hue >= 325 && hue < 345 ? "pink" : "red";
  if (hue < 42) return lightness > .75 ? "pink" : lightness < .42 ? "brown" : "red";
  if (hue < 80) return lightness < .6 ? "brown" : "orange";
  if (hue < 118) return lightness < .5 ? "brown" : "yellow";
  if (hue < 165) return "green";
  if (hue < 215) return "teal";
  return hue < 285 ? "blue" : "purple";
}

async function pixels(image: Sharp, edge: number, options: { alpha: boolean }) {
  const small = image.clone().resize(edge, edge, { fit: "fill" }).toColourspace("srgb");
  // An icon on a transparent background has the colors of the icon. For its layout, it is seen on white.
  return (options.alpha ? small.ensureAlpha() : small.flatten({ background: "#fff" }).removeAlpha()).raw().toBuffer({ resolveWithObject: true });
}

export async function describePicture(data: Buffer): Promise<Look> {
  const image = sharp(data, { limitInputPixels: 300_000_000 }).autoOrient().timeout({ seconds: 60 });
  const { width = 0, height = 0, format, pages = 1 } = await image.metadata();
  // Reducing a large picture once makes everything after it fast.
  const base = sharp(await image.clone().resize(EDGE, EDGE, { fit: "inside", withoutEnlargement: format !== "svg" }).png({ compressionLevel: 1 }).toBuffer());

  const counts: Partial<Record<Color, number>> = {};
  let visible = 0;
  const { data: raster } = await pixels(base, 48, { alpha: true });
  for (let at = 0; at < raster.length; at += 4) {
    if (raster[at + 3] < 128) continue;
    const name = nameColor(raster[at], raster[at + 1], raster[at + 2]);
    counts[name] = (counts[name] ?? 0) + 1;
    visible++;
  }
  const shares = Object.entries(counts).map(([name, count]) => [name, Math.round(count / visible * 100) / 100] as const).filter(([, share]) => share >= SMALLEST_SHARE);

  const { data: fields, info } = await pixels(base, 8, { alpha: false });
  const layout = Buffer.alloc(192);
  for (let field = 0; field < 64; field++) {
    const at = field * info.channels;
    const [lightness, a, b] = toOklab(fields[at], fields[at + 1], fields[at + 2]);
    [lightness * 200, 128 + a * 400, 128 + b * 400].forEach((value, index) => { layout[field * 3 + index] = Math.max(0, Math.min(255, Math.round(value))); });
  }

  // Vectors stay sharp at any size, and a small preview would stop an animation.
  const useful = format !== "svg" && pages === 1 && (Math.max(width, height) > EDGE * 1.5 || data.length > SMALL_FILE);
  const thumbnail = useful ? await base.webp({ quality: 80 }).toBuffer() : null;
  return { colors: Object.fromEntries(shares), layout: layout.toString("base64"), thumbnail: thumbnail && thumbnail.length < data.length ? thumbnail.toString("base64") : null };
}
