"use client";

import { useEffect, useState } from "react";

// Entrances seen in this visit, by name. A page's tiles rise in the first time it opens; after that
// (a pause, a resume, the 5-minute refresh, coming back to the page) they stay still.
const seen = new Set<string>();

/** True the first time \`name\` is shown in this visit, false ever after. */
export function useFirstEntrance(name: string): boolean {
  const [first] = useState(() => !seen.has(name));
  useEffect(() => {
    seen.add(name);
  }, [name]);
  return first;
}
