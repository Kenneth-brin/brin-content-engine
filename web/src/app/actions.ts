"use server";

import { revalidatePath } from "next/cache";
import { redirect, unstable_rethrow } from "next/navigation";

import { api } from "@/lib/engine";
import { clearSession, sessionToken, withSession } from "@/lib/session";

export async function pauseEngine(): Promise<void> {
  await withSession((session) => api.pause(session));
  revalidatePath("/");
}

export async function resumeEngine(): Promise<void> {
  await withSession((session) => api.resume(session));
  revalidatePath("/");
}

/** Withdraw a post. Called only when the Fuse Button's fuse has burned out (the undo window is over). */
export async function withdrawPost(id: number): Promise<{ ok: boolean; message: string }> {
  if (!Number.isInteger(id) || id <= 0) return { ok: false, message: "That post no longer exists." };
  let result: { ok: boolean; message: string };
  try {
    result = await withSession((session) => api.withdraw(session, id));
  } catch (error) {
    unstable_rethrow(error); // a redirect to sign-in is not a failure
    return { ok: false, message: "The engine could not be reached. Nothing was changed." };
  }
  revalidatePath("/", "layout");
  return result;
}

/** Ask the social poster to email the founder this post's review link again. The link goes to his inbox only. */
export async function reviewAgain(id: number): Promise<{ ok: boolean; message: string }> {
  if (!Number.isInteger(id) || id <= 0) return { ok: false, message: "That post no longer exists." };
  try {
    return await withSession((session) => api.reviewAgain(session, id));
  } catch (error) {
    unstable_rethrow(error); // a redirect to sign-in is not a failure
    return { ok: false, message: "The engine could not be reached. Nothing was sent." };
  }
}

export async function signOut(): Promise<void> {
  const session = await sessionToken();
  if (session) {
    try {
      await api.signOut(session);
    } catch {
      // The cookie goes anyway; the engine's session simply runs out.
    }
  }
  await clearSession();
  redirect("/sign-in");
}
