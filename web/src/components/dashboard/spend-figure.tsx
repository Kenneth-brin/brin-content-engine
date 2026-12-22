"use client";

import { CircleAlert } from "lucide-react";
import { useState } from "react";

import Counter from "@/components/Counter";
import RubberSegment from "@/components/RubberSegment";
import { centralParts, day, money } from "@/lib/format";
import { useDark } from "@/lib/use-dark";

import { ChartTooltip, TooltipRow } from "./chart-tooltip";

type Range = "day" | "week" | "month";
const RANGES = [
  { value: "day", label: "Today" },
  { value: "week", label: "7 days" },
  { value: "month", label: "Month" },
];

/** The spend odometer: today, the last 7 days or the month so far, against the monthly cap. */
export function SpendFigure({
  byDay,
  spent,
  cap,
  today,
  large = false,
  trend = false,
}: {
  byDay: { day: string; spent: number }[];
  spent: number;
  cap: number | null;
  today: string;
  large?: boolean;
  trend?: boolean;
}) {
  const [range, setRange] = useState<Range>("month");
  const dark = useDark();
  const since = (days: number) => {
    const [y, m, d] = today.split("-").map(Number);
    return new Date(Date.UTC(y, m - 1, d - days + 1)).toISOString().slice(0, 10);
  };
  const value =
    range === "month"
      ? spent
      : byDay.filter((e) => e.day >= (range === "day" ? today : since(7))).reduce((sum, e) => sum + e.spent, 0);
  const share = cap ? Math.min(1, spent / cap) : 0;
  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-sm font-medium text-muted-foreground">Spend</h2>
        <RubberSegment
          items={RANGES}
          value={range}
          onChange={(v) => setRange(v as Range)}
          size="md"
          aria-label="Spend over"
          trackColor={dark ? "rgba(255,255,255,0.06)" : "rgba(14,14,16,0.06)"}
          thumbColor={dark ? "#F4F1EA" : "#0D1220"}
          textColor={dark ? "#A8B0C2" : "#6B6B73"}
          activeTextColor={dark ? "#0D1220" : "#F4F1EA"}
        />
      </div>
      <div className="flex items-baseline gap-2">
        <Counter value={value} decimals={2} prefix="$" fontSize={large ? 64 : 48} fontWeight={600} tabular />
        {range === "month" && <span className="text-muted-foreground">of {money(cap)}</span>}
      </div>
      {trend && spent > 0 && <Trend byDay={byDay} today={today} />}
      {range === "month" && cap !== null && (
        <div className={`${trend && spent > 0 ? "" : "mt-auto "}grid gap-1.5`}>
          <div
            className="h-2 overflow-hidden rounded-full bg-muted"
            role="meter"
            aria-label="Share of the monthly cap spent"
            aria-valuemin={0}
            aria-valuemax={cap}
            aria-valuenow={spent}
          >
            <div
              className="h-full rounded-full"
              style={{
                width: `${Math.max(share * 100, spent > 0 ? 1.5 : 0)}%`,
                background: share >= 0.8 ? "var(--warn)" : "var(--action)", // solid colours only: no gradients
              }}
            />
          </div>
          {share >= 0.8 && (
            <p className="flex items-center gap-1.5 text-sm text-warn">
              <CircleAlert className="size-4" aria-hidden="true" />
              {share >= 1 ? "Cap reached: paid work stopped until next month" : `${Math.round(share * 100)}% of the cap used`}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/** This month as a strip of thin bars, one per day; days still to come are faint stubs. The shape of the
 *  spending and how far into the month it is, no numbers (the Spend page has those). */
function Trend({ byDay, today }: { byDay: { day: string; spent: number }[]; today: string }) {
  const [y, m, d] = today.split("-").map(Number);
  const inMonth = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const spentOn = new Map(byDay.map((e) => [e.day, e.spent]));
  const days = Array.from({ length: inMonth }, (_, i) => {
    const key = `${today.slice(0, 8)}${String(i + 1).padStart(2, "0")}`;
    return { key, value: spentOn.get(key) ?? 0, future: i + 1 > d };
  });
  const top = Math.max(...days.map((x) => x.value));
  const [active, setActive] = useState<number | null>(null);
  const shown = active === null ? null : days[active];
  // Pointer only: the day under the pointer, from its position along the strip. The Spend page has
  // the same numbers for keyboards and screen readers (a focusable chart and a table).
  const point = (event: React.PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const i = Math.min(inMonth - 1, Math.max(0, Math.floor(((event.clientX - box.left) / box.width) * inMonth)));
    setActive(days[i].future ? null : i);
  };
  return (
    <div
      className="relative mt-auto flex h-9 cursor-default items-end gap-[2px]"
      role="img"
      aria-label={`Spend per day this month, highest ${money(top)}`}
      onPointerMove={point}
      onPointerLeave={() => setActive(null)}
    >
      <ChartTooltip index={shown ? active : null} count={inMonth}>
        {shown && (
          <>
            <p className="mb-1 font-medium">{day(shown.key)}{shown.key === today ? " · today" : ""}</p>
            <TooltipRow colour="#4356C9" label="Spent" value={money(shown.value)} />
          </>
        )}
      </ChartTooltip>
      {days.map((x, i) => (
        <span
          key={i}
          className={`flex-1 rounded-t-[2px] transition-opacity duration-150 ${
            x.future ? "bg-foreground/[0.06]" : x.value ? "bg-[#4356c9]/45 dark:bg-[#6078ea]/55" : "bg-foreground/15"
          } ${active !== null && active !== i ? "opacity-50" : ""} ${active === i ? "bg-[#4356c9]! dark:bg-[#6078ea]!" : ""}`}
          style={{ height: !x.future && x.value ? `max(3px, ${(x.value / top) * 100}%)` : "2px" }}
        />
      ))}
    </div>
  );
}

/** Time left until the 3 PM pick on the engine's clock, or null once it has passed. */
export function minutesToCutoff(now: Date): number | null {
  const c = centralParts(now);
  const left = 15 * 60 - (c.hour * 60 + c.minute);
  return left > 0 ? left : null;
}
