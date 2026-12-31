import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { createInterface } from "node:readline";
import test from "node:test";
import { fileURLToPath } from "node:url";
import type { Browse, FamilyDetail, Upload } from "../app/types.ts";

const root = fileURLToPath(new URL("../", import.meta.url));

/** A ZIP without compression. The server reads sizes and checksums, so both have to be right. */
function zip(files: Record<string, string>) {
  const bodies: Buffer[] = [];
  const directory: Buffer[] = [];
  let offset = 0;
  for (const [name, content] of Object.entries(files)) {
    const [label, data] = [Buffer.from(name), Buffer.from(content)];
    const shared = Buffer.alloc(26);
    shared.writeUInt16LE(20, 0);
    shared.writeUInt16LE(0x800, 2);
    shared.writeUInt32LE(crc32(data), 10);
    shared.writeUInt32LE(data.length, 14);
    shared.writeUInt32LE(data.length, 18);
    shared.writeUInt16LE(label.length, 22);
    const place = Buffer.alloc(14);
    place.writeUInt32LE(offset, 10);
    bodies.push(Buffer.from("PK\x03\x04"), shared, label, data);
    directory.push(Buffer.from("PK\x01\x02\x14\x00"), shared, place, label);
    offset += 30 + label.length + data.length;
  }
  const entries = Buffer.concat(directory);
  const end = Buffer.alloc(18);
  end.writeUInt16LE(Object.keys(files).length, 4);
  end.writeUInt16LE(Object.keys(files).length, 6);
  end.writeUInt32LE(entries.length, 8);
  end.writeUInt32LE(offset, 12);
  return Buffer.concat([...bodies, entries, Buffer.from("PK\x05\x06"), end]);
}

function crc32(data: Buffer) {
  let value = -1;
  for (const byte of data) {
    value ^= byte;
    for (let bit = 0; bit < 8; bit++) value = value >>> 1 ^ (value & 1 ? 0xedb88320 : 0);
  }
  return ~value >>> 0;
}

