import { useMemo } from "react";

/** The shape of a sound. Before it was measured, a quiet line takes its place. */
export function Waveform({ peaks, bars = 240, done }: { peaks: string; bars?: number; done: number }) {
  const path = useMemo(() => {
    const values = peaks ? Uint8Array.from(atob(peaks), (char) => char.charCodeAt(0)) : new Uint8Array(bars);
    return Array.from({ length: bars }, (_, bar) => {
      const part = values.subarray(Math.floor(bar * values.length / bars), Math.floor((bar + 1) * values.length / bars));
      const height = Math.max(3, Math.max(...part) / 255 * 100);
      return `M${bar + .2} ${50 - height / 2}h.6v${height}h-.6z`;
    }).join("");
  }, [peaks, bars]);
  const shape = <svg viewBox={`0 0 ${bars} 100`} preserveAspectRatio="none" aria-hidden="true"><path d={path} /></svg>;
  return <span className="waveform">{shape}{done > 0 && <span style={{ clipPath: `inset(0 ${(1 - done) * 100}% 0 0)` }}>{shape}</span>}</span>;
}
