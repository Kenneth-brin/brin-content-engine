"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

const STALE_MS = 60_000; // coming back after a minute or more fetches fresh numbers
const EVERY_MS = 5 * 60_000; // and a page left open on a screen stays current

/** Keeps the dashboard current without a reload: on returning to the tab, and every few minutes while it is visible. */
export function RefreshOnReturn() {
  const router = useRouter();
  useEffect(() => {
    let last = Date.now();
    const refresh = () => {
      last = Date.now();
      router.refresh();
    };
    const onVisible = () => {
      if (document.visibilityState === "visible" && Date.now() - last > STALE_MS) refresh();
    };
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") refresh();
    }, EVERY_MS);
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("focus", onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("focus", onVisible);
    };
  }, [router]);
  return null;
}
