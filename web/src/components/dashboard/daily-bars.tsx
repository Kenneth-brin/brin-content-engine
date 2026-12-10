"use client";

import { motion } from "motion/react";
import { useState } from "react";

import { day, money } from "@/lib/format";

import { ChartTooltip, TooltipRow } from "./chart-tooltip";
import { BODY, GROW, ROW, ROW_CLASS, TableReveal } from "./table-reveal";

/** Spend per day this month: one series, one colour, bars that rise in, a tooltip on hover or focus, and a table view. */
export function DailyBars({ month, byDay }: { month: string; byDay: { day: string; spent: number }[] }) {
  const [y, m] = month.split("-").map(Number);
  const days = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const spentOn = new Map(byDay.map((d) => [d.day, d.spent]));
  const rows = Array.from({ length: days }, (_, i) => {
    const key = `${month}-${String(i + 1).padStart(2, "0")}`;
    return { key, spent: spentOn.get(key) ?? 0 };
  });
  const top = Math.max(...rows.map((r) => r.spent), 0.01);
  const total = rows.reduce((sum, r) => sum + r.spent, 0);
  const [active, setActive] = useState<string | null>(null);
  const index = rows.findIndex((r) => r.key === active);
  const shown = index >= 0 ? rows[index] : undefined;
  if (!rows.some((r) => r.spent > 0)) {
    return <p className="text-muted-foreground">Nothing spent yet this month.</p>;
  }
  return (
    <figure className="grid gap-3">
      <figcaption className="flex items-baseline justify-between gap-4">
        <span className="text-sm font-medium text-muted-foreground">By day</span>
        <span className="text-sm tabular-nums text-muted-foreground">Top day {money(top === 0.01 ? 0 : top)}</span>
        <span className="sr-only" aria-live="polite">{shown ? `${day(shown.key)}: ${money(shown.spent)}` : ""}</span>
      </figcaption>
      <div className="relative h-40 border-b border-border" onPointerLeave={() => setActive(null)}>
        <ChartTooltip index={shown ? index : null} count={rows.length}>
          {shown && (
            <>
              <p className="mb-1 font-medium">{day(shown.key)}</p>
              <TooltipRow colour="#4356C9" label="Spent" value={money(shown.spent)} />
              <TooltipRow label="Share of the month" value={`${Math.round((shown.spent / Math.max(total, 0.01)) * 100)}%`} />
            </>
          )}
        </ChartTooltip>
        <div className="absolute inset-0 grid items-end gap-[2px]" style={{ gridTemplateColumns: `repeat(${days}, minmax(0, 1fr))` }}>
          {rows.map((r, i) => (
            <button
              key={r.key}
              type="button"
              aria-label={`${day(r.key)}: ${money(r.spent)}`}
              onPointerEnter={() => setActive(r.key)}
              onFocus={() => setActive(r.key)}
              onBlur={() => setActive(null)}
              className="group flex h-full items-end focus-visible:outline-2 focus-visible:outline-ring"
            >
              <motion.span
                className="block w-full rounded-t-[4px] bg-[#4356c9] dark:bg-[#6078ea]"
                style={{ height: r.spent > 0 ? `max(2px, ${(r.spent / top) * 100}%)` : 0, transformOrigin: "50% 100%" }}
                initial={{ scaleY: 0 }}
                animate={{ scaleY: 1, opacity: active && active !== r.key ? 0.4 : 1 }}
                transition={{ scaleY: { type: "spring", stiffness: 170, damping: 22, delay: 0.1 + i * 0.02 }, opacity: { duration: 0.2 } }}
              />
            </button>
          ))}
        </div>
      </div>
      <div className="flex justify-between text-xs tabular-nums text-muted-foreground" aria-hidden="true">
        <span>{day(rows[0].key)}</span>
        <span>{day(rows[rows.length - 1].key)}</span>
      </div>
      <TableReveal>
        <table className="w-full max-w-md text-left tabular-nums">
          <thead>
            <tr className="text-muted-foreground">
              <th scope="col" className="pb-2 font-medium">Day</th>
              <th scope="col" className="pb-2 text-right font-medium">Spent</th>
            </tr>
          </thead>
          <motion.tbody variants={BODY} initial="hidden" animate="shown">
            {rows
              .filter((r) => r.spent > 0)
              .map((r) => (
                <motion.tr
                  key={r.key}
                  variants={ROW}
                  className={ROW_CLASS}
                  onPointerEnter={() => setActive(r.key)}
                  onPointerLeave={() => setActive(null)}
                >
                  <th scope="row" className="py-2 pr-4 font-normal whitespace-nowrap">
                    {day(r.key)}
                    {r.spent === top && <span className="ml-2 rounded-full bg-[#4356c9]/10 px-1.5 py-0.5 text-[11px] font-medium text-[#3646a8] dark:bg-[#6078ea]/20 dark:text-[#aab8f7]">Top day</span>}
                  </th>
                  <td className="relative py-2 text-right">
                    <motion.span
                      variants={GROW}
                      aria-hidden="true"
                      className="absolute inset-y-1.5 right-0 rounded-[4px] bg-[#4356c9]/12 dark:bg-[#6078ea]/20"
                      style={{ width: `${(r.spent / top) * 100}%`, transformOrigin: "100% 50%" }}
                    />
                    <span className="relative pr-2">{money(r.spent)}</span>
                  </td>
                </motion.tr>
              ))}
          </motion.tbody>
          <tfoot>
            <tr className="border-t-2 border-border">
              <th scope="row" className="pt-2 text-left font-medium">Total</th>
              <td className="pt-2 text-right font-medium">
                <span className="pr-2">{money(total)}</span>
              </td>
            </tr>
          </tfoot>
        </table>
      </TableReveal>
    </figure>
  );
}
