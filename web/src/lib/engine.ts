// Server side only: talks to the engine's private API (engine/dashboard/api.py) over the
// container's own address. Never imported by client components. The engine holds every rule
// about who may sign in, what is shown and the pause switch; this file only carries calls.
import "server-only";

import type { Overview, PostDetail, PostList } from "./engine-types";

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
    return new Response("The service could not be reached just now. Nothing was changed. Try again in a few minutes.", {
      status: 503,
      headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" },
    });
  }
}
