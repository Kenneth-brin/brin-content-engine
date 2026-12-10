import type { Metadata } from "next";
import { Suspense } from "react";

import { InsightsView } from "@/components/dashboard/insights-view";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/engine";
import { withSession } from "@/lib/session";

export const metadata: Metadata = { title: "Insights" };

export default function InsightsPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Load />
    </Suspense>
  );
}

async function Load() {
  const data = await withSession((session) => api.insights(session));
  return <InsightsView data={data} />;
}

function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading insights" className="grid gap-6">
      <Skeleton className="h-9 w-36" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-36 rounded-2xl" />
        ))}
      </div>
      <Skeleton className="h-72 rounded-2xl" />
    </div>
  );
}
