import { measure } from "./sound-analysis.ts";

// Counting beats takes about a second for a song. Here, it does not stop the page.
self.onmessage = (event: MessageEvent<Float32Array[]>) => {
  try { self.postMessage(measure(event.data)); } catch { self.postMessage(null); }
};
