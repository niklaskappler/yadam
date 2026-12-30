import assert from "node:assert/strict";
import test from "node:test";
import sharp from "sharp";
import { describePicture, nameColor } from "../scripts/look.ts";

const picture = (width: number, height: number, background: string) => sharp({ create: { width, height, channels: 3, background } });

test("colors get the name people would use", () => {
  const samples = { red: [211, 47, 47], orange: [239, 125, 26], yellow: [242, 204, 47], green: [74, 156, 78], teal: [43, 166, 160], blue: [47, 111, 208],
    purple: [125, 76, 194], pink: [232, 122, 168], brown: [123, 82, 51], black: [21, 21, 21], gray: [141, 144, 150], white: [255, 255, 255] } as const;
  for (const [name, [red, green, blue]] of Object.entries(samples)) assert.equal(nameColor(red, green, blue), name);
});

test("a picture tells its colors by share", async () => {
  const half = await picture(100, 100, "#2f6fd0").composite([{ input: await picture(50, 100, "#fff").png().toBuffer(), left: 0, top: 0 }]).png().toBuffer();
  const { colors, layout, thumbnail } = await describePicture(half);
  assert.deepEqual(Object.keys(colors).sort(), ["blue", "white"]);
  assert.ok(Math.abs((colors.blue ?? 0) - .5) < .05);
  assert.equal(Buffer.from(layout, "base64").length, 192);
  assert.equal(thumbnail, null, "A small file needs no small preview.");
});

test("transparent parts have no color", async () => {
  const icon = Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="6" fill="#4a9c4e"/></svg>');
  const { colors, thumbnail } = await describePicture(icon);
  assert.deepEqual(Object.keys(colors), ["green"]);
  assert.equal(thumbnail, null);
});

test("large photos get a small preview that stands upright", async () => {
  const photo = await picture(2400, 1200, "#d32f2f").withMetadata({ orientation: 6 }).jpeg().toBuffer();
  const { thumbnail } = await describePicture(photo);
  const small = await sharp(Buffer.from(thumbnail ?? "", "base64")).metadata();
  assert.deepEqual([small.format, small.width, small.height], ["webp", 360, 720]);
});

test("damaged files are refused", async () => {
  await assert.rejects(describePicture(Buffer.from("text")));
});
