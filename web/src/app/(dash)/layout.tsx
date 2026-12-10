import { Suspense, type ReactNode } from "react";

import { AppShell } from "@/components/dashboard/app-shell";
import { api, Unreachable } from "@/lib/engine";
import { withSession } from "@/lib/session";

// Every signed-in page: the header and the section navigation, drawn only once the engine has confirmed the
// session (proxy.ts already sent anyone without a session cookie to sign in). Each page still checks the
// session itself, and the engine checks it on every call for data.
export default function DashLayout({ children }: LayoutProps<"/">) {
  return (
    <Suspense fallback={null}>
      <SignedIn>{children}</SignedIn>
    </Suspense>
  );
}

async function SignedIn({ children }: { children: ReactNode }) {
  try {
    await withSession(api.me); // a session the engine no longer accepts goes to sign in, frame unseen
  } catch (error) {
    // The engine is down: draw the frame, and each page shows its own "Try again" without any data.
    if (!(error instanceof Unreachable)) throw error;
  }
  return <AppShell>{children}</AppShell>;
}
