import { spawn, spawnSync } from "node:child_process";
import { hostname, networkInterfaces } from "node:os";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const cwd = fileURLToPath(new URL("../", import.meta.url));
const port = process.env.YADAM_PORT || "8765";
const mode = process.argv[2];
// macOS announces its own .local name, which can differ from the hostname.
const bonjour = process.platform === "darwin"
  && spawnSync("scutil", ["--get", "LocalHostName"], { encoding: "utf8" }).stdout?.trim();
const address = process.env.YADAM_BIND || (mode === "dev" ? "0.0.0.0" : "127.0.0.1");
const network = address === "0.0.0.0" && !process.env.YADAM_HOSTS ? [
  ...Object.values(networkInterfaces()).flat()
    .filter(({ family, internal }) => family === "IPv4" && !internal).map((entry) => entry.address),
  `${bonjour || hostname().replace(/\.local$/i, "")}.local`.toLowerCase(),
] : [];
const backend = spawn(process.env.YADAM_PYTHON || "python3", [
  "-m", "server", "--port", "0",
  ...(process.env.YADAM_ARCHIVE ? ["--archive", process.env.YADAM_ARCHIVE] : []),
  ...(process.env.YADAM_INPUT ? ["--input", process.env.YADAM_INPUT] : []),
], { cwd, stdio: ["ignore", "pipe", "inherit"] });

let next;
let worker;
let stopping = false;
function stop(code) {
  if (stopping) return;
  stopping = true;
  process.exitCode = code;
  if (next && next.exitCode === null) next.kill();
  if (worker && worker.exitCode === null) worker.kill();
  if (backend.exitCode === null) backend.kill();
}
// Previews are a comfort. If they stop, the app goes on without them and they are tried again.
function startWorker(backendPort) {
  if (stopping) return;
  worker = spawn(process.execPath, ["scripts/pictures.ts"], { cwd, stdio: ["ignore", "inherit", "inherit"], env: { ...process.env, YADAM_BACKEND_PORT: backendPort } });
  worker.on("error", (error) => console.error(error.message));
  worker.on("exit", () => { if (!stopping) setTimeout(startWorker, 10_000, backendPort).unref(); });
}
process.on("SIGINT", () => stop(0));
process.on("SIGTERM", () => stop(0));
backend.on("error", (error) => { console.error(error.message); stop(1); });
backend.on("exit", () => stop(1));

createInterface({ input: backend.stdout }).on("line", (line) => {
  const match = line.match(/^Archive service ready on port (\d+)$/);
  if (!match || next || stopping) return;
  next = spawn(process.execPath, [
    "node_modules/next/dist/bin/next", mode, "--hostname", address, "--port", port,
  ], { cwd, stdio: "inherit", env: {
    NEXT_TELEMETRY_DISABLED: "1", ...process.env, YADAM_PORT: port, YADAM_BACKEND_PORT: match[1], YADAM_NETWORK_HOSTS: network.join(","),
  } });
  startWorker(match[1]);
  if (network.length) console.log(`On your network: ${network.map((name) => `http://${name}:${port}`).join("  ")}`);
  next.on("error", (error) => { console.error(error.message); stop(1); });
  next.on("exit", (code) => stop(code ?? 1));
});
