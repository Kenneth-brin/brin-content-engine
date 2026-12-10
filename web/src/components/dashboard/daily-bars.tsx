"use client";

import { useState } from "react";

import { day, money } from "@/lib/format";

/** Spend per day this month: one series, one colour, a hover or focus readout, and a table view. */
export function DailyBars({ month, byDay }: { month: string; byDay: { day: string; spent: number }[] }) {
  const [y, m] = month.split("-").map(Number);
  const days = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const spentOn = new Map(byDay.map((d) => [d.day, d.spent]));
  const rows = Array.from({ length: days }, (_, i) => {
    const key = `${month}-${String(i + 1).padStart(2, "0")}`;
    return { key, spent: spentOn.get(key) ?? 0 };
  });
  const top = Math.max(...rows.map((r) => r.spent), 0.01);
  const [active, setActive] = useState<string | null>(null);
  const shown = rows.find((r) => r.key === active);
  if (!rows.some((r) => r.spent > 0)) {
    return <p className="text-muted-foreground">Nothing spent yet this month.</p>;
  }
  return (
    <figure className="grid gap-3">
      <figcaption className="flex items-baseline justify-between gap-4">
        <span className="text-sm font-medium text-muted-foreground">By day</span>
        <span className="text-sm tabular-nums" aria-live="polite">
          {shown ? `${day(shown.key)}: ${money(shown.spent)}` : `Top day ${money(top === 0.01 ? 0 : top)}`}
        </span>
      </figcaption>
      <div className="relative h-40 border-b border-border" onPointerLeave={() => setActive(null)}>
        <div className="absolute inset-0 grid items-end gap-[2px]" style={{ gridTemplateColumns: `repeat(${days}, minmax(0, 1fr))` }}>
          {rows.map((r) => (
            <button
              key={r.key}
              type="button"
              aria-label={`${day(r.key)}: ${money(r.spent)}`}
              onPointerEnter={() => setActive(r.key)}
              onFocus={() => setActive(r.key)}
              onBlur={() => setActive(null)}
              className="group flex h-full items-end focus-visible:outline-2 focus-visible:outline-ring"
            >
              <span
                className="block w-full rounded-t-[4px] bg-[#4356c9] transition-opacity dark:bg-[#6078ea] group-hover:opacity-80"
                style={{ height: r.spent > 0 ? `max(2px, ${(r.spent / top) * 100}%)` : 0, opacity: active && active !== r.key ? 0.45 : 1 }}
              />
            </button>
          ))}
        </div>
      </div>
      <div className="flex justify-between text-xs tabular-nums text-muted-foreground" aria-hidden="true">
        <span>{day(rows[0].key)}</span>
        <span>{day(rows[rows.length - 1].key)}</span>
      </div>
      <details className="text-sm">
        <summary className="cursor-pointer text-muted-foreground hover:text-foreground">Show as a table</summary>
        <table className="mt-2 w-full max-w-sm text-left tabular-nums">
          <thead>
            <tr className="text-muted-foreground">
              <th className="py-1 font-medium">Day</th>
              <th className="py-1 text-right font-medium">Spent</th>
            </tr>
          </thead>
          <tbody>
            {rows
              .filter((r) => r.spent > 0)
              .map((r) => (
                <tr key={r.key} className="border-t border-border">
                  <td className="py-1">{day(r.key)}</td>
                  <td className="py-1 text-right">{money(r.spent)}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
