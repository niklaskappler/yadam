export function isLocalRequest(request) {
  const port = process.env.YADAM_PORT || "8765";
  const hosts = [`localhost:${port}`, `127.0.0.1:${port}`];
  const host = request.headers.get("host");
  const origin = request.headers.get("origin");
  return hosts.includes(host)
    && (!origin || hosts.some((allowed) => origin === `http://${allowed}`))
    && request.headers.get("sec-fetch-site") !== "cross-site";
}
