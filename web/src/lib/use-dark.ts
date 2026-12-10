"use client";

import { useTheme } from "next-themes";

/** Whether the page is dark (the switch's choice; light until one is made). For canvas effects and
 *  components that need a real colour rather than a CSS variable. */
export function useDark(): boolean {
  return useTheme().resolvedTheme === "dark";
}
