"use client";

import { useEffect, useState } from "react";

import Counter from "@/components/Counter";
import type { Overview } from "@/lib/engine-types";
import { when } from "@/lib/format";

import { minutesToCutoff } from "./spend-figure";

/** Today's idea: the pick, or how long until the engine picks at 3 PM (engine's clock). */
export function TodayTile({ ideas, serverNow }: { ideas: Overview["ideas"]; serverNow: string }) {
  const [left, setLeft] = useState<number | null>(() => minutesToCutoff(new Date(serverNow)));
  useEffect(() => {
    const timer = window.setInterval(() => setLeft(minutesToCutoff(new Date())), 15_000);
    return () => window.clearInterval(timer);
  }, []);
  const { pick, list } = ideas;
  const sent = `${list.length} idea${list.length === 1 ? "" : "s"} sent`;
  return (
    <div className="flex h-full flex-col gap-3">
      <h2 className="text-sm font-medium text-muted-foreground">Today</h2>
      {pick ? (
        <>
          <p className="font-heading text-2xl leading-tight text-balance">{pick.title}</p>
          <p className="mt-auto text-sm text-muted-foreground">
            {pick.automatic ? "Picked at 3 PM" : `Picked by ${pick.by.split("@")[0]}`} · {when(pick.at)}
          </p>
        </>
      ) : list.length === 0 ? (
        <p className="text-muted-foreground">No ideas yet. They go out at 8 AM.</p>
      ) : left !== null ? (
        <>
          <div
            className="flex items-baseline gap-1"
            role="timer"
            aria-label={`Picks in ${Math.floor(left / 60)} hours ${left % 60} minutes`}
          >
            <Counter value={Math.floor(left / 60)} fontSize={44} fontWeight={600} tabular />
            <span className="text-xl text-muted-foreground">h</span>
            <Counter value={left % 60} minDigits={2} fontSize={44} fontWeight={600} tabular />
            <span className="text-xl text-muted-foreground">m</span>
          </div>
          <p className="mt-auto text-sm text-muted-foreground">until the pick · {sent}</p>
        </>
      ) : (
        <p className="text-muted-foreground">Picking now · {sent}</p>
      )}
    </div>
  );
}
