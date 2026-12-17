// Server side only: talks to the engine's private API (engine/dashboard/api.py) over the
// container's own address. Never imported by client components. The engine holds every rule
// about who may sign in, what is shown and the pause switch; this file only carries calls.
import "server-only";

import type { Insights, Overview, PostDetail, PostList, Weeks } from "./engine-types";

const ENGINE_URL = process.env.ENGINE_URL ?? "http://127.0.0.1:8000";

export class SignedOut extends Error {}
export class Unreachable extends Error {}

type Call = { method?: "GET" | "POST"; body?: object; session?: string };

function internalToken(): string {
  const token = process.env.INTERNAL_API_TOKEN;
  if (!token) throw new Unreachable("INTERNAL_API_TOKEN is not set");
  return token;
}

/** One call to the engine. 401 means the session is gone; anything else unexpected is "unreachable". */
export async function engine(path: string, { method = "GET", body, session }: Call = {}): Promise<Response> {
  const headers: Record<string, string> = { "X-Internal-Token": internalToken() };
  if (session) headers.Authorization = `Bearer ${session}`;
  if (body) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`${ENGINE_URL}${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
  } catch {
    throw new Unreachable("The engine could not be reached");
  }
  if (response.status === 401) throw new SignedOut();
  return response;
}

async function json<T>(path: string, call: Call): Promise<T> {
  const response = await engine(path, call);
  if (!response.ok) throw new Unreachable(`The engine answered ${response.status}`);
  return (await response.json()) as T;
}

export const api = {
  askForLink: (email: string) => engine("/api/dash/sign-in", { method: "POST", body: { email } }),
  completeSignIn: (token: string) => engine("/api/dash/sign-in/complete", { method: "POST", body: { token } }),
  signOut: (session: string) => engine("/api/dash/sign-out", { method: "POST", session }),
  me: (session: string) => json<{ email: string }>("/api/dash/me", { session }),
  overview: (session: string) => json<Overview>("/api/dash/overview", { session }),
  posts: (session: string, before?: number) =>
    json<PostList>(`/api/dash/posts${before ? `?before=${before}` : ""}`, { session }),
  post: async (session: string, id: number): Promise<PostDetail | null> => {
    const response = await engine(`/api/dash/posts/${id}`, { session });
    if (response.status === 404) return null;
    if (!response.ok) throw new Unreachable(`The engine answered ${response.status}`);
    return (await response.json()) as PostDetail;
  },
  media: (session: string, id: number) => engine(`/api/dash/posts/${id}/media`, { session }),
  thumb: (session: string, id: number) => engine(`/api/dash/posts/${id}/thumb`, { session }),
  insights: (session: string) => json<Insights>("/api/dash/insights", { session }),
  weeks: (session: string, count = 8) => json<Weeks>(`/api/dash/weeks?count=${count}`, { session }),
  withdraw: async (session: string, id: number): Promise<{ ok: boolean; message: string }> => {
    const response = await engine(`/api/dash/posts/${id}/withdraw`, { method: "POST", session });
    if (response.status === 200 || response.status === 409) return (await response.json()) as { ok: boolean; message: string };
    if (response.status === 404) return { ok: false, message: "That post no longer exists." };
    throw new Unreachable(`The engine answered ${response.status}`);
  },
  reviewAgain: async (session: string, id: number): Promise<{ ok: boolean; message: string }> => {
    const response = await engine(`/api/dash/posts/${id}/review-again`, { method: "POST", session });
    if (response.status === 200 || response.status === 409) return (await response.json()) as { ok: boolean; message: string };
    if (response.status === 404) return { ok: false, message: "That post no longer exists." };
    throw new Unreachable(`The engine answered ${response.status}`);
  },
  pause: (session: string) => json<{ paused: boolean }>("/api/dash/pause", { method: "POST", session }),
  resume: (session: string) => json<{ paused: boolean }>("/api/dash/resume", { method: "POST", session }),
};

/** Marketing's email links (/pick, /suggest) and /health: passed through to the engine as they are. */
export async function passThrough(request: Request, path: string): Promise<Response> {
  const init: RequestInit = { method: request.method, cache: "no-store", redirect: "manual" };
  if (request.method === "POST") {
    init.body = await request.arrayBuffer();
    init.headers = { "Content-Type": request.headers.get("content-type") ?? "application/x-www-form-urlencoded" };
  }
  try {
    const upstream = await fetch(`${ENGINE_URL}${path}`, { ...init, signal: AbortSignal.timeout(30_000) });
    const headers = new Headers();
    for (const name of ["content-type", "cache-control", "x-robots-tag", "referrer-policy"]) {
      const value = upstream.headers.get(name);
      if (value) headers.set(name, value);
    }
    return new Response(upstream.body, { status: upstream.status, headers });
  } catch {
    const page =
      '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
      '<meta name="robots" content="noindex"><title>Please try again shortly</title></head>' +
      '<body style="margin:0;background:#faf7f1;color:#1e1810;font:16px/1.5 Geist,Helvetica,Arial,sans-serif">' +
      '<main style="max-width:620px;margin:0 auto;padding:40px 20px"><h1 style="font:600 26px Fraunces,Georgia,serif;margin:0 0 16px">' +
      "Please try again shortly</h1><p>The content engine could not be reached just now. Nothing was changed. " +
      "Open the link from the email again in a few minutes.</p></main></body></html>";
    return new Response(page, {
      status: 503,
      headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "retry-after": "60" },
    });
  }
}
