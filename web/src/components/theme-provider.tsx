"use client";

import { ThemeProvider as Themes } from "next-themes";
import type { ReactNode } from "react";

/** Light by default; dark when chosen with the switch. The choice is kept in this browser only. */
export function ThemeProvider({ children }: { children: ReactNode }) {
  return (
    <Themes attribute="class" defaultTheme="light" enableSystem={false} disableTransitionOnChange storageKey="engine-theme">
      {children}
    </Themes>
  );
}
