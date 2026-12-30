import assert from "node:assert/strict";
import test from "node:test";
import { applyLut, type Lut, parse3dl, parseCube } from "../app/lut.ts";

const pixels = [0, 0, 0, 255, 22, 100, 193, 128, 255, 255, 255, 0];
function apply(lut: Lut, source = pixels) {
  const result = new Uint8ClampedArray(source.length);
  applyLut(Uint8ClampedArray.from(source), result, lut);
  return [...result];
}
/** A cube with red as the fastest channel, as .cube files have it. */
function cube(size: number, color: (red: number, green: number, blue: number) => number[]) {
  const rows: string[] = [];
  const at = (index: number) => index / (size - 1);
  for (let blue = 0; blue < size; blue++) for (let green = 0; green < size; green++) for (let red = 0; red < size; red++) rows.push(color(at(red), at(green), at(blue)).join(" "));
  return rows.join("\n");
}

test("a LUT that changes nothing leaves the photo as it is", () => {
  assert.deepEqual(apply(parseCube(`TITLE "Same"\n# comment\nLUT_3D_SIZE 5\n\n${cube(5, (r, g, b) => [r, g, b])}\n`)), pixels);
});

test("every channel finds its own direction in the cube", () => {
  const lut = parseCube(`LUT_3D_SIZE 3\r\n${cube(3, (r, g, b) => [b, r, g]).replaceAll("\n", "\r\n")}`);
  assert.deepEqual(apply(lut, [22, 100, 193, 255]), [193, 22, 100, 255]);
});

test("curves work alone and before a cube", () => {
  const curve = "1 0 0\n0 1 1";
  assert.deepEqual(apply(parseCube(`LUT_1D_SIZE 2\n${curve}`), [22, 100, 193, 255]), [233, 100, 193, 255]);
  assert.deepEqual(apply(parseCube(`LUT_1D_SIZE 2\nLUT_3D_SIZE 2\n${curve}\n${cube(2, (r, g, b) => [g, r, b])}`), [22, 100, 193, 255]), [100, 233, 193, 255]);
});

test("another range of input is respected", () => {
  const lut = parseCube(`LUT_3D_SIZE 2\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 2 2 2\n${cube(2, (r, g, b) => [r, g, b])}`);
  assert.deepEqual(apply(lut, [200, 100, 50, 255]), [100, 50, 25, 255]);
});

test("3dl files start with blue and use whole numbers", () => {
  const rows = [0, 1].flatMap((r) => [0, 1].flatMap((g) => [0, 1].map((b) => `${b * 4095} ${r * 4095} ${g * 4095}`)));
  assert.deepEqual(apply(parse3dl(`0 1023\n${rows.join("\n")}\n`), [22, 100, 193, 255]), [193, 22, 100, 255]);
});

test("damaged LUTs are refused", () => {
  for (const text of ["", "LUT_3D_SIZE 2\n0 0 0", "LUT_3D_SIZE 9999\n0 0 0", "LUT_3D_SIZE 2\n" + "0 x 0\n".repeat(8), "LUT_3D_SIZE 2\nDOMAIN_MAX 0 0 0\n" + "0 0 0\n".repeat(8)]) {
    assert.throws(() => parseCube(text), /damaged/);
  }
  assert.throws(() => parse3dl("0 1023\n1 2 3\n"), /damaged/);
});
