"use client";

import Link from "next/link";
import { useActionState } from "react";

import { askForLink, completeSignIn, type AskState, type CompleteState } from "@/app/sign-in/actions";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";

export function AskForLinkForm() {
  const [state, action, pending] = useActionState<AskState, FormData>(askForLink, { status: "idle" });
  if (state.status === "sent") {
    return (
      <p role="status" className="text-base">
        If that address may sign in, a link is on its way. It works once, for 15 minutes.
      </p>
    );
  }
  return (
    <form action={action} className="grid gap-3">
      <Label htmlFor="email">Your email</Label>
      <input
        id="email"
        name="email"
        type="email"
        autoComplete="email"
        required
        maxLength={320}
        className="h-11 rounded-md border border-input bg-card px-3 text-base outline-none focus-visible:ring-2 focus-visible:ring-ring"
      />
      {state.status === "error" && (
        <p role="alert" className="text-sm text-destructive">
          {state.message}
        </p>
      )}
      <Button type="submit" disabled={pending} className="h-11">
        {pending ? "Sending…" : "Email me a sign-in link"}
      </Button>
    </form>
  );
}

export function CompleteSignInForm({ token }: { token: string }) {
  const [state, action, pending] = useActionState<CompleteState>(completeSignIn.bind(null, token), {});
  if (state.message) {
    return (
      <div className="grid gap-4">
        <p role="alert">{state.message}</p>
        <Link href="/sign-in" className="w-fit rounded-md bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground no-underline">
          Get a new link
        </Link>
      </div>
    );
  }
  return (
    <form action={action} className="grid gap-3">
      <Button type="submit" disabled={pending} className="h-11">
        {pending ? "Signing in…" : "Sign in"}
      </Button>
    </form>
  );
}
