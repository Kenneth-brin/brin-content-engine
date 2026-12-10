import type { Metadata } from "next";
import { Suspense } from "react";

import { DailyBars } from "@/components/dashboard/daily-bars";
import { SpendFigure } from "@/components/dashboard/spend-figure";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/engine";
import { money, stepName } from "@/lib/format";
import { withSession } from "@/lib/session";

export const metadata: Metadata = { title: "Spend" };

export default function SpendPage() {
  return (
    <div className="grid gap-8">
      <h1 className="font-heading text-3xl">Spend</h1>
      <Suspense fallback={<Loading />}>
        <Load />
      </Suspense>
    </div>
  );
}

async function Load() {
  const { spend, today } = await withSession((session) => api.overview(session));
  const groups = new Map<string, number>();
  for (const s of spend.by_step) groups.set(stepName(s.step), (groups.get(stepName(s.step)) ?? 0) + s.spent);
  const byGroup = [...groups.entries()].sort((a, b) => b[1] - a[1]);
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
      <section aria-label="This month" className="grid gap-8 rounded-[20px] bg-card p-6 shadow-card">
        <SpendFigure byDay={spend.by_day} spent={spend.spent} cap={spend.cap} today={today} large />
        <DailyBars month={spend.month} byDay={spend.by_day} />
      </section>
      <section aria-labelledby="where" className="grid content-start gap-4 rounded-[20px] bg-card p-6 shadow-card">
        <h2 id="where" className="text-sm font-medium text-muted-foreground">By step</h2>
        {byGroup.length === 0 ? (
          <p className="text-muted-foreground">Nothing yet.</p>
        ) : (
          <ul className="grid gap-3">
            {byGroup.map(([name, spent]) => (
              <li key={name} className="grid gap-1.5">
                <div className="flex justify-between gap-4 tabular-nums">
                  <span>{name}</span>
                  <span>{money(spent)}</span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
                  <div
                    className="h-full rounded-full bg-[#4356c9] dark:bg-[#6078ea]"
                    style={{ width: `${spend.spent ? (spent / spend.spent) * 100 : 0}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading spend" className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <Skeleton className="h-[420px] rounded-[20px]" />
      <Skeleton className="h-[260px] rounded-[20px]" />
    </div>
  );
}
