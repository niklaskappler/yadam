import type { NextRequest } from "next/server";
import { refuse } from "../../access";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

async function proxy(request: NextRequest, { params }: RouteContext<"/api/[...segments]">) {
  const refusal = refuse(request);
  if (refusal) return refusal;

  const backend = process.env.YADAM_BACKEND_PORT;
  if (!backend) return Response.json({ error: "Archive service is unavailable." }, { status: 503 });
  const segments = (await params).segments;
  const path = segments.map(encodeURIComponent).join("/");
  const prefix = ["download", "preview", "thumbnail"].includes(segments[0]) ? "" : "/api";
  const headers = new Headers();
  for (const name of ["content-type", "content-length", "range"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  try {
    const response = await fetch(`http://127.0.0.1:${backend}${prefix}/${path}${request.nextUrl.search}`, {
      method: request.method,
      headers,
      body: request.body,
      // Uploads are passed on while they arrive. The option is missing in the types of fetch.
      ...{ duplex: "half" },
      cache: "no-store",
      signal: request.signal,
    });
    const output = new Headers();
    for (const name of ["accept-ranges", "cache-control", "content-disposition", "content-length",
      "content-range", "content-security-policy", "content-type", "referrer-policy", "x-content-type-options"]) {
      const value = response.headers.get(name);
      if (value) output.set(name, value);
    }
    return new Response(response.body, { status: response.status, headers: output });
  } catch {
    return Response.json({ error: "Could not reach the local archive service." }, { status: 502 });
  }
}

export { proxy as GET, proxy as HEAD, proxy as POST, proxy as PUT, proxy as DELETE };
