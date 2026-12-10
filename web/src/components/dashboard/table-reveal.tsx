"use client";

import { ChevronRight } from "lucide-react";
import { AnimatePresence, MotionConfig, motion, type Variants } from "motion/react";
import { useId, useState, type ReactNode } from "react";

/** A chart's numbers as a table, folded away until asked for: the chevron turns, the panel slides open and
 *  the rows rise in one after another. With reduced motion it simply opens. */
export function TableReveal({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <MotionConfig reducedMotion="user">
      <div className="text-sm">
        <button
          type="button"
          data-table-toggle=""
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen((o) => !o)}
          className="-mx-1.5 inline-flex min-h-7 items-center gap-1 rounded-md px-1.5 text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring"
        >
          <motion.span animate={{ rotate: open ? 90 : 0 }} transition={{ type: "spring", stiffness: 420, damping: 30 }} className="grid">
            <ChevronRight className="size-4" aria-hidden="true" />
          </motion.span>
          {open ? "Hide the table" : "Show as a table"}
        </button>
        <AnimatePresence initial={false}>
          {open && (
            <motion.div
              id={id}
              key="table"
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ height: { type: "spring", bounce: 0, duration: 0.45 }, opacity: { duration: 0.2 } }}
              className="overflow-hidden"
            >
              <div className="pt-3">{children}</div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </MotionConfig>
  );
}

/** For the table's body and rows: rows rise in one after another when the table opens. */
export const BODY: Variants = { hidden: {}, shown: { transition: { staggerChildren: 0.03, delayChildren: 0.08 } } };
export const ROW: Variants = {
  hidden: { opacity: 0, y: 6 },
  shown: { opacity: 1, y: 0, transition: { type: "spring", stiffness: 380, damping: 30 } },
};
/** A bar inside a row that grows from the left, after its row has risen in. */
export const GROW: Variants = {
  hidden: { scaleX: 0 },
  shown: { scaleX: 1, transition: { type: "spring", stiffness: 160, damping: 24, delay: 0.12 } },
};

export const ROW_CLASS = "border-t border-border transition-colors hover:bg-foreground/[0.04]";