test("the archive service answers what app/types.ts describes", async (context) => {
  const folder = await mkdtemp(path.join(tmpdir(), "yadam-"));
  const server = spawn(process.env.YADAM_PYTHON || "python3",
    ["-m", "server", "--port", "0", "--archive", path.join(folder, "library"), "--input", path.join(folder, "input")],
    { cwd: root, stdio: ["ignore", "pipe", "ignore"] });
  context.after(async () => {
    server.kill();
    await once(server, "exit");
    await rm(folder, { recursive: true });
  });
  const [line] = await once(createInterface({ input: server.stdout }), "line") as [string];
  const address = `http://127.0.0.1:${line.match(/\d+$/)}/api/`;
  async function call(place: string, options?: RequestInit): Promise<unknown> {
    const response = await fetch(address + place, options);
    assert.ok(response.ok, `${place}: ${response.status}`);
    return response.json();
  }
  const upload = (name: string, body: string | Buffer) =>
    call("upload?path=" + encodeURIComponent(name), { method: "PUT", body: typeof body === "string" ? body : new Uint8Array(body) }) as Promise<Upload>;
  const post = (place: string, fields: object) => call(place, { method: "POST", body: JSON.stringify(fields) });

  // Every kind of item, with and without the optional fields.
  const loose = await upload("Mine/a.xmp", "<a/>");
  const single = await upload("cover.svg", "<svg/>");
  const pack = await upload("pack.zip", zip({ "Film/a.xmp": "<a/>", "Film/b.lrtemplate": 's = { type = "Develop" }', "Mono/c.xmp": "<c/>",
    "Example-Bold.otf": "font", "notes.txt": "Notes", "site.webloc": "x", "logo.ai": "%PDF-1.5", "app.fig": zip({ "thumbnail.png": "\x89PNG" }).toString("latin1"), "LICENSE.txt": "MIT License" }));
  const repeated = await upload("Mine/copy.xmp", "<c/>");
  assert.ok(repeated.match, "The copy should be recognized.");
  const rights = { usage: "personal", license: "MIT", holder: "Someone", url: "https://example.com", expires: "2030-01-31" };
  await post("sources/" + pack.id, { rights, documents: [single.id], tags: ["Film"], usedIn: ["Website"], notes: "Bought" });
  const { id: collection } = await post("collections", { name: "Best", add: ["set:" + pack.id, single.id] }) as { id: string };
  await post("collections/favorites", { add: [loose.id] });
  await post("searches", { name: "Film", query: "group=Presets&tag=Film" });
  await post("sources/" + single.id, { rights: { ...rights, expires: "2020-01-31" } });
  const gif = await upload("dot.gif", "GIF89a\x05\0\x05\0");
  // The worker does this in the app.
  await fetch(address.replace("/api/", "/pictures/") + gif.id, { method: "PUT", body: JSON.stringify({ colors: { red: .6 }, layout: Buffer.alloc(192).toString("base64") }) });
  const song = await upload("Jazz Piano 90bpm.mp3", "sound");
  await upload("Dark Drums.wav", "not measured");
  assert.deepEqual((await call("sounds") as string[]).length, 1);
  await call("sounds/" + song.id, { method: "PUT", body: JSON.stringify({ duration: 12, loudness: null, bpm: 90, key: "A minor", peaks: Buffer.alloc(240).toString("base64") }) });
  await post("sounds/" + song.id, { mood: ["Calm"] });
  const model = await upload("Chair/chair.obj", "v 0 0 0");
  const undrawn = await upload("Chair/seat.stl", "solid");
  await upload("Chair/chair.mtl", "newmtl wood");
  await call("models/" + model.id, { method: "PUT", body: JSON.stringify({ triangles: 1, vertices: 3, materials: 1, animations: 0, size: [1, 1, 0], thumbnail: Buffer.from("RIFF").toString("base64") }) });
  await upload("Furniture.zip", zip({ "chair.stl": "chair", "sofa.stl": "sofa", "preview.svg": "<svg/>" }));
  const start = await upload("Sites/Shop/index.html", "<h1>Shop</h1>");
  await upload("Sites/Shop/style.css", "h1 {}");
  const all = await call("assets") as Browse;
  const font = all.items.find((item) => item.family);
  assert.ok(font?.family && all.items.some((item) => item.set), "The sample should hold a family and a pack.");
  const family = await call("fonts/" + font.family.key) as FamilyDetail;

  const answers: [type: string, value: unknown][] = [
    ["Overview", await call("overview")],
    ["Browse", all],
    ["Browse", await call("assets?source=" + pack.id)],
    ["Browse", await call("assets?collection=" + collection)],
    ["Browse", await call("assets?project=" + start.id)],
    ["AssetDetail", await call("assets/" + family.id)],
    ["AssetDetail", await call("assets/" + loose.id)],
    ["AssetDetail", await call("assets/" + gif.id)],
    ["Browse", await call("assets?collection=favorites")],
    ["Browse", await call("assets?group=Images&color=red")],
    ["Browse", await call("assets?area=Graphics")],
    ["AssetDetail", await call("assets/" + song.id)],
    ["AssetDetail", await call("assets/" + model.id)],
    ["AssetDetail", await call("assets/" + undrawn.id)],
    ["ModelSource", await call("models/" + model.id)],
    ["Browse", await call("assets?group=Audio&mood=Calm&length=10 to 60 seconds")],
    ["Browse", await call("assets?similar=" + gif.id)],
    ["AssetDetail", await call(`assets/${pack.id}~1`)],
    ["Source", await call("sources/" + pack.id)],
    ["Source", await call("sources/" + encodeURIComponent("folder:Mine"))],
    ["FamilyDetail", family],
    ["Upload", pack],
    ["Upload", repeated],
    ["Folder", await call("files?")],
    ["Folder", await call("files?deep=1")],
    ["Folder", await call("files?path=Presets/raw")],
    ["Folder", await call("files?path=Images/raw")],
    ["PathAnswer", await post("files/folder", { path: "Images/raw", name: "New" })],
    ["Transferred", await post("files/copy", { paths: ["Images/raw/dot.gif"], to: "Images/raw/New" })],
    ["PathAnswer", await post("files/rename", { path: "Images/raw/New", name: "Dots" })],
    ["Removed", await post("files/trash", { paths: ["Images/raw/Dots"] })],
    ["LayoutReport", await call("layout")],
    ["LayoutReport", await post("layout", {})],
    ["IntegrityReport", await post("integrity", {})],
    ["VersionCount", await post("versions", { items: [single.id, gif.id] })],
    ["AssetDetail", await call("assets/" + gif.id)],
    ["Browse", await call("assets?group=Images")],
    ["VersionCount", await post("versions/separate", { items: [gif.id] })],
    ["Selection", await post("selection", { items: [pack.id + "~1", loose.id] })],
    ["Trashed", await post("trash", { items: [pack.id + "~1", loose.id, single.id] })],
    ["TrashItem[]", await call("trash")],
    ["Overview", await call("overview")],
    ["Restored", await post("trash/restore", { items: [pack.id + "~1"] })],
    ["Emptied", await call("trash", { method: "DELETE" })],
    ["Inbox", await call("inbox")],
    ["DuplicateGroup[]", await call("duplicates")],
    ["Resolved", await post("duplicates", { source: "folder:Mine" })],
  ];
  // Written as literals, the answers are checked by the compiler for missing, wrong and unknown fields.
  const types = path.join(root, "app/types.ts");
  const program = `import type * as Api from ${JSON.stringify(types)};\n` + answers.map(([type, value], index) =>
    `export const answer${index}: Api.${type} = ${JSON.stringify(value, null, 1)};\n`).join("");
  const file = path.join(folder, "answers.ts");
  await writeFile(file, program);
  const check = spawnSync(process.execPath, [path.join(root, "node_modules/typescript/bin/tsc"), "--ignoreConfig", "--noEmit", "--strict", "--skipLibCheck", "--types", "",
    "--module", "esnext", "--moduleResolution", "bundler", "--allowImportingTsExtensions", file], { cwd: folder, encoding: "utf8" });
  assert.equal(check.status, 0, check.stdout + check.stderr);
});
