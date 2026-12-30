"use client";

import { useEffect, useRef } from "react";
import { request } from "./api";
import { useWorkspace } from "./workspace-state";

const REFRESH = 10_000;
const IDLE = 60_000;

/** Files that only a browser can look at are described here, one at a time, while the app is open. Null says that a file cannot be read. */
export function useBackgroundWork(place: "sounds" | "models", needed: boolean, describe: (id: string) => Promise<object | null>, stop: () => void) {
  const { revision, refresh } = useWorkspace();
  const wake = useRef(() => {});
  const work = useRef({ describe, stop });
  useEffect(() => wake.current(), [revision]);
  useEffect(() => {
    // Phones have little memory, and pay for what they load.
    if (!needed || matchMedia("(hover: none)").matches) return;
    const { describe, stop } = work.current;
    let active = true;
    (async () => {
      let last = 0;
      while (active) {
        try {
          const [id] = await request<string[]>(place);
          if (id && active) {
            const found = await describe(id);
            await request(`${place}/${id}`, { method: "PUT", body: JSON.stringify(found ?? { failed: true }) });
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
    return () => { active = false; wake.current(); stop(); };
  }, [place, needed, refresh]);
}
