import type { Metadata } from "next";
import { Suspense } from "react";

import { CompleteSignInForm } from "@/components/sign-in/forms";

export const metadata: Metadata = { title: "Sign in" };

// Opening the link only shows this page (email scanners open every link); pressing the
// button signs in.
export default function UseLinkPage({ params }: PageProps<"/sign-in/[token]">) {
  return (
    <main className="mx-auto grid w-full max-w-sm content-center gap-6 px-5 py-16 sm:min-h-[80vh]">
      <div className="flex items-center gap-2.5">
        {/* eslint-disable-next-line @next/next/no-img-element -- a tiny local SVG */}
        <img src="/brin-mark.svg" alt="" width={30} height={30} />
        <span className="font-heading text-xl">Brin content engine</span>
      </div>
      <div className="grid gap-5 rounded-2xl border border-border bg-card p-6 shadow-card">
        <h1 className="font-heading text-2xl">Sign in</h1>
        <Suspense fallback={null}>
          <Form params={params} />
        </Suspense>
      </div>
    </main>
  );
}

async function Form({ params }: { params: PageProps<"/sign-in/[token]">["params"] }) {
  const { token } = await params;
  return <CompleteSignInForm token={token} />;
}
