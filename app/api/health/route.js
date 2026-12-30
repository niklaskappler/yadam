export const dynamic = "force-dynamic";

// Open to monitoring without a password, so it only says whether the archive service answers.
export async function GET() {
  try {
    const response = await fetch(`http://127.0.0.1:${process.env.YADAM_BACKEND_PORT}/api/health`, { cache: "no-store", signal: AbortSignal.timeout(4000) });
    if (response.ok) return Response.json({ ok: true });
  } catch { /* reported below */ }
  return Response.json({ ok: false }, { status: 503 });
}
