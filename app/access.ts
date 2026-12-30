import { createHash, timingSafeEqual } from "node:crypto";
import { isIP } from "node:net";

const digest = (value: string) => createHash("sha256").update(value).digest();

// Other websites can point a name of their own at this server, but never an IP address. So only names need to be listed.
function isKnownHost(host: string) {
  try {
    const { hostname } = new URL("http://" + host);
    const names = [process.env.YADAM_HOSTS, process.env.YADAM_NETWORK_HOSTS].join(",").toLowerCase().split(",").map((name) => name.trim());
    return hostname === "localhost" || isIP(hostname.replace(/^\[|\]$/g, "")) > 0 || names.filter(Boolean).includes(hostname);
  } catch {
    return false;
  }
}

function isSameOrigin(request: Request, host: string) {
  const origin = request.headers.get("origin");
  if (request.headers.get("sec-fetch-site") === "cross-site") return false;
  if (!origin) return true;
  try { return new URL(origin).host === new URL(new URL(origin).protocol + "//" + host).host; } catch { return false; }
}

function hasPassword(request: Request) {
  const password = process.env.YADAM_PASSWORD;
  if (!password) return true;
  const [scheme, value = ""] = (request.headers.get("authorization") ?? "").split(" ");
  if (scheme.toLowerCase() !== "basic") return false;
  const given = Buffer.from(value, "base64").toString("utf8");
  // Any user name works, since there is one shared library.
  return timingSafeEqual(digest(given.slice(given.indexOf(":") + 1)), digest(password));
}

// Returns the response for a request that must not go through, or null.
export function refuse(request: Request) {
  const host = request.headers.get("host") ?? "";
  if (!isKnownHost(host)) {
    return Response.json({ error: "This address is not allowed. Add its name to YADAM_HOSTS." }, { status: 403 });
  }
  if (!hasPassword(request)) {
    return Response.json({ error: "A password is required." }, { status: 401, headers: { "WWW-Authenticate": 'Basic realm="Yadam", charset="UTF-8"' } });
  }
  if (!isSameOrigin(request, host)) return Response.json({ error: "Requests from other websites are not allowed." }, { status: 403 });
  return null;
}
