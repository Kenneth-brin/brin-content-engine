"use client";

import { ArrowRight } from "lucide-react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useRef, useSyncExternalStore, type ReactNode } from "react";

import BranchedMenu from "@/components/BranchedMenu";

export type HelpTopic = { value: string; label: string; group: string; icon: ReactNode; content: ReactNode };

const onHashChange = (change: () => void) => {
  window.addEventListener("hashchange", change);
  return () => window.removeEventListener("hashchange", change);
};

/** The Help topics: a branched menu of groups on one side, the chosen topic on the other. Each topic has its own
 *  address (/help#statuses), so Back works and a topic can be linked to. */
export function HelpBrowser({ topics }: { topics: HelpTopic[] }) {
  const hash = useSyncExternalStore(onHashChange, () => window.location.hash.slice(1), () => "");
  const active = topics.find((t) => t.value === hash) ?? topics[0];
  const index = topics.indexOf(active);
  const next = topics[index + 1];
  const panel = useRef<HTMLElement>(null);

  const groups = [...new Set(topics.map((t) => t.group))];
  const items = groups.map((group) => ({
    label: group,
    // Icons drawn on the server arrive unresolved; wrapped here, the menu sees an element it can place as is.
    children: topics
      .filter((t) => t.group === group)
      .map(({ value, label, icon }) => ({ value, label, icon: <span className="inline-flex">{icon}</span> })),
  }));

  const choose = (value: string) => {
    window.location.hash = value; // the menu and the panel follow the address
    // On a phone the menu sits above the topic: bring the topic into view.
    if (panel.current && window.matchMedia("(max-width: 1023px)").matches) {
      const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      panel.current.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" });
    }
  };

  return (
    <MotionConfig reducedMotion="user">
      <div className="grid gap-6 lg:grid-cols-[260px_minmax(0,1fr)] lg:gap-10">
        <div className="lg:sticky lg:top-24 lg:self-start">
          <BranchedMenu
            items={items}
            defaultOpen={groups.map((_, i) => i)}
            active={active.value}
            onSelect={(value) => choose(value)}
            ariaLabel="Help topics"
            color="var(--foreground)"
            accentColor="var(--action)"
            lineColor="var(--border)"
            width={260}
            rowHeight={38}
            fontSize={15}
          />
        </div>
        <section
          ref={panel}
          aria-labelledby="help-topic"
          className="min-h-80 scroll-mt-28 rounded-[20px] bg-card p-6 shadow-card sm:p-8"
        >
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={active.value}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.22, ease: [0.23, 1, 0.32, 1] }}
              className="grid gap-5"
            >
              <div className="grid gap-1">
                <p className="text-sm text-muted-foreground">{active.group}</p>
                <h2 id="help-topic" className="font-heading text-2xl">
                  {active.label}
                </h2>
              </div>
              <div className="max-w-2xl">{active.content}</div>
              {next && (
                <button
                  type="button"
                  onClick={() => choose(next.value)}
                  className="mt-2 inline-flex min-h-10 w-fit items-center gap-2 rounded-full border border-border px-4 text-sm font-medium transition-colors hover:bg-foreground/[0.05] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                >
                  Next: {next.label}
                  <ArrowRight className="size-4" aria-hidden="true" />
                </button>
              )}
            </motion.div>
          </AnimatePresence>
        </section>
      </div>
    </MotionConfig>
  );
}
