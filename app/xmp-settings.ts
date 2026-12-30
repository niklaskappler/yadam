const CAMERA_RAW = "http://ns.adobe.com/camera-raw-settings/1.0/";
const RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#";
export const curveKeys: string[] = ["ToneCurvePV2012", "ToneCurvePV2012Red", "ToneCurvePV2012Green", "ToneCurvePV2012Blue"];
/** Settings as they are in the file, or as numbers once they were edited. */
export type Settings = Record<string, string | number>;
export type Curve = [input: number, output: number][];
export type Curves = Record<string, Curve>;
export interface ParsedXmp {
  document: Document;
  cameraRaw: boolean;
  values: Record<string, string>;
  curves: Curves;
}
export interface Control {
  key: string;
  label: string;
  min: number;
  max: number;
  step: number;
  neutral: number;
}
type ControlRow = [key: string, label: string, min?: number, max?: number, step?: number, neutral?: number];
export const mixes = ["Hue", "Saturation", "Luminance"] as const;
export type Mix = (typeof mixes)[number];
export const ranges = ["Shadow", "Midtone", "Highlight", "Global"] as const;
export type Range = (typeof ranges)[number];

export const colorNames = ["Red", "Orange", "Yellow", "Green", "Aqua", "Blue", "Purple", "Magenta"];
export const identityCurve: Curve = [[0, 0], [255, 255]];

const controls = (rows: ControlRow[]): Control[] => rows.map(([key, label, min = -100, max = 100, step = 1, neutral = 0]) =>
  ({ key, label, min, max, step, neutral }));

export const basic = controls([
  ["Exposure2012", "Exposure", -5, 5, .05], ["Contrast2012", "Contrast"],
  ["Highlights2012", "Highlights"], ["Shadows2012", "Shadows"],
  ["Whites2012", "Whites"], ["Blacks2012", "Blacks"],
  ["IncrementalTemperature", "Temperature shift"], ["IncrementalTint", "Tint shift"],
  ["Temperature", "Temperature", 2000, 50000, 50, 5500], ["Tint", "Tint", -150, 150],
]);
export const presence = controls([
  ["Vibrance", "Vibrance"], ["Saturation", "Saturation"], ["Dehaze", "Dehaze"],
]);
export const mixer = Object.fromEntries(mixes.map((kind) =>
  [kind, controls(colorNames.map((color) => [kind + "Adjustment" + color, color]))])) as Record<Mix, Control[]>;
// Lightroom still stores the hue and saturation of shadows and highlights under their split toning names.
const splitToned: Partial<Record<Range, string>> = { Shadow: "SplitToningShadow", Highlight: "SplitToningHighlight" };
const aliases: Record<string, string> = { ColorGradeBalance: "SplitToningBalance", ...Object.fromEntries(Object.entries(splitToned).flatMap(([range, key]) =>
  [[`ColorGrade${range}Hue`, key + "Hue"], [`ColorGrade${range}Sat`, key + "Saturation"]])) };
export const gradeKeys = (range: Range) => [splitToned[range] ? splitToned[range] + "Hue" : `ColorGrade${range}Hue`,
  splitToned[range] ? splitToned[range] + "Saturation" : `ColorGrade${range}Sat`, `ColorGrade${range}Lum`];
export const grading = Object.fromEntries(ranges.map((range) =>
  [range, controls([
    [gradeKeys(range)[0], "Hue", 0, 360],
    [gradeKeys(range)[1], "Saturation", 0, 100],
    [`ColorGrade${range}Lum`, "Luminance"],
  ])])) as Record<Range, Control[]>;
export const gradeBalance = controls([
  ["ColorGradeBlending", "Blending", 0, 100, 1, 50], ["SplitToningBalance", "Balance"],
]);
export const effects = controls([
  ["PostCropVignetteAmount", "Vignette"], ["GrainAmount", "Grain", 0, 100],
]);
export const supportedKeys = new Set([
  ...[basic, presence, effects, gradeBalance, ...Object.values(mixer), ...Object.values(grading)]
    .flat().map(({ key }) => key),
  ...curveKeys, "ConvertToGrayscale", "Treatment",
]);

