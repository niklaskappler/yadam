import assert from "node:assert/strict";
import test from "node:test";
import { closer, fitted, frameOf, largest, settle, zoomAt } from "../app/zoom.ts";

const photo = frameOf(1032, 832, 4000, 2000, true);

test("a picture starts fitted, and small ones are only enlarged on request", () => {
  assert.equal(photo.fit, .25);
  assert.equal(frameOf(1032, 832, 100, 100, true).fit, 8);
  assert.equal(frameOf(1032, 832, 100, 100, false).fit, 1);
  assert.equal(frameOf(1032, 832, 0, 0, true).naturalWidth, 1032);
});

test("a click shows actual size, or double size when that is no closer", () => {
  assert.equal(closer(photo), 4);
  assert.equal(closer(frameOf(1032, 832, 1000, 800, true)), 2);
  assert.equal(closer(frameOf(1032, 832, 100, 100, true)), 2);
});

test("the spot under the pointer stays in place", () => {
  const point = { x: 200, y: 100 };
  const start = zoomAt(fitted, 4, point, photo);
  const next = zoomAt(start, 6, point, photo);
  const spot = (view: typeof start) => [(point.x - view.x) / view.scale, (point.y - view.y) / view.scale];
  assert.deepEqual(spot(start), [200, 100]);
  spot(next).forEach((value, index) => assert.ok(Math.abs(value - [200, 100][index]) < 1e-9));
});

test("scale and position stay in range", () => {
  assert.deepEqual(zoomAt({ scale: 2, x: 300, y: 0 }, .1, { x: 50, y: 50 }, photo), fitted);
  assert.equal(zoomAt(fitted, 1000, { x: 0, y: 0 }, photo).scale, largest(photo));
  assert.deepEqual(settle({ scale: 2, x: 9999, y: -9999 }, photo), { scale: 2, x: 484, y: -84 });
  assert.deepEqual(settle({ scale: 1, x: 50, y: 50 }, photo), fitted);
});
