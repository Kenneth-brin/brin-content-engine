"use client";

import { useTheme } from "next-themes";
import { useSyncExternalStore } from "react";

const noop = () => () => {};

/** Whether the page is dark (the switch's choice; light until one is made). For canvas effects and
 *  components that need a real colour rather than a CSS variable.
 *
 *  False until the page has loaded in the browser: the server cannot know the theme, so the first
 *  render must match its (light) HTML, or React keeps the server's colours and never repaints them.
 *  Right after loading, the real theme takes over and the components re-render with it. */
export function useDark(): boolean {
  const { resolvedTheme } = useTheme();
  const loaded = useSyncExternalStore(noop, () => true, () => false);
  return loaded && resolvedTheme === "dark";
}
