import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { areaFilter, areaNames, areaOf, areas, countOf, groupsOf, partsOf, sourceLabel } from "../app/areas.ts";

test("an area shows only what the library has", () => {
  const overview = { groups: { Vectors: 5, "Add-ons": 3, Presets: 4, Documents: 9 }, apps: { Brushes: 2, Patterns: 1, LUTs: 4 } };
  assert.deepEqual(partsOf("Graphics", overview).map(({ label, count }) => [label, count]), [["Vectors", 5], ["Brushes", 2], ["Patterns", 1]]);
  assert.equal(countOf("Graphics", overview), 8);
  assert.deepEqual(partsOf("Looks", overview).map(({ label }) => label), ["LUTs"]);
  assert.deepEqual(partsOf("Media", overview), []);
});

test("areas lead to their types", () => {
  assert.deepEqual(areaFilter("Looks"), { group: "Presets" });
  assert.deepEqual(areaFilter("Media"), { area: "Media" });
  assert.equal(areaOf("Adobe"), "Templates");
  assert.equal(areaOf("Files"), undefined);
});

test("the server knows the same areas and apps", () => {
  const formats = readFileSync(new URL("../server/formats.py", import.meta.url), "utf8");
  for (const area of areaNames) {
    const line = formats.match(new RegExp(`^    "${area}": \\((.*)\\),$`, "m"))?.[1] ?? "";
    assert.deepEqual([...line.matchAll(/"([^"]+)"/g)].map(([, group]) => group).sort(), [...groupsOf(area)].sort());
    for (const { app } of areas[area]) if (app) assert.match(formats, new RegExp(`^    "${app}": "`, "m"));
  }
});

test("names of downloads are tidied up", () => {
  assert.equal(sourceLabel("120_Round_Shapes,_Icons_and_Lines_telegram_@example"), "120 Round Shapes, Icons and Lines");
  assert.equal(sourceLabel("123456.Some.Mountain.Lightroom.Presets-01012020"), "Some Mountain Lightroom Presets");
  for (const name of ["someone/film_looks", "Agency-v2.1", "My folder_new", "2024", "Inter"]) assert.equal(sourceLabel(name), name);
});
