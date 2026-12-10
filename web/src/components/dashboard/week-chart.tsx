"use client";

import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import type { Insights } from "@/lib/engine-types";
import { day } from "@/lib/format";
import { useDark } from "@/lib/use-dark";

import { ChartTooltip, TooltipRow } from "./chart-tooltip";

type Week = Insights["weeks"][number];
type Series = "posted" | "turned_down" | "open";

// Checked with the dataviz validator against each theme's card (insights-view.tsx has the record).
const COLOURS: Record<"light" | "dark", Record<Series, string>> = {
  light: { posted: "#0E9384", turned_down: "#B5770D", open: "#4356C9" },
  dark: { posted: "#22A898", turned_down: "#C9902B", open: "#6C83EE" },
};
const LABELS: Record<Series, string> = { posted: "Posted", turned_down: "Turned down", open: "On its way" };
const STACK: Series[] = ["posted", "turned_down", "open"]; // bottom to top
const PLOT_HEIGHT = 200;
const SPRING = { type: "spring", stiffness: 170, damping: 22 } as const;

const total = (w: Week) => w.posted + w.turned_down + w.open;

/** Gridline values: 0 and up to three even steps that cover the tallest week (counts are whole). */
function ticks(max: number): number[] {
  const step = Math.max(1, Math.ceil(max / 3));
  return [0, step, step * 2, step * 3].filter((v, i) => i === 0 || v - step < max);
}

function weekEnd(start: string): string {
  const [y, m, d] = start.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + 6)).toISOString().slice(0, 10);
}

/** Under each column: the month where a new one starts, and "This week" at the end ("Now" on phones). */
function axisLabel(weeks: Week[], i: number): string {
  if (i === weeks.length - 1) return "This week";
  const month = weeks[i].start.slice(0, 7);
  if (i === 0 || weeks[i - 1].start.slice(0, 7) !== month) return day(weeks[i].start).split(" ")[0];
  return "";
}

/**
 * Week by week: what went out, what the founder turned down, and what is still on its way. Slim
 * rounded stacks rise in one after another; hovering (or focusing, or tapping) a week lights its
 * column, dims the rest, and shows its numbers in a tooltip that glides between weeks.
 */
