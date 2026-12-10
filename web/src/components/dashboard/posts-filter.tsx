"use client";

import { SlidersHorizontal } from "lucide-react";
import { Popover } from "radix-ui";

import RubberSegment from "@/components/RubberSegment";
import type { Stage } from "@/lib/engine-types";
import { useDark } from "@/lib/use-dark";

import { StageDot, STAGE_LABELS } from "./stage";

export type GroupBy = "status" | "type" | "week";
export type Kind = "all" | "reel" | "image";
export const ALL_STAGES: Stage[] = ["with_people", "making", "done", "stopped"];

export type Filters = { group: GroupBy; show: Stage[]; kind: Kind };
export const DEFAULT_FILTERS: Filters = { group: "status", show: ALL_STAGES, kind: "all" };

/** Filters from the address (?group=week&show=done,stopped&type=reel), so a reload or a bookmark keeps the view.
 * Changes replace the address rather than add to the history: Back leaves the page, not each chip toggled. */
export function readFilters(params: URLSearchParams): Filters {
  const group = params.get("group");
  const kind = params.get("type");
  const show = (params.get("show") ?? "").split(",").filter((s): s is Stage => ALL_STAGES.includes(s as Stage));
  return {
    group: group === "type" || group === "week" ? group : "status",
    show: show.length ? show : ALL_STAGES,
    kind: kind === "reel" || kind === "image" ? kind : "all",
  };
}

export function writeFilters(f: Filters): string {
  const params = new URLSearchParams();
  if (f.group !== "status") params.set("group", f.group);
  if (f.show.length !== ALL_STAGES.length) params.set("show", f.show.join(","));
  if (f.kind !== "all") params.set("type", f.kind);
  const query = params.toString();
  return query ? `?${query}` : "";
}

function changed(f: Filters): number {
  return Number(f.group !== "status") + Number(f.show.length !== ALL_STAGES.length) + Number(f.kind !== "all");
}

export function PostsFilter({ filters, onChange }: { filters: Filters; onChange: (f: Filters) => void }) {
  const dark = useDark();
  const count = changed(filters);
  const segment = {
    size: "md" as const,
    trackColor: dark ? "rgba(255,255,255,0.06)" : "rgba(14,14,16,0.06)",
    thumbColor: dark ? "#F4F1EA" : "#0D1220",
    textColor: dark ? "#A8B0C2" : "#6B6B73",
    activeTextColor: dark ? "#0D1220" : "#F4F1EA",
  };
  const toggle = (stage: Stage) => {
    const on = filters.show.includes(stage);
    const show = on ? filters.show.filter((s) => s !== stage) : ALL_STAGES.filter((s) => s === stage || filters.show.includes(s));
    if (show.length) onChange({ ...filters, show }); // at least one stage stays on
  };
  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <button
          type="button"
          className="flex h-10 items-center gap-2 rounded-full border border-border bg-card/70 px-4 text-sm font-medium backdrop-blur-sm transition-colors hover:bg-foreground/[0.06] focus-visible:outline-2 focus-visible:outline-ring data-[state=open]:bg-foreground/[0.08]"
        >
          <SlidersHorizontal className="size-4" aria-hidden="true" />
          Filter
          {count > 0 && (
            <span className="grid size-5 place-items-center rounded-full bg-primary text-xs tabular-nums text-primary-foreground">
              {count}
              <span className="sr-only"> on</span>
            </span>
          )}
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={8}
          collisionPadding={16}
          className="z-50 grid w-[min(92vw,22rem)] gap-5 rounded-2xl border border-border bg-popover p-5 text-popover-foreground shadow-card outline-none data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95 motion-reduce:animate-none"
        >
          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium text-muted-foreground">Group by</legend>
            <RubberSegment
              {...segment}
              aria-label="Group by"
              items={[
                { value: "status", label: "Status" },
                { value: "type", label: "Type" },
                { value: "week", label: "Week" },
              ]}
              value={filters.group}
              onChange={(v) => onChange({ ...filters, group: v as GroupBy })}
            />
          </fieldset>
          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium text-muted-foreground">Show</legend>
            <div className="flex flex-wrap gap-2">
              {ALL_STAGES.map((stage) => {
                const on = filters.show.includes(stage);
                return (
                  <button
                    key={stage}
                    type="button"
                    aria-pressed={on}
                    onClick={() => toggle(stage)}
                    className={`flex h-9 items-center gap-2 rounded-full border px-3 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-ring ${
                      on ? "border-foreground/25 bg-foreground/[0.07] text-foreground" : "border-border text-muted-foreground line-through decoration-foreground/30"
                    }`}
                  >
                    <StageDot stage={stage} />
                    {STAGE_LABELS[stage]}
                  </button>
                );
              })}
            </div>
          </fieldset>
          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium text-muted-foreground">Type</legend>
            <RubberSegment
              {...segment}
              aria-label="Type"
              items={[
                { value: "all", label: "All" },
                { value: "reel", label: "Reels" },
                { value: "image", label: "Images" },
              ]}
              value={filters.kind}
              onChange={(v) => onChange({ ...filters, kind: v as Kind })}
            />
          </fieldset>
          <button
            type="button"
            onClick={() => onChange(DEFAULT_FILTERS)}
            disabled={count === 0}
            className="justify-self-start rounded-md px-1 py-1 text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline disabled:opacity-40 disabled:no-underline"
          >
            Reset
          </button>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
