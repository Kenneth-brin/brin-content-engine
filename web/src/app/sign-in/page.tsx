import type { Metadata } from "next";

import { AskForLinkForm } from "@/components/sign-in/forms";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <main className="mx-auto grid w-full max-w-sm content-center gap-6 px-5 py-16 sm:min-h-[80vh]">
      <div className="flex items-center gap-2.5">
        {/* eslint-disable-next-line @next/next/no-img-element -- a tiny local SVG */}
        <img src="/brin-mark.svg" alt="" width={30} height={30} />
        <span className="font-heading text-xl">Brin content engine</span>
      </div>
      <div className="grid gap-5 rounded-2xl border border-border bg-card p-6 shadow-card">
        <div className="grid gap-1.5">
          <h1 className="font-heading text-2xl">Sign in</h1>
          <p className="text-sm text-muted-foreground">No password: we email you a link.</p>
        </div>
        <AskForLinkForm />
      </div>
    </main>
  );
}
