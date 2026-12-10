import type { Metadata } from "next";
import { Suspense } from "react";

import { OverviewBento } from "@/components/dashboard/overview";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/engine";
import { withSession } from "@/lib/session";

export const metadata: Metadata = { title: "Overview" };

export default function OverviewPage() {
  return (
    <div className="grid gap-6">
      <h1 className="sr-only">Overview</h1>
      <Suspense fallback={<Loading />}>
        <Load />
      </Suspense>
    </div>
  );
}

async function Load() {
  const data = await withSession((session) => api.overview(session));
  return <OverviewBento data={data} />;
}

function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading the overview" className="grid gap-3.5 md:grid-cols-3">
      <Skeleton className="h-[236px] rounded-[20px] md:col-span-2" />
      <Skeleton className="h-[236px] rounded-[20px]" />
      <Skeleton className="h-[236px] rounded-[20px] md:col-span-2" />
      <Skeleton className="h-[236px] rounded-[20px]" />
    </div>
  );
}
