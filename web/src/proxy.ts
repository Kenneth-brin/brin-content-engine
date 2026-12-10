// Signed-out visitors never get a dashboard page. Before anything is drawn, a request without a session cookie
// for anything but the public paths is sent to the sign-in page. This is the quick check (the cookie's shape);
// the dashboard's layout then asks the engine whether the session is still good before drawing anything, and
// the engine checks it again on every call for data.
import { NextResponse, type NextRequest } from "next/server";

import { SESSION_COOKIE, SESSION_TOKEN } from "@/lib/session-cookie";

// Open to everyone: signing in, the health check, and marketing's links from the ideas email.
const PUBLIC = [/^\/sign-in(?:\/|$)/, /^\/health$/, /^\/pick\//, /^\/suggest\//];

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (PUBLIC.some((path) => path.test(pathname))) return NextResponse.next();
  if (SESSION_TOKEN.test(request.cookies.get(SESSION_COOKIE)?.value ?? "")) return NextResponse.next();
  return NextResponse.redirect(new URL("/sign-in", request.url));
}

export const config = {
  // Not for Next.js's own files, the static images and fonts, or /api (no such pages: those stay not found).
  matcher: ["/((?!api/|_next/static|_next/image|favicon\\.ico|.*\\.(?:svg|png|jpg|jpeg|ico|woff2?)$).*)"],
};
