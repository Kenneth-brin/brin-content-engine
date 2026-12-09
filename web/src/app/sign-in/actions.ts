"use server";

import { redirect } from "next/navigation";

import { api, Unreachable } from "@/lib/engine";
import { saveSession } from "@/lib/session";

export type AskState = { status: "idle" | "sent" | "error"; message?: string };

/** Ask for a sign-in link. The answer is the same whatever the address (the engine decides). */
export async function askForLink(_: AskState, form: FormData): Promise<AskState> {
  const email = String(form.get("email") ?? "").trim().slice(0, 320);
  if (!email.includes("@")) return { status: "error", message: "Enter your email address." };
  try {
    const response = await api.askForLink(email);
    if (!response.ok) throw new Unreachable(String(response.status));
  } catch {
    return { status: "error", message: "The engine could not be reached just now. Try again in a minute." };
  }
  return { status: "sent" };
}

export type CompleteState = { message?: string };

/** Use the emailed link: the engine makes a session, kept in an HttpOnly cookie. */
export async function completeSignIn(token: string): Promise<CompleteState> {
  let body: { ok: boolean; session?: string; expires_at?: string; error?: string };
  try {
    const response = await api.completeSignIn(token);
    body = await response.json();
  } catch {
    return { message: "The engine could not be reached just now. Try again in a minute." };
  }
  if (!body.ok || !body.session || !body.expires_at) {
    return { message: body.error ?? "This sign-in link is not valid. Ask for a new one." };
  }
  await saveSession(body.session, body.expires_at);
  redirect("/");
}
