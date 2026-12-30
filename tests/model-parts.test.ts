import assert from "node:assert/strict";
import test from "node:test";
import { dimensions, findPart, FOLDER } from "../app/model-parts.ts";

const parts = ["Chair/chair.mtl", "Chair/Textures/Wood Dark.png", "Lamp/textures/wood dark.png", "Lamp/metal.jpg"].map((path) => ({ path, id: path, preview: "" }));
const find = (address: string, model = "Chair/chair.obj") => findPart(parts, model, address)?.id;

test("a texture is found next to its model", () => {
  assert.equal(find("chair.mtl"), "Chair/chair.mtl");
  assert.equal(find(FOLDER + "textures/wood%20dark.png"), "Chair/Textures/Wood Dark.png");
  assert.equal(find("..\\Lamp\\metal.jpg"), "Lamp/metal.jpg");
});

test("a path from another computer is found by its name, the closest first", () => {
  assert.equal(find("C:\\Users\\someone\\maps\\Wood Dark.png"), "Chair/Textures/Wood Dark.png");
  assert.equal(find("C:\\maps\\wood dark.png", "Lamp/lamp.fbx"), "Lamp/textures/wood dark.png");
  assert.equal(find("https://example.com/100%.png"), undefined);
  assert.equal(find(""), undefined);
});

test("sizes name their unit where the format has one", () => {
  assert.equal(dimensions([1.23456, 2, .5], "glb"), "1.23 × 2 × 0.5 m");
  assert.equal(dimensions([1200, 2, 0], "fbx"), "1,200 × 2 × 0 units");
});
