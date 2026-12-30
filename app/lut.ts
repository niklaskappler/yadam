// Lookup tables for color: for each color that goes in, they hold the color that comes out.

export interface Lut {
  /** Entries along each edge of the cube, or 0 if there is only a curve for each channel. */
  size: number;
  /** Red changes fastest, then green, then blue. */
  cube: Float32Array;
  /** Curves for red, green and blue, which apply before the cube. Three values for each step. */
  curves: Float32Array;
  low: number[];
  high: number[];
}

const largest = 129;
const numbers = (line: string) => line.trim().split(/\s+/).map(Number);

export function parseCube(text: string): Lut {
  const [low, high] = [[0, 0, 0], [1, 1, 1]];
  let [size, steps] = [0, 0];
  const values: number[] = [];
  for (const raw of text.split(/\r\n?|\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    if (/^[-+.\d]/.test(line)) {
      const row = numbers(line);
      if (row.length < 3 || !row.slice(0, 3).every(Number.isFinite)) throw new Error("This LUT is damaged.");
      values.push(row[0], row[1], row[2]);
      continue;
    }
    const [name, ...rest] = line.split(/\s+/);
    if (name === "LUT_3D_SIZE") size = Number(rest[0]);
    else if (name === "LUT_1D_SIZE") steps = Number(rest[0]);
    else if (name === "DOMAIN_MIN") low.splice(0, 3, ...rest.slice(0, 3).map(Number));
    else if (name === "DOMAIN_MAX") high.splice(0, 3, ...rest.slice(0, 3).map(Number));
    else if (/^LUT_[13]D_INPUT_RANGE$/.test(name)) { low.fill(Number(rest[0])); high.fill(Number(rest[1])); }
  }
  const valid = Number.isInteger(size) && Number.isInteger(steps) && size >= 0 && size <= largest && steps >= 0 && steps <= 65536 && (size > 1 || steps > 1)
    && [0, 1, 2].every((channel) => high[channel] > low[channel]);
  if (!valid || values.length < (steps + size ** 3) * 3) throw new Error("This LUT is damaged.");
  return { size, curves: Float32Array.from(values.slice(0, steps * 3)), cube: Float32Array.from(values.slice(steps * 3, (steps + size ** 3) * 3)), low, high };
}

/** The format of Autodesk apps: whole numbers, and blue changes fastest. */
export function parse3dl(text: string): Lut {
  const rows = text.split(/\r\n?|\n/).filter((line) => /^\s*\d/.test(line)).map(numbers);
  // The first line lists the steps of the input, not a color.
  const colors = rows.filter((row) => row.length === 3);
  const size = Math.round(Math.cbrt(colors.length));
  if (size < 2 || size > largest || size ** 3 !== colors.length || !colors.every((row) => row.every(Number.isFinite))) throw new Error("This LUT is damaged.");
  let most = 0;
  for (const row of colors) most = Math.max(most, ...row);
  // The number of bits is not written down, but the brightest color tells it.
  const scale = 2 ** Math.max(8, Math.ceil(Math.log2(most + 1))) - 1;
  const cube = new Float32Array(size ** 3 * 3);
  colors.forEach((row, index) => {
    const [red, green, blue] = [Math.floor(index / size ** 2), Math.floor(index / size) % size, index % size];
    cube.set(row.map((value) => value / scale), (red + green * size + blue * size ** 2) * 3);
  });
  return { size, cube, curves: new Float32Array(), low: [0, 0, 0], high: [1, 1, 1] };
}

export function applyLut(source: Uint8ClampedArray, target: Uint8ClampedArray, { size, cube, curves, low, high }: Lut) {
  const steps = curves.length / 3;
  // A photo has only 256 levels, so the curves are worked out once.
  const levels = [0, 1, 2].map((channel) => Float32Array.from({ length: 256 }, (_, byte) => {
    const place = Math.min(1, Math.max(0, (byte / 255 - low[channel]) / (high[channel] - low[channel])));
    if (!steps) return place;
    const at = place * (steps - 1);
    const under = Math.min(steps - 2, Math.floor(at));
    return curves[under * 3 + channel] + (curves[(under + 1) * 3 + channel] - curves[under * 3 + channel]) * (at - under);
  }));
  const last = size - 1;
  for (let index = 0; index < source.length; index += 4) {
    const [red, green, blue] = [levels[0][source[index]], levels[1][source[index + 1]], levels[2][source[index + 2]]];
    target[index + 3] = source[index + 3];
    if (!size) {
      target[index] = red * 255;
      target[index + 1] = green * 255;
      target[index + 2] = blue * 255;
      continue;
    }
    const [r, g, b] = [Math.min(1, Math.max(0, red)) * last, Math.min(1, Math.max(0, green)) * last, Math.min(1, Math.max(0, blue)) * last];
    const [r0, g0, b0] = [Math.min(last - 1, Math.floor(r)), Math.min(last - 1, Math.floor(g)), Math.min(last - 1, Math.floor(b))];
    const [x, y, z] = [r - r0, g - g0, b - b0];
    const corner = (r0 + g0 * size + b0 * size * size) * 3;
    const [up, back] = [size * 3, size * size * 3];
    // The color lies between eight entries of the table.
    for (let channel = 0; channel < 3; channel++) {
      const at = corner + channel;
      const front = (cube[at] * (1 - x) + cube[at + 3] * x) * (1 - y) + (cube[at + up] * (1 - x) + cube[at + up + 3] * x) * y;
      const behind = (cube[at + back] * (1 - x) + cube[at + back + 3] * x) * (1 - y) + (cube[at + back + up] * (1 - x) + cube[at + back + up + 3] * x) * y;
      target[index + channel] = (front + (behind - front) * z) * 255;
    }
  }
}
