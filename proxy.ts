import { type NextRequest, NextResponse } from "next/server";
import { refuse } from "./app/access";

export function proxy(request: NextRequest) {
  // Following a link from another website to a page is fine. The API checks where requests come from.
  const page = new Request(request.url, { headers: { host: request.headers.get("host") ?? "", authorization: request.headers.get("authorization") ?? "" } });
  return refuse(page) ?? NextResponse.next();
}

// The API checks access itself, because Next.js limits the size of uploads that pass through here.
export const config = { matcher: "/((?!api/|_next/).*)" };
