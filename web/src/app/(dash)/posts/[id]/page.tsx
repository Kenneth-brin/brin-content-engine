import { ArrowLeft, ChevronDown, ExternalLink } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { ReviewAgainButton } from "@/components/dashboard/review-again-button";
import { StageDot } from "@/components/dashboard/stage";
import { WithdrawButton } from "@/components/dashboard/withdraw-button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/engine";
import type { PostDetail } from "@/lib/engine-types";
import { day, when } from "@/lib/format";
import { withSession } from "@/lib/session";

export const metadata: Metadata = { title: "Post" };

export default function PostPage({ params }: PageProps<"/posts/[id]">) {
  return (
    <div className="grid gap-6">
      <Link href="/posts" className="inline-flex min-h-6 w-fit items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" aria-hidden="true" /> All posts
      </Link>
      <Suspense fallback={<Loading />}>
        <Load params={params} />
      </Suspense>
    </div>
  );
}

async function Load({ params }: { params: PageProps<"/posts/[id]">["params"] }) {
  const { id } = await params;
  if (!/^\d{1,9}$/.test(id)) notFound();
  const post = await withSession((session) => api.post(session, Number(id)));
  if (!post) notFound();
  return <PostView post={post} />;
}

const PLATFORMS: Record<string, string> = { facebook: "Facebook", instagram: "Instagram", linkedin: "LinkedIn" };

type Scene = { question?: string; line_id?: string; rule?: string };

function PostView({ post }: { post: PostDetail }) {
  const captions = Object.entries(post.captions ?? {});
  const scenes = (Array.isArray(post.script?.scenes) ? post.script?.scenes : []) as Scene[];
  return (
    <article className="grid items-start gap-8 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
      <div className="lg:sticky lg:top-24">
        {post.media ? (
          post.media.type === "video/mp4" ? (
            <video
              src={`/posts/${post.id}/media`}
              poster={`/posts/${post.id}/thumb`}
              controls
              playsInline
              preload="none"
              className="aspect-[9/16] w-full rounded-2xl bg-card shadow-card"
            />
          ) : (
            // eslint-disable-next-line @next/next/no-img-element -- a private, signed-in file
            <img
              src={`/posts/${post.id}/media`}
              alt={`The image post: ${post.title}`}
              className="aspect-[4/5] w-full rounded-2xl bg-card object-cover shadow-card"
            />
          )
        ) : (
          <div className="grid aspect-[4/5] w-full place-items-center rounded-2xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
            {post.status === "waiting" || post.status === "scripting" || post.status === "scripted"
              ? "Not rendered yet."
              : "The file is not on this server any more. It is made again if the post needs it."}
          </div>
        )}
      </div>

      <div className="grid gap-8">
        <header className="grid gap-3">
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <StageDot stage={post.stage} />
            {post.status_label}
            {post.revision ? ` · version ${post.revision + 1}` : ""} · {day(post.picked_on)}
          </p>
          <h1 className="font-heading text-3xl leading-tight text-balance md:text-4xl">{post.title}</h1>
          {post.drive_folder_url && post.status !== "withdrawn" && (
            <a
              href={post.drive_folder_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex w-fit items-center gap-1.5 text-sm underline-offset-4 hover:underline"
            >
              Open in Drive <ExternalLink className="size-3.5" aria-hidden="true" />
            </a>
          )}
          {(post.can_withdraw || post.can_review_again) && (
            <div className="flex flex-wrap items-start gap-3">
              {post.can_review_again && <ReviewAgainButton id={post.id} />}
              {post.can_withdraw && <WithdrawButton id={post.id} withPoster={post.status === "with_poster"} />}
            </div>
          )}
        </header>

        {post.feedback && (
          <section aria-labelledby="feedback" className="grid gap-2 rounded-2xl bg-warn-bg p-5">
            <h2 id="feedback" className="text-sm font-medium">The founder said</h2>
            <p className="whitespace-pre-wrap">{post.feedback}</p>
          </section>
        )}

        {post.detail && (
          <section aria-labelledby="detail" className="grid gap-2">
            <h2 id="detail" className="sr-only">Note</h2>
            <p className="whitespace-pre-wrap text-sm">{post.detail}</p>
          </section>
        )}

        {captions.length > 0 && (
          <section aria-labelledby="captions" className="grid gap-3">
            <h2 id="captions" className="font-heading text-xl">Captions</h2>
            <Tabs defaultValue={captions[0][0]}>
              <TabsList>
                {captions.map(([platform]) => (
                  <TabsTrigger key={platform} value={platform}>
                    {PLATFORMS[platform] ?? platform}
                  </TabsTrigger>
                ))}
              </TabsList>
              {captions.map(([platform, text]) => (
                <TabsContent key={platform} value={platform}>
                  <p className="whitespace-pre-wrap rounded-xl bg-card p-4 text-[15px] leading-relaxed shadow-card">{text}</p>
                </TabsContent>
              ))}
            </Tabs>
          </section>
        )}

        <details className="group rounded-2xl border border-border">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-4 rounded-2xl px-5 py-4 font-medium hover:bg-foreground/5 [&::-webkit-details-marker]:hidden">
            Script and research
            <ChevronDown className="size-4 text-muted-foreground transition-transform duration-200 group-open:rotate-180 motion-reduce:transition-none" aria-hidden="true" />
          </summary>
          <div className="grid gap-6 px-5 pb-5">
            {scenes.length > 0 && (
              <ol className="grid gap-2">
                {scenes.map((scene, i) => (
                  <li key={i} className="grid gap-0.5">
                    <p>&ldquo;{scene.question}&rdquo;</p>
                    <p className="text-sm text-muted-foreground">{scene.rule}</p>
                  </li>
                ))}
              </ol>
            )}
            <div className="grid gap-1.5">
              <p>{post.idea.hook}</p>
              <p className="text-sm text-muted-foreground">{post.idea.evidence || post.idea.angle}</p>
              {post.idea.sources.length > 0 && (
                <p className="flex flex-wrap gap-x-3 text-sm">
                  {post.idea.sources.slice(0, 5).map((s, i) =>
                    s.url ? (
                      <a key={i} href={s.url} target="_blank" rel="noreferrer">
                        {s.site ?? "Source"}
                      </a>
                    ) : null,
                  )}
                </p>
              )}
            </div>
            <p className="text-xs text-muted-foreground">
              Made {when(post.created_at)}
              {post.handed_off_at ? ` · sent ${when(post.handed_off_at)}` : ""}
              {post.posted_at ? ` · posted ${when(post.posted_at)}` : ""}
            </p>
          </div>
        </details>
      </div>
    </article>
  );
}

function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading the post" className="grid gap-8 lg:grid-cols-[420px_1fr]">
      <Skeleton className="aspect-[9/16] w-full rounded-2xl" />
      <div className="grid content-start gap-4">
        <Skeleton className="h-5 w-1/2" />
        <Skeleton className="h-12 w-4/5" />
        <Skeleton className="h-40 w-full" />
      </div>
    </div>
  );
}
