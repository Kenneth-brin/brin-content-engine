"use client";

import { CalendarDays, ChevronsDownUp, ChevronsUpDown, Film, ImageIcon } from "lucide-react";
import { LayoutGroup, MotionConfig } from "motion/react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type ReactNode } from "react";

import type { PieceRow, Stage } from "@/lib/engine-types";
import { day } from "@/lib/format";

import { ClosedPile, OpenPile, type PileItem } from "./pile";
import { PostsFilter, readFilters, writeFilters, type Filters } from "./posts-filter";
import { StageDot } from "./stage";

type Group = { key: string; title: string; icon: ReactNode; posts: PieceRow[]; open: boolean };

const NOT_MADE = new Set(["waiting", "scripting", "scripted", "no_template"]);
const STATUS_GROUPS: { stage: Stage; title: string; open: boolean }[] = [
  { stage: "with_people", title: "With people", open: true },
  { stage: "making", title: "Being made", open: true },
  { stage: "done", title: "Posted", open: false },
  { stage: "stopped", title: "Stopped", open: false },
];

function monday(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const date = new Date(Date.UTC(y, m - 1, d));
  date.setUTCDate(date.getUTCDate() - ((date.getUTCDay() + 6) % 7));
  return date.toISOString().slice(0, 10);
}

function sunday(mondayIso: string): string {
  const [y, m, d] = mondayIso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + 6)).toISOString().slice(0, 10);
}

/** The posts the filters let through, in the groups they ask for. */
function grouped(posts: PieceRow[], f: Filters): Group[] {
  const shown = posts.filter((p) => f.show.includes(p.stage) && (f.kind === "all" || p.format === f.kind));
  if (f.group === "type") {
    return (
      [
        { key: "reel", title: "Reels", icon: <Film className="size-4 text-muted-foreground" aria-hidden="true" /> },
        { key: "image", title: "Images", icon: <ImageIcon className="size-4 text-muted-foreground" aria-hidden="true" /> },
      ] as const
    )
      .map((g) => ({ ...g, posts: shown.filter((p) => p.format === g.key), open: true }))
      .filter((g) => g.posts.length);
  }
  if (f.group === "week") {
    const weeks = new Map<string, PieceRow[]>();
    for (const p of shown) {
      if (!p.picked_on) continue;
      const key = monday(p.picked_on);
      weeks.set(key, [...(weeks.get(key) ?? []), p]);
    }
    const thisWeek = monday(new Date().toISOString().slice(0, 10));
    return [...weeks.entries()]
      .sort(([a], [b]) => (a < b ? 1 : -1))
      .map(([key, list], i) => ({
        key,
        title: key === thisWeek ? "This week" : `${day(key)} to ${day(sunday(key))}`,
        icon: <CalendarDays className="size-4 text-muted-foreground" aria-hidden="true" />,
        posts: list,
        open: i === 0,
      }));
  }
  return STATUS_GROUPS.map((g) => ({
    key: g.stage,
    title: g.title,
    icon: <StageDot stage={g.stage} />,
    posts: shown.filter((p) => p.stage === g.stage),
    open: g.open,
  })).filter((g) => g.posts.length);
}

function toItem(p: PieceRow): PileItem {
  return {
    id: p.id,
    title: p.title,
    thumb: NOT_MADE.has(p.status) ? null : `/posts/${p.id}/thumb`,
    stage: p.stage,
    status: `${p.status_label} · ${day(p.picked_on)}`,
  };
}

function GroupSection({ group, scope }: { group: Group; scope: string }) {
  const [open, setOpen] = useState(group.open || group.posts.length === 1);
  const id = `group-${scope}-${group.key}`;
  const items = group.posts.map(toItem);
  return (
    <section aria-labelledby={id} className="grid gap-4">
      <header className="flex items-center justify-between gap-4 border-b border-border pb-3">
        <h2 id={id} className="flex items-center gap-2.5 font-heading text-xl">
          {group.icon}
          {group.title}
          <span className="font-sans text-base tabular-nums text-muted-foreground">{group.posts.length}</span>
        </h2>
        {group.posts.length > 1 && (
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            aria-controls={`${id}-cards`}
            className="flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted-foreground hover:bg-foreground/5 hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring"
          >
            {open ? <ChevronsDownUp className="size-4" aria-hidden="true" /> : <ChevronsUpDown className="size-4" aria-hidden="true" />}
            {open ? "Stack" : "Spread"}
          </button>
        )}
      </header>
      <div id={`${id}-cards`}>
        {open ? (
          <OpenPile group={id} items={items} />
        ) : (
          <div className="flex items-center gap-4">
            <ClosedPile group={id} items={items} onOpen={() => setOpen(true)} label={`Spread the ${group.posts.length} posts in ${group.title}`} />
            <p className="min-w-0 text-sm text-muted-foreground">
              Latest: <span className="text-foreground">{group.posts[0].title}</span>, {day(group.posts[0].picked_on)}
            </p>
          </div>
        )}
      </div>
    </section>
  );
}

export function PostsGallery({ posts }: { posts: PieceRow[] }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const filters = readFilters(new URLSearchParams(params.toString()));
  const groups = grouped(posts, filters);
  const setFilters = (f: Filters) => router.replace(`${pathname}${writeFilters(f)}`, { scroll: false });
  return (
    <MotionConfig reducedMotion="user">
      <LayoutGroup>
        <div className="grid gap-10">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <h1 className="font-heading text-3xl">Posts</h1>
            {posts.length > 0 && <PostsFilter filters={filters} onChange={setFilters} />}
          </div>
          {posts.length === 0 ? (
            <p className="text-muted-foreground">No posts yet. The first comes from the day&apos;s pick.</p>
          ) : groups.length === 0 ? (
            <p className="text-muted-foreground">
              Nothing matches.{" "}
              <button type="button" onClick={() => setFilters(readFilters(new URLSearchParams()))} className="underline underline-offset-4">
                Reset the filter
              </button>
            </p>
          ) : (
            groups.map((g) => <GroupSection key={`${filters.group}-${g.key}`} group={g} scope={filters.group} />)
          )}
        </div>
      </LayoutGroup>
    </MotionConfig>
  );
}
