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
    <div aria-busy="true" aria-label="Loading the posts" className="grid gap-6">
      <Skeleton className="h-10 w-40" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {Array.from({ length: 8 }, (_, i) => (
          <Skeleton key={i} className="aspect-[4/5] rounded-[22px]" />
        ))}
      </div>
    </div>
  );
}
