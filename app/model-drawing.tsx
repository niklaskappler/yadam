"use client";

import { useRef } from "react";
import { useBackgroundWork } from "./background-work";
import type { Stage } from "./model-scene";
import { useWorkspace } from "./workspace-state";

const [WIDTH, HEIGHT] = [720, 540];

async function draw(id: string, canvas: HTMLCanvasElement, stage: Stage, open: typeof import("./model-scene").openModel) {
  let model;
  try { model = await open(id); } catch (error) {
    // Without a connection, it is worth another try. A file that cannot be read stays that way.
    if (error instanceof TypeError && /fetch|network|load failed/i.test(error.message)) throw error;
    return null;
  }
  try {
    stage.show(model.object);
    stage.render();
    // The picture has to be taken before the browser clears the canvas.
    const picture = canvas.toDataURL("image/webp", .85);
    return { ...model.facts, thumbnail: picture.slice(picture.indexOf(",") + 1) };
  } finally { stage.show(null); }
}

/** Makes pictures of new 3D models, because only browsers can draw them. */
export function ModelDrawing() {
  const { overview } = useWorkspace();
  const studio = useRef<{ canvas: HTMLCanvasElement; stage: Stage }>(undefined);
  useBackgroundWork("models", Boolean(overview.groups["3D"]), async (id) => {
    // People come first, so this waits for a quiet moment.
    await new Promise((resolve) => "requestIdleCallback" in window ? requestIdleCallback(resolve, { timeout: 5000 }) : setTimeout(resolve, 200));
    const { Stage, openModel } = await import("./model-scene");
    if (!studio.current) {
      const canvas = document.createElement("canvas");
      const stage = new Stage(canvas);
      stage.resize(WIDTH, HEIGHT);
      studio.current = { canvas, stage };
    }
    return draw(id, studio.current.canvas, studio.current.stage, openModel);
  }, () => { studio.current?.stage.close(); studio.current = undefined; });
  return null;
}
