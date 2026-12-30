// Lightroom used .lrtemplate files, written as Lua tables, until version 7.3 switched presets to XMP.
// Templates are converted to XMP here, so previews, the inspector and exports treat both formats alike.

const token = /\s+|--[^\r\n]*|"((?:[^"\\]|\\[\s\S])*)"|\[\[([\s\S]*?)\]\]|(-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|([A-Za-z_]\w*)|([{}[\]=,;])/y;
const escapes = { n: "\n", r: "\r", t: "\t" };
const maxDepth = 40;

function tokens(source) {
  const list = [];
  token.lastIndex = 0;
  while (token.lastIndex < source.length) {
    const match = token.exec(source);
    if (!match) throw new Error("This file is not a valid Lightroom template.");
    const [, quoted, long, number, word, sign] = match;
    if (quoted !== undefined) {
      list.push({ value: quoted.replace(/\\(\d{1,3}|[\s\S])/g, (_, code) => /\d/.test(code) ? String.fromCharCode(code) : escapes[code] ?? code) });
    } else if (long !== undefined) list.push({ value: long });
    else if (number !== undefined) list.push({ value: Number(number) });
    // ZSTR marks a string that Lightroom translates.
    else if (word && word !== "ZSTR") list.push(word === "true" || word === "false" ? { value: word === "true" } : word === "nil" ? { value: null } : { word });
    else if (sign) list.push({ sign });
  }
  return list;
}

// Lists become arrays and tables become maps. Nothing in the file is ever executed.
export function readLua(source) {
  const list = tokens(source.replace(/^\uFEFF/, ""));
  let at = 0;
  const fail = () => { throw new Error("This file is not a valid Lightroom template."); };
  const take = (sign) => list[at]?.sign === sign && Boolean(++at);
  const expect = (sign) => take(sign) || fail();
  function read(depth) {
    if (depth > maxDepth) fail();
    if (!take("{")) {
      if (!list[at] || !("value" in list[at])) fail();
      return list[at++].value;
    }
    const named = new Map();
    const items = [];
    while (!take("}")) {
      if (list[at]?.word && list[at + 1]?.sign === "=") {
        const key = list[at].word;
        at += 2;
        named.set(key, read(depth + 1));
      } else if (take("[")) {
        const key = String(read(depth + 1));
        expect("]");
        expect("=");
        named.set(key, read(depth + 1));
      } else items.push(read(depth + 1));
      if (!take(",") && !take(";") && list[at]?.sign !== "}") fail();
    }
    return named.size ? named : items;
  }
  if (!list[at++]?.word) fail();
  expect("=");
  const value = read(0);
  return value instanceof Map ? value : fail();
}

const limit = (value) => Math.max(-100, Math.min(100, Math.round(value)));

// Controls from before Lightroom 4, with their default for RAW photos as the neutral point. The match is approximate.
const legacy = {
  Exposure: ["Exposure2012", (value) => value],
  Contrast: ["Contrast2012", (value) => limit(value - 25)],
  HighlightRecovery: ["Highlights2012", (value) => limit(-value)],
  FillLight: ["Shadows2012", (value) => limit(value)],
  Shadows: ["Blacks2012", (value) => limit(5 - value)],
  Clarity: ["Clarity2012", (value) => limit(value)],
};
const curves = { ToneCurve: "ToneCurvePV2012", ToneCurvePV2012: "ToneCurvePV2012", ToneCurvePV2012Red: "ToneCurvePV2012Red",
  ToneCurvePV2012Green: "ToneCurvePV2012Green", ToneCurvePV2012Blue: "ToneCurvePV2012Blue" };

function convert(settings) {
  const values = new Map();
  const points = new Map();
  for (const [key, value] of settings) {
    if (Array.isArray(value)) {
      const name = curves[key];
      if (name && value.length > 3 && value.length % 2 === 0 && value.every(Number.isFinite) && !(key === "ToneCurve" && settings.has(name))) points.set(name, value);
    } else if (/^[A-Z]\w*$/.test(key) && ["string", "number", "boolean"].includes(typeof value)) values.set(key, value);
  }
  const modern = [...values.keys()].some((key) => /^(Exposure|Contrast|Highlights|Shadows|Whites|Blacks|Clarity)2012$/.test(key));
  let converted = false;
  for (const [key, [target, scale]] of Object.entries(legacy)) {
    if (typeof values.get(key) !== "number") continue;
    if (!modern) { values.set(target, scale(values.get(key))); converted = true; }
    values.delete(key);
  }
  const brightness = values.get("Brightness");
  if (typeof brightness === "number") {
    if (!modern) {
      values.set("Exposure2012", Math.max(-5, Math.min(5, Number(((values.get("Exposure2012") ?? 0) + (brightness - 50) / 100).toFixed(2)))));
      converted = true;
    }
    values.delete("Brightness");
  }
  // The new controls only mean something in the process version that introduced them.
  if (converted) values.set("ProcessVersion", "11.0");
  // Split toning had no blending control. Lightroom sets it to 100 when it converts such a preset.
  if (["Shadow", "Highlight"].some((range) => values.get(`SplitToning${range}Saturation`) > 0) && !values.has("ColorGradeBlending")) values.set("ColorGradeBlending", 100);
  return { values, points };
}

const escaped = (value) => String(value).replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]/g, "")
  .replace(/[&<>"\n\r\t]/g, (char) => `&#${char.charCodeAt(0)};`);

export function templateToXmp(source, name) {
  const template = readLua(source);
  const content = template.get("value");
  const settings = content instanceof Map && content.get("settings");
  if (template.get("type") !== "Develop" || !settings) throw new Error("This Lightroom template is not a develop preset.");
  const { values, points } = convert(settings instanceof Map ? settings : new Map());
  const id = String(content.get("uuid") || template.get("id") || "").replaceAll("-", "").toUpperCase();
  const attributes = { PresetType: "Normal", Cluster: "", ...(/^[0-9A-F]{32}$/.test(id) && { UUID: id }), SupportsAmount: "False", SupportsColor: "True",
    SupportsMonochrome: "True", SupportsHighDynamicRange: "True", SupportsNormalDynamicRange: "True", SupportsSceneReferred: "True",
    SupportsOutputReferred: "True", ...Object.fromEntries(values), HasSettings: "True" };
  const text = (value) => typeof value === "boolean" ? (value ? "True" : "False") : value;
  const pairs = (list) => list.flatMap((value, index) => index % 2 ? [] : [`${value}, ${list[index + 1]}`]);
  return `<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:crs="http://ns.adobe.com/camera-raw-settings/1.0/"
${Object.entries(attributes).map(([key, value]) => `   crs:${key}="${escaped(text(value))}"`).join("\n")}>
   <crs:Name><rdf:Alt><rdf:li xml:lang="x-default">${escaped(name)}</rdf:li></rdf:Alt></crs:Name>
${[...points].map(([key, list]) => `   <crs:${key}><rdf:Seq>${pairs(list).map((pair) => `<rdf:li>${pair}</rdf:li>`).join("")}</rdf:Seq></crs:${key}>\n`).join("")}  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
`;
}