export function WeekChart({ weeks, intro = true }: { weeks: Week[]; intro?: boolean }) {
  const dark = useDark();
  const colours = COLOURS[dark ? "dark" : "light"];
  const [active, setActive] = useState<number | null>(null);
  const grid = ticks(Math.max(1, ...weeks.map(total)));
  const top = grid[grid.length - 1];
  const shown = active === null ? null : weeks[active];
  const decided = shown ? shown.posted + shown.turned_down : 0;

  return (
    <figure className="grid gap-5 rounded-2xl bg-card p-5 shadow-card">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <span className="text-sm font-medium text-muted-foreground">Week by week</span>
        <span className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {STACK.map((s) => (
            <span key={s} className="flex items-center gap-1.5">
              <span className="size-2.5 rounded-full" style={{ background: colours[s] }} aria-hidden="true" />
              {LABELS[s]}
            </span>
          ))}
        </span>
      </figcaption>

      <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 pt-14">
        {/* The count scale: quiet, on the left. */}
        <div className="relative w-5 text-right text-[11px] tabular-nums text-muted-foreground" style={{ height: PLOT_HEIGHT }} aria-hidden="true">
          {grid.map((v) => (
            <span key={v} className="absolute right-0 -translate-y-1/2 leading-none" style={{ bottom: `${(v / top) * 100}%` }}>
              {v}
            </span>
          ))}
        </div>

        <div className="relative" style={{ height: PLOT_HEIGHT }} onPointerLeave={() => setActive(null)}>
          {grid.map((v) => (
            <span
              key={v}
              aria-hidden="true"
              className={`absolute inset-x-0 border-t ${v === 0 ? "border-border" : "border-dashed border-foreground/[0.07]"}`}
              style={{ bottom: `${(v / top) * 100}%` }}
            />
          ))}

          <ChartTooltip index={active} count={weeks.length}>
            {shown && (
              <>
                <p className="mb-1.5 font-medium">
                  {day(shown.start)} to {day(weekEnd(shown.start))}
                </p>
                {total(shown) === 0 ? (
                  <p className="text-muted-foreground">No posts this week</p>
                ) : (
                  <>
                    {[...STACK].reverse().map((s) => (
                      <TooltipRow key={s} colour={colours[s]} label={LABELS[s]} value={shown[s]} />
                    ))}
                    {decided > 0 && (
                      <div className="mt-1.5 border-t border-border pt-1.5">
                        <TooltipRow label="Approved" value={`${Math.round((shown.posted / decided) * 100)}%`} />
                      </div>
                    )}
                  </>
                )}
              </>
            )}
          </ChartTooltip>

          <div className="absolute inset-0 grid" style={{ gridTemplateColumns: `repeat(${weeks.length}, minmax(0, 1fr))` }}>
            {weeks.map((w, i) => {
              const sum = total(w);
              const lit = active === i;
              const dim = active !== null && !lit;
              return (
                <button
                  key={w.start}
                  type="button"
                  aria-label={`Week of ${day(w.start)}: ${w.posted} posted, ${w.turned_down} turned down, ${w.open} on its way`}
                  onPointerEnter={() => setActive(i)}
                  onFocus={() => setActive(i)}
                  onBlur={() => setActive(null)}
                  onClick={() => setActive(i)}
                  className="group relative flex h-full flex-col items-center justify-end rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {/* The hovered week's column, lit softly behind its bar. */}
                  <AnimatePresence>
                    {lit && (
                      <motion.span
                        aria-hidden="true"
                        className="absolute inset-x-[10%] -top-2 bottom-0 rounded-lg bg-foreground/[0.05]"
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        transition={{ duration: 0.15 }}
                      />
                    )}
                  </AnimatePresence>

                  {sum === 0 ? (
                    <span aria-hidden="true" className="mb-[-3px] size-1.5 rounded-full bg-foreground/20" />
                  ) : (
                    <motion.span
                      aria-hidden="true"
                      className="relative flex w-[clamp(12px,52%,38px)] flex-col-reverse gap-[2px]"
                      style={{ height: `${(sum / top) * 100}%`, transformOrigin: "50% 100%" }}
                      initial={intro ? { scaleY: 0, opacity: 0 } : false}
                      animate={{ scaleY: 1, opacity: dim ? 0.4 : 1 }}
                      transition={{ scaleY: { ...SPRING, delay: 0.1 + i * 0.05 }, opacity: { duration: 0.2 } }}
                    >
                      {STACK.filter((s) => w[s]).map((s, k, shownSeries) => (
                        <span
                          key={s}
                          className={k === shownSeries.length - 1 ? "rounded-t-[7px]" : ""}
                          style={{ flexGrow: w[s], flexBasis: 0, background: colours[s] }}
                        />
                      ))}
                      {/* The week's total, just above its bar. */}
                      <motion.span
                        className="absolute -top-5 left-1/2 -translate-x-1/2 text-[11px] font-medium tabular-nums"
                        initial={intro ? { opacity: 0, y: 4 } : false}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: 0.45 + i * 0.05, duration: 0.25 }}
                      >
                        {sum}
                      </motion.span>
                    </motion.span>
                  )}
                </button>
              );
            })}
          </div>
        </div>

        <span />
        <div className="mt-2 grid text-[11px] text-muted-foreground" style={{ gridTemplateColumns: `repeat(${weeks.length}, minmax(0, 1fr))` }} aria-hidden="true">
          {weeks.map((w, i) => (
            <span key={w.start} className={`text-center ${i === weeks.length - 1 ? "whitespace-nowrap font-medium text-foreground" : "truncate"}`}>
              {i === weeks.length - 1 ? (
                <>
                  <span className="sm:hidden">Now</span>
                  <span className="max-sm:hidden">{axisLabel(weeks, i)}</span>
                </>
              ) : (
                axisLabel(weeks, i)
              )}
            </span>
          ))}
        </div>
      </div>

      <p className="sr-only" aria-live="polite">
        {shown ? `Week of ${day(shown.start)}: ${shown.posted} posted, ${shown.turned_down} turned down, ${shown.open} on its way` : ""}
      </p>

      <details className="text-sm">
        <summary className="cursor-pointer py-1 text-muted-foreground hover:text-foreground">Show as a table</summary>
        <table className="mt-2 w-full max-w-md text-left tabular-nums">
          <thead>
            <tr className="text-muted-foreground">
              <th scope="col" className="py-1 font-medium">Week of</th>
              {STACK.map((s) => (
                <th key={s} scope="col" className="py-1 text-right font-medium">
                  {LABELS[s]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {weeks.map((w) => (
              <tr key={w.start} className="border-t border-border">
                <th scope="row" className="py-1 font-normal">{day(w.start)}</th>
                {STACK.map((s) => (
                  <td key={s} className="py-1 text-right">{w[s]}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
