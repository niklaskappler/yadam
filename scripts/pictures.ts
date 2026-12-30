// Makes small previews and notes the colors of pictures in the background. It is a process of its own, so a damaged
// or very large picture can never slow down or stop the app.
import { setTimeout as wait } from "node:timers/promises";
import sharp from "sharp";
import { describePicture } from "./look.ts";

const address = `http://127.0.0.1:${process.env.YADAM_BACKEND_PORT}`;
const IDLE = 3000;

// One picture at a time and one thread leave the computer to the people who use it.
sharp.concurrency(1);
sharp.cache(false);

async function work(id: string) {
  let look: object = { failed: true };
  try {
    const response = await fetch(`${address}/preview/${id}`);
    if (!response.ok) throw new Error(`The picture could not be read (${response.status}).`);
    look = await describePicture(Buffer.from(await response.arrayBuffer()));
  } catch (error) {
    console.log(`No small preview for ${id.slice(0, 12)}: ${error instanceof Error ? error.message.split("\n")[0] : error}`);
  }
  await fetch(`${address}/pictures/${id}`, { method: "PUT", body: JSON.stringify(look) });
}

for (;;) {
  try {
    const response = await fetch(address + "/pictures");
    const ids = await response.json() as string[];
    for (const id of ids) await work(id);
    if (!ids.length) await wait(IDLE);
  } catch {
    // The service may be busy, or about to stop. If it stops, this process is stopped too.
    await wait(IDLE);
  }
}
