"use client";

import { Check, CircleAlert, CirclePause, LoaderCircle, PowerOff, X } from "lucide-react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useEffect, useState, useTransition, type ReactNode } from "react";

import { pauseEngine, resumeEngine } from "@/app/actions";
import ClickSpark from "@/components/ClickSpark";
import { Button } from "@/components/ui/button";
import type { Overview } from "@/lib/engine-types";
import { ago, when } from "@/lib/format";

const OPTIONAL: { key: keyof Overview["engine"]; label: string }[] = [
  { key: "research_on", label: "research" },
  { key: "ideas_on", label: "ideas email" },
  { key: "content_on", label: "making posts" },
  { key: "drive_ready", label: "poster's Drive" },
  { key: "email_on", label: "real email" },
];
const DAY_MS = 24 * 60 * 60 * 1000;
const MAX_ISSUES = 4;

type Issue = { key: string; icon: ReactNode; node: ReactNode };

function issuesOf(data: Overview, now: number): Issue[] {
  const { engine, alerts } = data;
  const issues: Issue[] = [];
  // A failed job always opens an alert (engine/schedule.py), so alerts cover failed runs too.
  for (const alert of alerts) {
    const subject = alert.subject.replace(/^Content engine: /, "");
    issues.push({
      key: `alert-${alert.subject}-${alert.opened_at}`,
      icon: <CircleAlert className="size-4 text-warn" aria-hidden="true" />,
      node: (
        <>
          {subject.charAt(0).toUpperCase() + subject.slice(1)}
          <span className="text-muted-foreground"> · {ago(alert.opened_at, now)}</span>
        </>
      ),
    });
  }
  if (!engine.jobs_on) {
    issues.push({ key: "jobs", icon: <PowerOff className="size-4 text-muted-foreground" aria-hidden="true" />, node: "Scheduled jobs are off" });
  } else {
    const off = OPTIONAL.filter(({ key }) => !engine[key]).map(({ label }) => label);
    if (off.length) {
      issues.push({ key: "off", icon: <PowerOff className="size-4 text-muted-foreground" aria-hidden="true" />, node: `Off: ${off.join(", ")}` });
    }
    if (!engine.last_heartbeat || now - new Date(engine.last_heartbeat).getTime() > DAY_MS) {
      issues.push({
        key: "heartbeat",
        icon: <CircleAlert className="size-4 text-warn" aria-hidden="true" />,
        node: engine.last_heartbeat ? `No heartbeat for ${ago(engine.last_heartbeat, now).replace(" ago", "")}` : "No heartbeat yet",
      });
    }
  }
  return issues;
}

/** The engine's state in one word, only what needs attention, and the pause switch. */
export function EngineTile({ data, now }: { data: Overview; now: number }) {
  const { engine } = data;
  const [pending, start] = useTransition();
  const issues = issuesOf(data, now);
  const status = engine.paused ? "Paused" : issues.length ? "Needs a look" : "All good";
  // A short word that pops out of the button and goes: the tile itself shows the lasting state.
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => {
    if (!said) return;
    const timer = window.setTimeout(() => setSaid(null), said.ok ? 1800 : 4000);
    return () => window.clearTimeout(timer);
  }, [said]);
  const flip = () =>
    start(async () => {
      try {
        await (engine.paused ? resumeEngine() : pauseEngine());
        setSaid({ ok: true, text: engine.paused ? "Resumed" : "Paused" });
      } catch {
        setSaid({ ok: false, text: "Not reached. Nothing changed." });
      }
    });
  const by = engine.paused_changed_by?.replace("dashboard:", "").split("@")[0];
  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-medium text-muted-foreground">Engine</h2>
        <span className={`flex items-center gap-1.5 text-sm font-medium ${engine.paused || issues.length ? "text-warn" : "text-ok"}`}>
          {engine.paused && <CirclePause className="size-4" aria-hidden="true" />}
          {status}
        </span>
      </div>
      {/* The middle may shrink; the button below stays put at the bottom of the tile, whatever is listed. */}
      <div className="grid min-h-0 flex-1 content-start gap-3 overflow-hidden">
      {engine.paused && (
        <p className="truncate text-sm text-muted-foreground">
          {by ? `By ${by} · ` : ""}
          {when(engine.paused_changed_at)}
        </p>
      )}
      {issues.length > 0 && (
        <ul className="grid gap-2 text-sm">
          {issues.slice(0, MAX_ISSUES).map((issue) => (
            <li key={issue.key} className="flex min-w-0 items-start gap-2">
              {issue.icon && <span className="mt-0.5 shrink-0">{issue.icon}</span>}
              <span className="min-w-0">{issue.node}</span>
            </li>
          ))}
          {issues.length > MAX_ISSUES && <li className="text-muted-foreground">and {issues.length - MAX_ISSUES} more</li>}
        </ul>
      )}
      </div>
      <MotionConfig reducedMotion="user">
        <div className="flex h-10 shrink-0 items-center gap-2">
          <ClickSpark sparkColor={["#17ead9", "#6078ea"]} sparkCount={10} sparkRadius={22} className="w-fit! shrink-0">
            <Button
              onClick={flip}
              disabled={pending}
              aria-busy={pending}
              variant={engine.paused ? "default" : "outline"}
              className="h-10 w-28 justify-center gap-2"
            >
              {pending && <LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />}
              {engine.paused ? "Resume" : "Pause"}
            </Button>
          </ClickSpark>
          <span role="status" aria-live="polite" className="grid h-10 min-w-0 items-center">
            <AnimatePresence>
              {said && (
                <motion.span
                  key={said.text}
                  initial={{ opacity: 0, x: -10, scale: 0.85 }}
                  animate={{ opacity: 1, x: 0, scale: 1 }}
                  exit={{ opacity: 0, x: -6, scale: 0.9 }}
                  transition={{ type: "spring", stiffness: 520, damping: 30 }}
                  style={{ transformOrigin: "left center", gridArea: "1 / 1" }}
                  className={`flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium ${
                    said.ok ? "bg-ok-bg text-ok" : "bg-danger-bg text-destructive"
                  }`}
                >
                  {said.ok ? <Check className="size-4" aria-hidden="true" /> : <X className="size-4" aria-hidden="true" />}
                  {said.text}
                </motion.span>
              )}
            </AnimatePresence>
          </span>
        </div>
      </MotionConfig>
    </div>
  );
}
