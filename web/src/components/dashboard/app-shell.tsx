import { CircleHelp } from "lucide-react";
import Link from "next/link";
import { Suspense, type ReactNode } from "react";

import { signOut } from "@/app/actions";
import { Button } from "@/components/ui/button";

import { RefreshOnReturn } from "./refresh-on-return";
import { SectionList, SectionNav } from "./section-nav";
import { ThemeToggle } from "./theme-toggle";

// The header and the page area. Static, so it is part of the prerendered shell; only the section
// links read the address, behind their own boundary.
export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-full flex-col">
      <RefreshOnReturn />
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-primary px-4 py-2 text-primary-foreground no-underline focus:not-sr-only focus:fixed focus:left-4 focus:top-3"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-30 border-b border-border bg-background/90 backdrop-blur-sm">
        <div className="mx-auto grid w-full max-w-6xl grid-cols-[1fr_auto] items-center gap-x-4 gap-y-3 px-5 py-3 md:grid-cols-[1fr_auto_1fr]">
          <Link
            href="/"
            className="flex items-center gap-2.5 justify-self-start rounded-md text-foreground no-underline focus-visible:outline-2 focus-visible:outline-ring"
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- a tiny local SVG */}
            <img src="/brin-mark.svg" alt="" width={26} height={26} />
            <span className="font-heading text-lg leading-none">Content engine</span>
          </Link>
          <nav aria-label="Sections" className="order-3 col-span-2 min-w-0 justify-self-center max-sm:w-full md:order-none md:col-span-1">
            <Suspense fallback={<SectionList active={null} />}>
              <SectionNav />
            </Suspense>
          </nav>
          <div className="flex items-center gap-1 justify-self-end">
            <Link
              href="/help"
              aria-label="Help"
              title="Help"
              className="grid size-10 place-items-center rounded-full text-foreground transition-colors hover:bg-foreground/[0.07] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              <CircleHelp className="size-[21px]" aria-hidden="true" />
            </Link>
            <ThemeToggle />
            <form action={signOut}>
              <Button type="submit" variant="ghost" size="sm">
                Sign out
              </Button>
            </form>
          </div>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-5 pb-16 pt-8 outline-none">
        {children}
      </main>
    </div>
  );
}