export function isMonochrome({ ConvertToGrayscale, Treatment }: Settings) {
  if (ConvertToGrayscale !== undefined) return /^true$/i.test(String(ConvertToGrayscale));
  return /grayscale|black(?:and|&)white/i.test(String(Treatment || "").replaceAll(" ", ""));
}

function cameraDescription(document: Document) {
  return [...document.getElementsByTagNameNS(RDF, "Description")].find((node) =>
    [...node.attributes].some((attribute) => attribute.namespaceURI === CAMERA_RAW)
    || [...node.children].some((child) => child.namespaceURI === CAMERA_RAW));
}

function parseCurve(node: Element): Curve | null {
  const points = [...node.getElementsByTagNameNS(RDF, "li")].map((point) =>
    (point.textContent ?? "").trim().split(/[,\s]+/).map(Number))
    .filter((point): point is [number, number] => point.length === 2 && point.every((value) => Number.isFinite(value) && value >= 0 && value <= 255));
  return points.length > 1 ? points.sort(([left], [right]) => left - right) : null;
}

// Some preset tools write names of their own for these settings. Lightroom's names win when a file has both.
export function useLightroomNames(values: Record<string, string>) {
  for (const [alias, key] of Object.entries(aliases)) {
    if (values[alias] !== undefined) values[key] ??= values[alias];
    delete values[alias];
  }
  return values;
}

export function readXmp(raw: string): ParsedXmp {
  if (/<!DOCTYPE/i.test(raw)) throw new Error("This XMP contains an unsupported document type declaration.");
  const document = new DOMParser().parseFromString(raw, "application/xml");
  if (document.getElementsByTagName("parsererror").length) throw new Error("This file is not valid XMP XML.");
  const description = cameraDescription(document);
  const values: Record<string, string> = {};
  const curves: Curves = {};
  if (description) {
    for (const attribute of description.attributes) {
      if (attribute.namespaceURI === CAMERA_RAW) values[attribute.localName] = attribute.value;
    }
    for (const child of description.children) {
      if (child.namespaceURI !== CAMERA_RAW) continue;
      if (curveKeys.includes(child.localName)) {
        const points = parseCurve(child);
        if (points) curves[child.localName] = points;
      } else {
        const text = (child.textContent ?? "").trim();
        values[child.localName] ||= text || (child.children.length ? "Embedded settings" : "");
      }
    }
  }
  return { document, cameraRaw: Boolean(description), values: useLightroomNames(values), curves };
}

export function alteredXmp(document: Document, changes: Settings, curves: Curves) {
  const clone = document.cloneNode(true) as Document;
  const description = cameraDescription(clone);
  if (!description) throw new Error("This file has no Camera Raw settings to edit.");
  for (const [key, value] of Object.entries(changes)) {
    const child = [...description.children].find((node) => node.namespaceURI === CAMERA_RAW && node.localName === key);
    if (child && !child.children.length) child.textContent = String(value);
    else description.setAttributeNS(CAMERA_RAW, `crs:${key}`, String(value));
  }
  for (const [key, points] of Object.entries(curves)) {
    const element = clone.createElementNS(CAMERA_RAW, `crs:${key}`);
    const sequence = clone.createElementNS(RDF, "rdf:Seq");
    for (const [input, output] of points) {
      const point = clone.createElementNS(RDF, "rdf:li");
      point.textContent = `${input}, ${output}`;
      sequence.appendChild(point);
    }
    element.appendChild(sequence);
    const previous = [...description.children].find((node) => node.namespaceURI === CAMERA_RAW && node.localName === key);
    if (previous) previous.replaceWith(element);
    else description.appendChild(element);
  }
  return new XMLSerializer().serializeToString(clone);
}
