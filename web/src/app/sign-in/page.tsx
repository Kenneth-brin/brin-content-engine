import type { Metadata } from "next";

import { AskForLinkForm } from "@/components/sign-in/forms";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <main className="mx-auto grid w-full max-w-sm gap-6 px-5 py-16">
      <h1 className="font-heading text-3xl">Content engine</h1>
      <p className="text-muted-foreground">For Kenneth and the founder. No password: we email you a link.</p>
      <AskForLinkForm />
    </main>
  );
}
