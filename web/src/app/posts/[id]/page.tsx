import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/engine";
import type { PostDetail } from "@/lib/engine-types";
import { withSession } from "@/lib/session";

export const metadata: Metadata = { title: "Post" };

// A plain first version showing the real data; the designed screen replaces it.
export default function PostPage({ params }: PageProps<"/posts/[id]">) {
  return (
    <main className="mx-auto grid w-full max-w-3xl gap-6 px-5 py-10">
      <Link href="/" className="text-sm underline underline-offset-4">Back to the overview</Link>
      <Suspense fallback={<Skeleton className="h-96 w-full" />}>
        <Load params={params} />
      </Suspense>
    </main>
  );
}

async function Load({ params }: { params: PageProps<"/posts/[id]">["params"] }) {
  const { id } = await params;
  if (!/^\d{1,9}$/.test(id)) notFound();
  const post = await withSession((session) => api.post(session, Number(id)));
  if (!post) notFound();
  return <PostView post={post} />;
}

function PostView({ post }: { post: PostDetail }) {
  return (
    <article className="grid gap-4">
      <h1 className="font-heading text-3xl">{post.title}</h1>
      <p className="text-muted-foreground">
        {post.status_label} · {post.format} · {post.template ?? "no template"}
        {post.revision ? ` · version ${post.revision + 1}` : ""}
      </p>
      {post.media &&
        (post.media.type === "video/mp4" ? (
          <video src={`/posts/${post.id}/media`} controls className="max-h-[70vh] w-auto rounded-lg" />
        ) : (
          // eslint-disable-next-line @next/next/no-img-element -- a private, signed-in file
          <img src={`/posts/${post.id}/media`} alt={`The image post: ${post.title}`} className="max-h-[70vh] w-auto rounded-lg" />
        ))}
      {post.feedback && (
        <section>
          <h2 className="font-heading text-xl">The founder&apos;s feedback</h2>
          <p className="whitespace-pre-wrap">{post.feedback}</p>
        </section>
      )}
      {post.captions && (
        <section>
          <h2 className="font-heading text-xl">Captions</h2>
          {Object.entries(post.captions).map(([platform, text]) => (
            <div key={platform} className="mt-2">
              <h3 className="font-medium capitalize">{platform}</h3>
              <p className="whitespace-pre-wrap text-sm">{text}</p>
            </div>
          ))}
        </section>
      )}
      {post.drive_folder_url && (
        <a href={post.drive_folder_url} className="underline underline-offset-4" rel="noreferrer" target="_blank">
          Open its folder in the poster&apos;s Drive
        </a>
      )}
      {post.detail && <p className="text-sm text-muted-foreground whitespace-pre-wrap">{post.detail}</p>}
    </article>
  );
}
