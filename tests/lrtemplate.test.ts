import assert from "node:assert/strict";
import test from "node:test";
import { readLua, templateToXmp } from "../app/lrtemplate.ts";
import { renderPreset } from "../app/preset-render.ts";
import { useLightroomNames } from "../app/xmp-settings.ts";

const template = (settings: string, type = "Develop") => `s = {\r\tid = "5A7B36E2-31A8-4616-B909-32D77AD6A662",\r\ttitle = "A",
  type = "${type}",\n value = { settings = { ${settings} }, }, version = 0, }`;
const attribute = (xmp: string, key: string) => xmp.match(new RegExp(`crs:${key}="([^"]*)"`))?.[1];

test("Lua tables are read as data", () => {
  const value = readLua('s = { -- note\n a = "x \\"y\\" \\\\", ["b c"] = -1.5e1, list = { 1, ZSTR "two" }, yes = true, }');
  assert.deepEqual([...value], [["a", 'x "y" \\'], ["b c", -15], ["list", [1, "two"]], ["yes", true]]);
  for (const broken of ["", "s = {", "s = os.exit()", "s = { a = f() }", `s = ${"{".repeat(99)}`]) assert.throws(() => readLua(broken));
});

test("current controls and curves are carried over", () => {
  const xmp = templateToXmp(template('Exposure2012 = 0.5, Exposure = 3, ConvertToGrayscale = true, ProcessVersion = "6.7", ToneCurvePV2012 = { 0, 10, 255, 240 }'), "Tom & <Co>");
  assert.equal(attribute(xmp, "Exposure2012"), "0.5");
  assert.equal(attribute(xmp, "Exposure"), undefined);
  assert.equal(attribute(xmp, "ConvertToGrayscale"), "True");
  assert.equal(attribute(xmp, "ProcessVersion"), "6.7");
  assert.equal(attribute(xmp, "UUID"), "5A7B36E231A84616B90932D77AD6A662");
  assert.ok(xmp.includes("<rdf:li>0, 10</rdf:li><rdf:li>255, 240</rdf:li>"));
  assert.ok(xmp.includes("Tom &#38; &#60;Co&#62;"));
});

test("controls from before Lightroom 4 are translated, and their defaults stay neutral", () => {
  const neutral = templateToXmp(template("Exposure = 0, Brightness = 50, Contrast = 25, Shadows = 5, FillLight = 0, HighlightRecovery = 0"), "A");
  for (const key of ["Exposure", "Contrast", "Shadows", "Blacks", "Highlights"]) assert.equal(Number(attribute(neutral, key + "2012")), 0, key);
  const strong = templateToXmp(template("Exposure = 1, Brightness = 100, HighlightRecovery = 40, FillLight = 20, Shadows = 15"), "A");
  assert.deepEqual(["Exposure2012", "Highlights2012", "Shadows2012", "Blacks2012", "ProcessVersion"].map((key) => attribute(strong, key)),
    ["1.5", "-40", "20", "-10", "11.0"]);
});

test("templates that are not develop presets are refused", () => {
  assert.throws(() => templateToXmp(template("", "Export"), "A"), /not a develop preset/);
});

test("split toning colors the preview, whichever name a file uses", () => {
  const source = Uint8ClampedArray.from([60, 60, 60, 255]);
  const render = (values: Record<string, string>) => { const result = new Uint8ClampedArray(4); renderPreset(source, result, 1, useLightroomNames(values), {}); return [...result]; };
  const toned = render({ SplitToningShadowHue: "240", SplitToningShadowSaturation: "50" });
  assert.ok(toned[2] > toned[0]);
  assert.deepEqual(render({ ColorGradeShadowHue: "240", ColorGradeShadowSat: "50" }), toned);
});
