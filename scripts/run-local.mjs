import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const cwd = fileURLToPath(new URL("../", import.meta.url));
const port = process.env.YADAM_PORT || "8765";
const backend = spawn(process.env.YADAM_PYTHON || "python3", [
  "app.py", "--port", "0",
  ...(process.env.YADAM_ARCHIVE ? ["--archive", process.env.YADAM_ARCHIVE] : []),
  ...(process.env.YADAM_INPUT ? ["--input", process.env.YADAM_INPUT] : []),
], { cwd, stdio: ["ignore", "pipe", "inherit"] });

let next;
let stopping = false;
function stop(code) {
  if (stopping) return;
  stopping = true;
  process.exitCode = code;
  if (next && next.exitCode === null) next.kill();
  if (backend.exitCode === null) backend.kill();
}
process.on("SIGINT", () => stop(0));
process.on("SIGTERM", () => stop(0));
backend.on("error", (error) => { console.error(error.message); stop(1); });
backend.on("exit", () => stop(1));

createInterface({ input: backend.stdout }).on("line", (line) => {
  const match = line.match(/^Archive service ready on port (\d+)$/);
  if (!match || next || stopping) return;
  next = spawn(process.execPath, [
    "node_modules/next/dist/bin/next", process.argv[2], "--hostname", "127.0.0.1", "--port", port,
  ], { cwd, stdio: "inherit", env: { ...process.env, YADAM_PORT: port, YADAM_BACKEND_PORT: match[1] } });
  next.on("error", (error) => { console.error(error.message); stop(1); });
  next.on("exit", (code) => stop(code ?? 1));
});
