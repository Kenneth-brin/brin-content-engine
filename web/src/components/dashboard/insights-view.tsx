"use client";

import { MessageSquareQuote } from "lucide-react";
import { MotionConfig, motion, useReducedMotion } from "motion/react";
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";

import Counter from "@/components/Counter";
import MagicBento from "@/components/MagicBento";
import { AnimatedCircularProgressBar } from "@/components/ui/animated-circular-progress-bar";
import type { Insights, Rate } from "@/lib/engine-types";
import { money } from "@/lib/format";
import { useFirstEntrance } from "@/lib/first-entrance";
import { useDark } from "@/lib/use-dark";

import { WeekChart } from "./week-chart";

// The weekly chart's colours live in week-chart.tsx, checked with the dataviz validator per theme.

// Templates by the names people use for them (engine/content/templates.py ids).
const TEMPLATE_NAMES: Record<string, string> = {
  "three-things": "Three things (reel)",
  "chat-card": "Chat card",
  "three-things-card": "Three things card",
  "pain-point-card": "Pain point card",
};
const templateName = (key: string) => TEMPLATE_NAMES[key] ?? key.replace(/-/g, " ");

const pct = (rate: number | null) => (rate === null ? null : Math.round(rate * 100));

function duration(hours: number | null): string {
  if (hours === null) return "No posts yet";
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min`;
  if (hours < 36) return `${Math.round(hours)} h`;
  return `${(hours / 24).toFixed(1)} days`;
}

const EASE = [0.22, 1, 0.36, 1] as const;

/** Starts at 0 and moves to the value once the page is on screen, so rings and bars fill in on arrival.
 *  With reduced motion it is the value from the start: nothing moves. */
function useArrive(value: number, intro: boolean): number {
  const reduce = useReducedMotion();
  const [shown, setShown] = useState(reduce || !intro ? value : 0);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setShown(value));
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return shown;
}

function Gauge({ label, value, note, intro }: { label: string; value: number | null; note: string; intro: boolean }) {
  const dark = useDark();
  const shown = useArrive(value ?? 0, intro);
  return (
    <div className="flex h-full items-center gap-5">
      {value === null ? (
        <div className="grid size-24 shrink-0 place-items-center rounded-full border-[10px] border-foreground/10 text-sm text-muted-foreground">
          None
        </div>
      ) : (
        <AnimatedCircularProgressBar
          value={shown}
          gaugePrimaryColor={dark ? "#6C83EE" : "#4356C9"}
          gaugeSecondaryColor={dark ? "rgba(255,255,255,0.08)" : "rgba(14,14,16,0.08)"}
          className="size-24 shrink-0"
        >
          <Counter value={shown} suffix="%" fontSize={22} fontWeight={600} tabular />
        </AnimatedCircularProgressBar>
      )}
      <div className="grid min-w-0 gap-1">
        <h2 className="text-sm font-medium text-muted-foreground">{label}</h2>
        <p className="text-sm">{note}</p>
      </div>
    </div>
  );
}

function Figure({ label, children, note }: { label: string; children: ReactNode; note: string }) {
  return (
    <div className="flex h-full flex-col gap-2">
      <h2 className="text-sm font-medium text-muted-foreground">{label}</h2>
      {children}
      <p className="mt-auto text-sm text-muted-foreground">{note}</p>
    </div>
  );
}

/** What the founder approves, per group: a bar of the share that went out, with the counts beside it. */
function Approvals({ title, rows, label, intro }: { title: string; rows: Rate[]; label?: (r: Rate) => ReactNode; intro: boolean }) {
  return (
    <section aria-label={title} className="grid content-start gap-4 rounded-2xl bg-card p-5 shadow-card">
      <h2 className="text-sm font-medium text-muted-foreground">{title}</h2>
      {rows.length === 0 ? (
        <p className="text-muted-foreground">None yet.</p>
      ) : (
        <table className="w-full table-fixed text-left text-sm">
          <colgroup>
            <col className="w-[48%]" />
            <col />
            <col className="w-[4.5rem]" />
          </colgroup>
          <thead className="sr-only">
            <tr>
              <th scope="col">{title}</th>
              <th scope="col">Share approved</th>
              <th scope="col">Posted of decided</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, index) => (
              // The row watches for being on screen (a bar shrunk to nothing has no size to watch).
              <motion.tr key={r.key} className="align-middle" initial={intro ? "hidden" : false} whileInView="show" viewport={{ once: true }}>
                <th scope="row" className="py-2 pr-3 font-normal">
                  <span className="line-clamp-2 leading-snug" title={r.key}>
                    {label ? label(r) : r.key}
                  </span>
                </th>
                <td className="py-2 pr-3">
                  {r.rate === null ? (
                    <span className="text-xs text-muted-foreground">Not decided yet</span>
                  ) : (
                    <span className="block h-2 overflow-hidden rounded-full bg-muted" aria-label={`${pct(r.rate)}% approved`}>
                      <motion.span
                        className="block h-full rounded-full bg-[#4356C9] dark:bg-[#6C83EE]"
                        style={{ width: `${Math.max(pct(r.rate) ?? 0, 2)}%`, transformOrigin: "0% 50%" }}
                        variants={{
                          hidden: { scaleX: 0 },
                          show: { scaleX: 1, transition: { duration: 0.7, ease: EASE, delay: index * 0.06 } },
                        }}
                      />
                    </span>
                  )}
                </td>
                <td className="whitespace-nowrap py-2 text-right tabular-nums text-muted-foreground">
                  {r.decided ? `${r.posted} of ${r.decided}` : `${r.made} made`}
                </td>
              </motion.tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

export function InsightsView({ data }: { data: Insights }) {
  const dark = useDark();
  const intro = useFirstEntrance("insights");
  const approval = pct(data.approval);
  const firstTry = data.posted ? Math.round((data.first_try / data.posted) * 100) : null;
  const picks = data.picks.marketing + data.picks.automatic;
  return (
    <MotionConfig reducedMotion="user">
    <div className="grid gap-6">
      <header className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h1 className="font-heading text-3xl">Insights</h1>
        <p className="text-sm text-muted-foreground">Last {data.weeks_counted} weeks · how posts get through the founder</p>
      </header>

      {data.made === 0 ? (
        <p className="text-muted-foreground">Insights appear once the engine has made its first posts.</p>
      ) : (
        <>
          <MagicBento
            columns={4}
            rowHeight={168}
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
                id: "approved",
                content: <Gauge intro={intro} label="Approved" value={approval} note={data.decided ? `${data.posted} of ${data.decided} decided` : "Nothing decided yet"} />,
              },
              {
                id: "first",
                content: <Gauge intro={intro} label="First try" value={firstTry} note={data.posted ? `${data.first_try} of ${data.posted} as first made` : "Nothing posted yet"} />,
              },
              {
                id: "time",
                content: (
                  <Figure
                    label="Pick to posted"
                    note={data.pick_to_founder_hours !== null ? `With the founder in ${duration(data.pick_to_founder_hours)}` : "Nothing sent yet"}
                  >
                    <p className="text-[40px] font-semibold leading-none tabular-nums">{duration(data.pick_to_post_hours)}</p>
                  </Figure>
                ),
              },
              {
                id: "cost",
                content: (
                  <Figure label="Per post" note={`${money(data.cost.spent)} this month, ${data.cost.posted} posted`}>
                    {data.cost.per_post === null ? (
                      <p className="text-3xl font-semibold text-muted-foreground">None yet</p>
                    ) : (
                      <Counter value={data.cost.per_post} decimals={2} prefix="$" fontSize={40} fontWeight={600} tabular />
                    )}
                  </Figure>
                ),
              },
            ]}
          />

          <WeekChart weeks={data.weeks} intro={intro} />

          <div className="grid gap-4 lg:grid-cols-2">
            <Approvals intro={intro} title="By template" rows={data.by_template} label={(r) => templateName(r.key)} />
            <Approvals
              intro={intro}
              title="By pain point"
              rows={data.by_pain_point}
              label={(r) => {
                const id = (r as Rate & { id?: string | null }).id;
                return id ? (
                  <>
                    <span className="tabular-nums text-muted-foreground">{id}</span> {r.key}
                  </>
                ) : (
                  r.key
                );
              }}
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <section aria-labelledby="said" className="grid content-start gap-3 rounded-2xl bg-card p-5 shadow-card">
              <h2 id="said" className="text-sm font-medium text-muted-foreground">Why the founder said no</h2>
              {data.reasons.length === 0 ? (
                <p className="text-muted-foreground">Nothing turned down.</p>
              ) : (
                <ul className="grid gap-3">
                  {data.reasons.map((r) => (
                    <li key={r.id} className="flex gap-3">
                      <MessageSquareQuote className="mt-0.5 size-4 shrink-0 text-warn" aria-hidden="true" />
                      <div className="grid min-w-0 gap-0.5">
                        <p>&ldquo;{r.said}&rdquo;</p>
                        <Link href={`/posts/${r.id}`} className="block min-h-6 truncate py-0.5 text-sm text-muted-foreground no-underline hover:underline">
                          {r.title} · {r.status_label}
                        </Link>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section aria-labelledby="picks" className="grid content-start gap-3 rounded-2xl bg-card p-5 shadow-card">
              <h2 id="picks" className="text-sm font-medium text-muted-foreground">Who picked</h2>
              {picks === 0 ? (
                <p className="text-muted-foreground">No picks yet.</p>
              ) : (
                <>
                  <div className="flex h-2.5 gap-[2px] overflow-hidden rounded-full" aria-hidden="true">
                    <span className="bg-[#4356C9] dark:bg-[#6C83EE]" style={{ flexGrow: data.picks.marketing }} />
                    <span className="bg-foreground/20" style={{ flexGrow: data.picks.automatic }} />
                  </div>
                  <ul className="grid gap-1 text-sm">
                    <li className="flex items-center justify-between gap-3">
                      <span className="flex items-center gap-2">
                        <span className="size-2.5 rounded-[3px] bg-[#4356C9] dark:bg-[#6C83EE]" aria-hidden="true" />
                        Marketing
                      </span>
                      <span className="tabular-nums">{data.picks.marketing}</span>
                    </li>
                    <li className="flex items-center justify-between gap-3">
                      <span className="flex items-center gap-2">
                        <span className="size-2.5 rounded-[3px] bg-foreground/20" aria-hidden="true" />
                        The 3 PM pick
                      </span>
                      <span className="tabular-nums">{data.picks.automatic}</span>
                    </li>
                  </ul>
                </>
              )}
              {(data.failed > 0 || data.withdrawn > 0) && (
                <p className="mt-2 border-t border-border pt-3 text-sm text-muted-foreground">
                  {data.failed > 0 && `${data.failed} could not be made`}
                  {data.failed > 0 && data.withdrawn > 0 && " · "}
                  {data.withdrawn > 0 && `${data.withdrawn} withdrawn`}
                </p>
              )}
            </section>
          </div>

          <p className="text-sm text-muted-foreground">Reach and sign-ups per post appear here once they are connected.</p>
        </>
      )}
    </div>
    </MotionConfig>
  );
}
