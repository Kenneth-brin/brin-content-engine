import type { Metadata } from "next";
import { Suspense } from "react";

import { WeeklyReview } from "@/components/dashboard/weekly-review";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/engine";
import { withSession } from "@/lib/session";

export const metadata: Metadata = { title: "Weekly" };

export default function WeeklyPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Load />
    </Suspense>
  );
}

async function Load() {
  const { weeks } = await withSession((session) => api.weeks(session, 8));
  return <WeeklyReview weeks={weeks} />;
}

function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading the weekly review" className="grid gap-6">
      <Skeleton className="h-9 w-32" />
      <Skeleton className="h-7 w-full max-w-xs" />
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="aspect-[4/5] rounded-xl" />
        ))}
      </div>
    </div>
  );
}
