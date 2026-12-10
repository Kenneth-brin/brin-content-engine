"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import MagicBento from "@/components/MagicBento";
import type { Overview } from "@/lib/engine-types";
import { useFirstEntrance } from "@/lib/first-entrance";
import { useDark } from "@/lib/use-dark";

import { EngineTile } from "./engine-switch";
import { SpendFigure } from "./spend-figure";
import { StageDot } from "./stage";
import { TodayTile } from "./today-tile";

/** The time, starting from the server's (so the first paint matches) and kept current each minute. */
function useNow(serverNow: string): number {
  const [now, setNow] = useState(() => new Date(serverNow).getTime());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

const SHORT_STATUS: Record<string, string> = {
  with_poster: "With founder",
  with_marketing: "With marketing",
  reading_feedback: "Reading feedback",
  handing_off: "Sending",
  no_template: "No template",
};

export function OverviewBento({ data }: { data: Overview }) {
  const dark = useDark();
  const now = useNow(data.now);
  const intro = useFirstEntrance("overview");

  const posts = (
    <div className="flex h-full min-h-0 flex-col gap-2">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-medium text-muted-foreground">Latest posts</h2>
        <Link href="/posts" className="rounded-md px-2 py-1.5 text-sm no-underline hover:underline">
          All posts
        </Link>
      </div>
      {data.pieces.length === 0 ? (
        <p className="text-muted-foreground">None yet.</p>
      ) : (
        <ul className="grid min-w-0 gap-0.5">
          {data.pieces.slice(0, 4).map((p) => (
            <li key={p.id} className="min-w-0">
              <Link
                href={`/posts/${p.id}`}
                className="flex min-w-0 items-center gap-3 rounded-md px-2 py-1.5 text-foreground no-underline hover:bg-foreground/5 focus-visible:outline-2 focus-visible:outline-ring"
              >
                <StageDot stage={p.stage} />
                <span className="min-w-0 flex-1 truncate">{p.title}</span>
                <span className="shrink-0 text-sm text-muted-foreground">{SHORT_STATUS[p.status] ?? p.status_label}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );

  return (
    <MagicBento
      columns={3}
      rowHeight={236}
      gap={14}
      radius={20}
      theme={dark ? "dark" : "light"}
      glowColor="#6078ea"
      enableStars={false}
      enableTilt={false}
      enableMagnetism={false}
      clickEffect={false}
      textAutoHide={false}
      intro={intro}
      items={[
        {
          id: "spend",
          colSpan: 2,
          content: <SpendFigure byDay={data.spend.by_day} spent={data.spend.spent} cap={data.spend.cap} today={data.today} trend />,
        },
        { id: "today", content: <TodayTile ideas={data.ideas} serverNow={data.now} /> },
        { id: "posts", colSpan: 2, content: posts },
        { id: "engine", content: <EngineTile data={data} now={now} /> },
      ]}
    />
  );
}
