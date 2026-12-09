import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { pauseEngine, resumeEngine, signOut } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/engine";
import type { Overview } from "@/lib/engine-types";
import { withSession } from "@/lib/session";

export const metadata: Metadata = { title: "Overview" };

// A plain first version showing the real data; the designed screens replace it.
export default function OverviewPage() {
  return (
    <main className="mx-auto grid w-full max-w-5xl gap-8 px-5 py-10">
      <Suspense fallback={<Loading />}>
        <Load />
      </Suspense>
    </main>
  );
}

async function Load() {
  const data = await withSession((session) => api.overview(session));
  return <OverviewView data={data} />;
}

const money = (n: number | null) => (n === null ? "no cap" : `$${n.toFixed(2)}`);
const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("en-US", { timeZone: "America/Chicago", dateStyle: "medium", timeStyle: "short" }) : "never";

function OverviewView({ data }: { data: Overview }) {
  const { engine, spend, ideas, pieces, alerts, runs } = data;
  return (
    <>
      <header className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="font-heading text-3xl">Content engine</h1>
        <div className="flex gap-2">
          <form action={engine.paused ? resumeEngine : pauseEngine}>
            <Button type="submit" variant={engine.paused ? "default" : "outline"}>
              {engine.paused ? "Resume the engine" : "Pause the engine"}
            </Button>
          </form>
          <form action={signOut}>
            <Button type="submit" variant="ghost">Sign out</Button>
          </form>
        </div>
      </header>

      {engine.paused && (
        <p role="status" className="rounded-md bg-warn-bg px-4 py-3">
          Paused by {engine.paused_changed_by ?? "someone"} on {when(engine.paused_changed_at)}. Nothing runs until resumed.
        </p>
      )}

      <section aria-labelledby="spend" className="grid gap-2">
        <h2 id="spend" className="font-heading text-xl">Spend in {spend.month}</h2>
        <p className="text-2xl tabular-nums">
          {money(spend.spent)} <span className="text-muted-foreground">of {money(spend.cap)}</span>
        </p>
        <ul className="text-sm text-muted-foreground">
          {spend.by_step.map((s) => (
            <li key={s.step}>{s.step}: {money(s.spent)}</li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="today" className="grid gap-2">
        <h2 id="today" className="font-heading text-xl">Today&apos;s ideas</h2>
        {ideas.pick ? (
          <p>
            Picked: <b>{ideas.pick.title}</b> ({ideas.pick.automatic ? "chosen at 3 PM" : `by ${ideas.pick.by}`})
          </p>
        ) : (
          <p className="text-muted-foreground">Nothing picked yet.</p>
        )}
        <ol className="list-decimal pl-5">
          {ideas.list.map((i) => (
            <li key={i.id}>{i.title} <span className="text-muted-foreground">({i.format})</span></li>
          ))}
        </ol>
        {ideas.list.length === 0 && <p className="text-muted-foreground">No ideas sent today.</p>}
      </section>

      <section aria-labelledby="posts" className="grid gap-2">
        <h2 id="posts" className="font-heading text-xl">Posts</h2>
        <ul className="grid gap-1">
          {pieces.map((p) => (
            <li key={p.id}>
              <Link href={`/posts/${p.id}`} className="underline underline-offset-4">{p.title}</Link>{" "}
              <span className="text-muted-foreground">{p.status_label}{p.revision ? `, version ${p.revision + 1}` : ""}</span>
            </li>
          ))}
        </ul>
        {pieces.length === 0 && <p className="text-muted-foreground">No posts made yet.</p>}
      </section>

      <section aria-labelledby="alerts" className="grid gap-2">
        <h2 id="alerts" className="font-heading text-xl">Open alerts</h2>
        <ul>{alerts.map((a) => <li key={a.subject + a.opened_at}>{a.subject} <span className="text-muted-foreground">({when(a.opened_at)})</span></li>)}</ul>
        {alerts.length === 0 && <p className="text-muted-foreground">None.</p>}
      </section>

      <section aria-labelledby="runs" className="grid gap-2">
        <h2 id="runs" className="font-heading text-xl">Recent runs</h2>
        <p className="text-sm text-muted-foreground">Last heartbeat: {when(engine.last_heartbeat)}</p>
        <ul className="text-sm">{runs.map((r) => <li key={r.job + r.started_at}>{r.job} {r.run_date}: {r.status}</li>)}</ul>
      </section>
    </>
  );
}

function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading the overview" className="grid gap-4">
      <Skeleton className="h-10 w-1/3" />
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-48 w-full" />
    </div>
  );
}
