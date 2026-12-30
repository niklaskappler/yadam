import assert from "node:assert/strict";
import test from "node:test";
import { renderPreset } from "../app/preset-render.ts";
import { type Curves, isMonochrome, type Settings } from "../app/xmp-settings.ts";

function render(pixels: number[], settings: Settings = {}, curves: Curves = {}) {
  const result = new Uint8ClampedArray(pixels.length);
  renderPreset(Uint8ClampedArray.from(pixels), result, pixels.length / 4, settings, curves);
  return [...result];
}

test("neutral preview preserves the reference pixels and transparency", () => {
  const source = [22, 100, 193, 128, 255, 0, 37, 255];
  assert.deepEqual(render(source), source);
});

test("exposure, monochrome and channel curves affect the output", () => {
  const source = [70, 107, 145, 255];
  assert.ok(render(source, { Exposure2012: "+1" })[1] > source[1]);
  const monochrome = render(source, { ConvertToGrayscale: "True" });
  assert.equal(monochrome[0], monochrome[1]);
  assert.equal(monochrome[1], monochrome[2]);
  assert.equal(render(source, { ConvertToGrayscale: "False", Treatment: "Black & White" })[2], source[2]);
  const curve = render(source, {}, { ToneCurvePV2012Red: [[0, 0], [255, 127]] });
  assert.ok(curve[0] < source[0]);
  assert.equal(curve[1], source[1]);
});

test("monochrome presets are detected from either Camera Raw setting", () => {
  assert.equal(isMonochrome({}), false);
  assert.equal(isMonochrome({ Treatment: "Black & White" }), true);
  assert.equal(isMonochrome({ Treatment: "Color" }), false);
  assert.equal(isMonochrome({ ConvertToGrayscale: "False", Treatment: "Black & White" }), false);
});
