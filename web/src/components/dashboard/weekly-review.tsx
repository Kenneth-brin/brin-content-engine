"use client";

import { ChevronDown, MessageSquareQuote } from "lucide-react";
import { LayoutGroup, MotionConfig, motion } from "motion/react";
import { useState } from "react";

import type { Stage, Weeks } from "@/lib/engine-types";
import { day } from "@/lib/format";

import { ClosedPile, OpenPile, type PileItem } from "./pile";
import { StageDot } from "./stage";

type Week = Weeks["weeks"][number];

const COUNT_WORDS: [Stage, string][] = [
  ["done", "posted"],
  ["with_people", "waiting"],
  ["making", "being made"],
  ["stopped", "stopped"],
];

const SHORT: Record<string, string> = {
  posted: "Posted",
  with_poster: "With founder",
  rejected: "Rejected",
  with_marketing: "With marketing",
  not_posted: "Not posted",
  withdrawn: "Withdrawn",
  failed: "Failed",
  no_template: "No template",
};

function WeekRow({ week, startOpen }: { week: Week; startOpen: boolean }) {
  const [open, setOpen] = useState(startOpen);
  const title = week.this_week ? "This week" : `${day(week.start)} to ${day(week.end)}`;
  const comments = week.posts.filter((p) => p.feedback).length;
  const items: PileItem[] = week.posts.map((p) => ({
    id: p.id,
    title: p.title,
    thumb: p.has_media ? `/posts/${p.id}/thumb` : null,
    stage: p.stage,
    status: SHORT[p.status] ?? p.status_label,
    note: p.feedback,
  }));
  const group = `week-${week.start}`;
  return (
    <section aria-labelledby={group} className="border-b border-border">
      <div className="flex items-center gap-4 py-3">
        <h2 id={group} className="min-w-0 flex-1">
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            aria-controls={`${group}-cards`}
            className="flex w-full flex-wrap items-center gap-x-6 gap-y-1 rounded-lg py-2 text-left focus-visible:outline-2 focus-visible:outline-ring"
          >
          <span className="flex items-center gap-2 font-heading text-xl">
            <motion.span animate={{ rotate: open ? 0 : -90 }} className="inline-flex text-muted-foreground">
              <ChevronDown className="size-5" aria-hidden="true" />
            </motion.span>
            {title}
          </span>
          <span className="flex flex-wrap items-center gap-x-4 font-sans text-sm font-normal text-muted-foreground">
            {COUNT_WORDS.filter(([stage]) => week.counts[stage]).map(([stage, word]) => (
              <span key={stage} className="flex items-center gap-1.5">
                <StageDot stage={stage} />
                {week.counts[stage]} {word}
              </span>
            ))}
            {comments > 0 && (
              <span className="flex items-center gap-1.5 text-warn">
                <MessageSquareQuote className="size-4" aria-hidden="true" />
                {comments} comment{comments === 1 ? "" : "s"}
              </span>
            )}
          </span>
          </button>
        </h2>
        {!open && (
          <ClosedPile group={group} items={items} onOpen={() => setOpen(true)} label={`Open ${title}`} width={56} />
        )}
      </div>
      {open && (
        <div id={`${group}-cards`} className="pb-8 pt-2">
          <OpenPile group={group} items={items} />
        </div>
      )}
    </section>
  );
}

/** Week by week, newest first. Each week folds to one line with a little pile of its posts. */
export function WeeklyReview({ weeks }: { weeks: Week[] }) {
  const active = weeks.filter((w) => w.posts.length > 0);
  const quiet = weeks.length - active.length;
  return (
    <MotionConfig reducedMotion="user">
      <LayoutGroup>
        <div className="grid gap-6">
          <h1 className="font-heading text-3xl">Weekly</h1>
          {active.length === 0 ? (
            <p className="text-muted-foreground">No posts in the last {weeks.length} weeks.</p>
          ) : (
            <div className="border-t border-border">
              {active.map((week, i) => (
                <WeekRow key={week.start} week={week} startOpen={i === 0} />
              ))}
            </div>
          )}
          {quiet > 0 && active.length > 0 && (
            <p className="text-sm text-muted-foreground">
              No posts in {quiet} other week{quiet === 1 ? "" : "s"} of the last {weeks.length}.
            </p>
          )}
        </div>
      </LayoutGroup>
    </MotionConfig>
  );
}
