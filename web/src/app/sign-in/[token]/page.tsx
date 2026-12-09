import type { Metadata } from "next";
import { Suspense } from "react";

import { CompleteSignInForm } from "@/components/sign-in/forms";

export const metadata: Metadata = { title: "Sign in" };

// Opening the link only shows this page (email scanners open every link); pressing the
// button signs in.
export default function UseLinkPage({ params }: PageProps<"/sign-in/[token]">) {
  return (
    <main className="mx-auto grid w-full max-w-sm gap-6 px-5 py-16">
      <h1 className="font-heading text-3xl">Sign in to the content engine</h1>
      <Suspense fallback={null}>
        <Form params={params} />
      </Suspense>
    </main>
  );
}

async function Form({ params }: { params: PageProps<"/sign-in/[token]">["params"] }) {
  const { token } = await params;
  return <CompleteSignInForm token={token} />;
}
