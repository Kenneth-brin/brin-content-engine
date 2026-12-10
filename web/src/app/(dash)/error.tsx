"use client";

import { RotateCw } from "lucide-react";
import { useTransition } from "react";

// Inside the app (header and navigation stay): the engine did not answer. Reading only, so nothing changed.
export default function DashError({ retry }: { error: unknown; retry: () => void }) {
  const [pending, start] = useTransition();
  return (
    <div className="grid max-w-md gap-4 py-16" role="alert">
      <h1 className="font-heading text-3xl">The engine is not answering</h1>
      <p className="text-muted-foreground">Nothing was changed. It is usually back within a minute, for example after a deploy.</p>
      <button
        type="button"
        onClick={() => start(() => retry())}
        disabled={pending}
        className="flex w-fit items-center gap-2 rounded-full bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-60"
      >
        <RotateCw className={`size-4 ${pending ? "animate-spin motion-reduce:animate-none" : ""}`} aria-hidden="true" />
        {pending ? "Trying…" : "Try again"}
      </button>
    </div>
  );
}
