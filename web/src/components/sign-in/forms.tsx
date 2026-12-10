"use client";

import { CircleAlert } from "lucide-react";
import Link from "next/link";
import { useActionState, useRef, useState } from "react";

import { askForLink, completeSignIn, type AskState, type CompleteState } from "@/app/sign-in/actions";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** What is wrong with the address, in plain words, or null. Checked here so the browser's own popup never shows. */
function emailProblem(value: string): string | null {
  const email = value.trim();
  if (!email) return "Enter your email address.";
  if (!EMAIL.test(email)) return "That doesn't look like an email address. Check it and try again.";
  return null;
}

export function AskForLinkForm() {
  const [state, action, pending] = useActionState<AskState, FormData>(askForLink, { status: "idle" });
  const [email, setEmail] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [sentAs, setSentAs] = useState<string | null>(null); // the address the server's answer is about
  const input = useRef<HTMLInputElement>(null);
  if (state.status === "sent") {
    return (
      <p role="status" className="text-base">
        If that address may sign in, a link is on its way. It works once, for 15 minutes.
      </p>
    );
  }
  // The server's message shows only until the address is changed; a problem found here, until typing starts.
  const shown = problem ?? (state.status === "error" && sentAs === email ? state.message : null);
  return (
    <form
      action={action}
      noValidate
      onSubmit={(event) => {
        const found = emailProblem(email);
        if (found) {
          event.preventDefault();
          setProblem(found);
          input.current?.focus();
          return;
        }
        setSentAs(email);
      }}
      className="grid gap-3"
    >
      <Label htmlFor="email">Your email</Label>
      <input
        ref={input}
        id="email"
        name="email"
        type="email"
        inputMode="email"
        autoComplete="email"
        aria-required="true"
        aria-invalid={shown ? true : undefined}
        aria-describedby={shown ? "email-problem" : undefined}
        maxLength={320}
        value={email}
        onChange={(event) => {
          setEmail(event.target.value);
          setProblem(null);
        }}
        className="h-11 rounded-md border border-input bg-card px-3 text-base outline-none transition-colors focus-visible:ring-2 focus-visible:ring-ring aria-invalid:border-destructive aria-invalid:focus-visible:ring-destructive/30"
      />
      {shown && (
        <p id="email-problem" role="alert" className="flex items-start gap-1.5 text-sm text-destructive">
          <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {shown}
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
