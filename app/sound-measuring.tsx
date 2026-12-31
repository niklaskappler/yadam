"use client";

import { useRef } from "react";
import { useBackgroundWork } from "./background-work";
import { type Measured, RATE } from "./sound-analysis";
import { useWorkspace } from "./workspace-state";

async function read(id: string, worker: Worker): Promise<Measured | null> {
  const response = await fetch("/api/preview/" + id);
  if (!response.ok) throw new Error("The sound could not be loaded.");
  const data = await response.arrayBuffer();
  let sound: AudioBuffer;
  // Browsers can read every format they play. The conversion to a lower rate comes with it.
  try { sound = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(data); } catch { return null; }
  const channels = Array.from({ length: Math.min(2, sound.numberOfChannels) }, (_, index) => sound.getChannelData(index).slice());
  return new Promise((resolve, reject) => {
    worker.onmessage = ({ data }) => resolve(data);
    worker.onerror = () => reject(new Error("The sound could not be measured."));
    worker.postMessage(channels, channels.map(({ buffer }) => buffer));
  });
}

/** The service has no way to read sounds without another program. */
export function SoundMeasuring() {
  const { overview } = useWorkspace();
  const worker = useRef<Worker>(undefined);
  useBackgroundWork("sounds", Boolean(overview.groups.Audio || overview.extras.Audio),
    (id) => read(id, worker.current ??= new Worker(new URL("./sound-worker.ts", import.meta.url), { type: "module" })),
    () => { worker.current?.terminate(); worker.current = undefined; });
  return null;
}
