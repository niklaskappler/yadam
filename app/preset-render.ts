import { colorNames, type Curve, type Curves, curveKeys, gradeKeys, isMonochrome, ranges, type Settings } from "./xmp-settings.ts";

type Get = (key: string, fallback?: number) => number;
type Color = [red: number, green: number, blue: number];

const clamp = (value: number) => Math.min(1, Math.max(0, value));
const luma = (r: number, g: number, b: number) => .2126 * r + .7152 * g + .0722 * b;

function curveTable(points?: Curve) {
  return Float32Array.from({ length: 256 }, (_, value) => {
    if (!points?.length) return value / 255;
    const index = points.findIndex(([input]) => input >= value);
    if (index <= 0) return points[index === 0 ? 0 : points.length - 1][1] / 255;
    const [x0, y0] = points[index - 1];
    const [x1, y1] = points[index];
    return (y0 + (y1 - y0) * (value - x0) / (x1 - x0)) / 255;
  });
}

function exposureTable(exposure: number) {
  return Float32Array.from({ length: 256 }, (_, byte) => {
    const value = byte / 255;
    const linear = (value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4) * exposure;
    return linear <= .0031308 ? linear * 12.92 : 1.055 * linear ** (1 / 2.4) - .055;
  });
}

function hueOf(r: number, g: number, b: number, max: number, range: number) {
  const turn = r === max ? (g - b) / range : g === max ? 2 + (b - r) / range : 4 + (r - g) / range;
  return (turn * 60 + 360) % 360;
}

function hueChannel(hue: number, light: number, saturation: number, offset: number) {
  const angle = (offset + hue / 30) % 12;
  const amount = saturation * Math.min(light, 1 - light);
  return light - amount * Math.max(-1, Math.min(angle - 3, 9 - angle, 1));
}

function mixColors(r: number, g: number, b: number, ramp: number[][]): Color {
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const range = max - min;
  if (range < .002) return [r, g, b];
  const hue = hueOf(r, g, b, max, range);
  const light = (max + min) / 2;
  const saturation = range / (1 - Math.abs(2 * light - 1));
  const [shift, sat, lum] = ramp[Math.round(hue) % 360];
  const h = (hue + shift + 360) % 360;
  const s = clamp(saturation * (1 + sat));
  const l = clamp(light + lum * saturation);
  return [hueChannel(h, l, s, 0), hueChannel(h, l, s, 8), hueChannel(h, l, s, 4)];
}

function mixerRamp(get: Get) {
  const hues = [0, 30, 60, 120, 180, 240, 275, 315, 360];
  const values = colorNames.map((name) => [
    get("HueAdjustment" + name) * .45,
    get("SaturationAdjustment" + name) / 100,
    get("LuminanceAdjustment" + name) / 260,
  ]);
  if (!values.some((row) => row.some(Boolean))) return null;
  values.push(values[0]);
  return Array.from({ length: 360 }, (_, hue) => {
    const index = hues.findIndex((anchor) => anchor > hue);
    const mix = (hue - hues[index - 1]) / (hues[index] - hues[index - 1]);
    return values[index - 1].map((left, channel) => left + mix * (values[index][channel] - left));
  });
}

function gradingRamp(get: Get) {
  const colors = ranges.map((range) => {
    const [hue, strength, lightness] = gradeKeys(range).map((key) => get(key));
    const saturation = strength / 100;
    const light = lightness / 300;
    return [0, 8, 4].map((offset) => (hueChannel(hue, .5, saturation, offset) - .5) * .48 + light);
  });
  const balance = get("SplitToningBalance") / 200;
  const blend = .65 - get("ColorGradeBlending", 50) / 250;
  return Array.from({ length: 256 }, (_, byte) => {
    const tonalPosition = clamp(byte / 255 + balance);
    const weights = [clamp((.69 - tonalPosition) / blend), 1 - Math.abs(2 * tonalPosition - 1),
      clamp((tonalPosition - .31) / blend), 1];
    return [0, 1, 2].map((channel) => colors.reduce((sum, color, index) => sum + weights[index] * color[channel], 0));
  });
}

// Shortcut: this renders sRGB reference photos with approximate Camera Raw controls.
// Use Adobe's renderer when matching camera profiles, masks, and processing versions matters.
export function renderPreset(source: Uint8ClampedArray, target: Uint8ClampedArray, width: number, values: Settings, curves: Curves) {
  const get: Get = (key, fallback = 0) => {
    const value = values[key];
    return value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value) : fallback;
  };
  const exposed = exposureTable(2 ** get("Exposure2012"));
  const [master, redCurve, greenCurve, blueCurve] = curveKeys.map((key) => curveTable(curves[key]));
  const mono = isMonochrome(values);
  const saturation = 1 + get("Saturation") / 100;
  const vibrance = get("Vibrance") / 145;
  const temperature = get("IncrementalTemperature") / 400 + Math.log2(Math.max(1000, get("Temperature", 5500)) / 5500) * .22;
  const tint = (get("Tint") + get("IncrementalTint")) / 650;
  const contrast = 1 + (get("Contrast2012") + get("Dehaze") * .65) / 115;
  const highlights = get("Highlights2012") / 375;
  const shadows = get("Shadows2012") / 300;
  const whites = get("Whites2012") / 350;
  const blacks = get("Blacks2012") / 325;
  const vignette = get("PostCropVignetteAmount") / 155;
  const grain = get("GrainAmount") / 1700;
  const hueMixer = mono ? null : mixerRamp(get);
  const grades = gradingRamp(get);
  const height = source.length / (4 * width);

  for (let index = 0; index < source.length; index += 4) {
    let r = exposed[source[index]] * (1 + temperature + tint);
    let g = exposed[source[index + 1]] * (1 - tint * .6);
    let b = exposed[source[index + 2]] * (1 - temperature + tint);
    const y = clamp(luma(r, g, b));
    const offset = (y - .48) * (contrast - 1) + highlights * y * y + shadows * (1 - y) * (1 - y) * Math.min(1, y * 5)
      + whites * y ** 4 + blacks * (1 - y) ** 4;
    r = redCurve[Math.round(master[Math.round(clamp(r + offset) * 255)] * 255)];
    g = greenCurve[Math.round(master[Math.round(clamp(g + offset) * 255)] * 255)];
    b = blueCurve[Math.round(master[Math.round(clamp(b + offset) * 255)] * 255)];
    if (hueMixer) [r, g, b] = mixColors(r, g, b, hueMixer);
    const gray = luma(r, g, b);
    const sat = mono ? 0 : saturation + vibrance * (1 - Math.max(r, g, b) + Math.min(r, g, b));
    const grade = grades[Math.round(clamp(gray) * 255)];
    let edge = 0;
    if (vignette) {
      const px = (index / 4 % width) / width * 2 - 1;
      const py = Math.floor(index / 4 / width) / height * 2 - 1;
      edge = clamp((px * px + py * py - .35) / 1.65) * vignette;
    }
    const noise = grain ? (((Math.imul(index + 8731, 1664525) >>> 13) & 255) / 255 - .5) * grain : 0;
    target[index] = (gray + (r - gray) * sat + grade[0] + edge + noise) * 255;
    target[index + 1] = (gray + (g - gray) * sat + grade[1] + edge + noise) * 255;
    target[index + 2] = (gray + (b - gray) * sat + grade[2] + edge + noise) * 255;
    target[index + 3] = source[index + 3];
  }
}
