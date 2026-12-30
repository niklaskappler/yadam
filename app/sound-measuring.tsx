"use client";

import { useEffect, useRef } from "react";
import { request } from "./api";
import { type Measured, RATE } from "./sound-analysis";
import { useWorkspace } from "./workspace-state";

const REFRESH = 10_000;
const IDLE = 60_000;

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

/** Measures new sounds, one at a time, while the app is open. The service has no way to read them without another program. */
export function SoundMeasuring() {
  const { revision, refresh, overview } = useWorkspace();
  const wake = useRef(() => {});
  const needed = Boolean(overview.groups.Audio);
  useEffect(() => wake.current(), [revision]);
  useEffect(() => {
    // Phones have little memory, and pay for what they load.
    if (!needed || matchMedia("(hover: none)").matches) return;
    let active = true;
    let worker: Worker | undefined;
    (async () => {
      let last = 0;
      while (active) {
        try {
          const [id] = await request<string[]>("sounds");
          if (id && active) {
            worker ??= new Worker(new URL("./sound-worker.ts", import.meta.url), { type: "module" });
            const found = await read(id, worker);
            await request("sounds/" + id, { method: "PUT", body: JSON.stringify(found ?? { failed: true }) });
            last ||= Date.now();
            if (active && Date.now() - last > REFRESH) { last = Date.now(); refresh(); }
            continue;
          }
          if (active && last) { last = 0; refresh(); continue; }
        } catch { /* it is offered again later */ }
        await new Promise<void>((resolve) => {
          const timer = setTimeout(resolve, IDLE);
          wake.current = () => { clearTimeout(timer); resolve(); };
        });
      }
    })();
    return () => { active = false; wake.current(); worker?.terminate(); };
  }, [needed, refresh]);
  return null;
}
