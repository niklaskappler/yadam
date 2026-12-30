import { refuse } from "../../access";

interface Candidate {
  id?: string;
  urls?: { regular?: string };
  links?: { html?: string; download_location?: string };
  user?: { name?: string; links?: { html?: string } };
}

export const runtime = "nodejs";

function unsplashUrl(value: string | undefined, hostname: string) {
  try {
    const url = new URL(value ?? "");
    return url.protocol === "https:" && url.hostname === hostname ? url : null;
  } catch {
    return null;
  }
}

function referral(value?: string) {
  const url = unsplashUrl(value, "unsplash.com");
  if (!url) return "";
  url.searchParams.set("utm_source", "yadam");
  url.searchParams.set("utm_medium", "referral");
  return url.href;
}

export async function POST(request: Request) {
  const refusal = refuse(request);
  if (refusal) return refusal;
  const key = process.env.UNSPLASH_ACCESS_KEY;
  if (!key) return Response.json({ photo: null });

  try {
    const { seen } = await request.json() as { seen?: unknown };
    if (!Array.isArray(seen) || seen.length > 256 || seen.some((id) => typeof id !== "string" || id.length > 100)) {
      return Response.json({ error: "Invalid photo history." }, { status: 400 });
    }
    const headers = { Authorization: "Client-ID " + key, "Accept-Version": "v1" };
    const options: RequestInit = { headers, cache: "no-store", signal: AbortSignal.timeout(2500), redirect: "error" };
    const response = await fetch("https://api.unsplash.com/photos/random?orientation=landscape&content_filter=high&count=12", options);
    if (!response.ok) return Response.json({ photo: null });
    const candidates = await response.json() as Candidate[];
    if (!Array.isArray(candidates)) return Response.json({ photo: null });
    for (const candidate of candidates) {
      if (!candidate.id || seen.includes(candidate.id)) continue;
      const image = unsplashUrl(candidate.urls?.regular, "images.unsplash.com");
      const source = referral(candidate.links?.html);
      const profile = referral(candidate.user?.links?.html);
      const tracker = unsplashUrl(candidate.links?.download_location, "api.unsplash.com");
      if (!image || !source || !profile || !candidate.user?.name ||
          tracker?.pathname !== "/photos/" + candidate.id + "/download") continue;
      image.searchParams.set("w", "1440");
      // Unsplash counts choosing a background as a download event. The preview uses the hotlinked image.
      const tracked = await fetch(tracker, options);
      if (!tracked.ok) return Response.json({ photo: null });
      return Response.json({ photo: { id: candidate.id, image: image.href, source, profile, author: candidate.user.name } });
    }
  } catch {
    // The local deck is available if Unsplash cannot supply a photo.
  }
  return Response.json({ photo: null });
}
