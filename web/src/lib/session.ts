// The signed-in browser. The cookie holds only the engine's session token; the engine decides,
// on every call, whether it is still good (signed out, expired, or the address removed).
import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { SignedOut } from "./engine";
import { SESSION_COOKIE, SESSION_TOKEN } from "./session-cookie";

export { SESSION_COOKIE };

export async function sessionToken(): Promise<string | null> {
  const value = (await cookies()).get(SESSION_COOKIE)?.value ?? "";
  return SESSION_TOKEN.test(value) ? value : null;
}

/** The session, or straight to the sign-in page. */
export async function requireSession(): Promise<string> {
  const token = await sessionToken();
  if (!token) redirect("/sign-in");
  return token;
}

/** Run a call that needs a session; a session the engine no longer accepts goes to sign-in. */
export async function withSession<T>(call: (session: string) => Promise<T>): Promise<T> {
  const session = await requireSession();
  try {
    return await call(session);
  } catch (error) {
    if (error instanceof SignedOut) redirect("/sign-in");
    throw error;
  }
}

export async function saveSession(token: string, expiresAt: string): Promise<void> {
  (await cookies()).set(SESSION_COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    expires: new Date(expiresAt),
  });
}

export async function clearSession(): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
}
