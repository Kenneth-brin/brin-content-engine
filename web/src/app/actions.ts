"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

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
