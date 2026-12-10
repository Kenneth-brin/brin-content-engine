import type { Metadata } from "next";
import { Suspense } from "react";

import { PostsGallery } from "@/components/dashboard/posts-gallery";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/engine";
import { withSession } from "@/lib/session";

export const metadata: Metadata = { title: "Posts" };

export default function PostsPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Load />
    </Suspense>
  );
}

async function Load() {
  const { items } = await withSession((session) => api.posts(session));
  return <PostsGallery posts={items} />;
}

function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading the posts" className="grid gap-10">
      <div className="flex items-center justify-between">
        <Skeleton className="h-9 w-28" />
        <Skeleton className="h-10 w-24 rounded-full" />
      </div>
      <div className="grid gap-4">
        <Skeleton className="h-7 w-44" />
        <div className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-4 sm:grid-cols-[repeat(auto-fill,minmax(170px,1fr))]">
          {Array.from({ length: 3 }, (_, i) => (
            <Skeleton key={i} className="aspect-[4/5] rounded-xl" />
          ))}
        </div>
      </div>
      <div className="grid gap-4">
        <Skeleton className="h-7 w-32" />
        <Skeleton className="aspect-[4/5] w-[120px] rounded-lg" />
      </div>
    </div>
  );
}
