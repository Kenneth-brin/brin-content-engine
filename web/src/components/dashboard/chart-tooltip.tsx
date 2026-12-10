"use client";

import { AnimatePresence, motion } from "motion/react";
import type { ReactNode } from "react";

/**
 * A small card beside the hovered (or focused) column of a chart: to its right, or to its left in the
 * right part of the chart, so it never leaves the card it is in and never covers the legend. It
 * glides from column to column as the pointer moves along. Lives inside the plot (position: relative).
 *
 * Its position is \`left\` in percent of the plot: one small element, so animating it is cheap.
 */
export function ChartTooltip({
  index,
  count,
  children,
}: {
  index: number | null; // the column under the pointer, or null for none
  count: number; // how many columns the plot has
  children: ReactNode;
}) {
  const flip = index !== null && (index + 1) / count > 0.6;
  const at = index === null ? 0 : ((flip ? index : index + 1) / count) * 100;
  return (
    <AnimatePresence>
      {index !== null && (
        <motion.div
          key="tooltip"
          role="presentation"
          className="pointer-events-none absolute top-1/2 z-20 transition-[left] duration-200 ease-out motion-reduce:transition-none"
          style={{ left: `${at}%` }}
          initial={{ opacity: 0, scale: 0.96 }}
          animate={{ opacity: 1, scale: 1 }}
          exit={{ opacity: 0, scale: 0.98 }}
          transition={{ type: "spring", stiffness: 520, damping: 34 }}
        >
          <div
            className="w-max min-w-44 rounded-xl border border-border bg-popover px-3 py-2.5 text-xs text-popover-foreground shadow-card"
            style={{ translate: `${flip ? "calc(-100% - 10px)" : "10px"} -50%` }}
          >
            {children}
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

/** One line of a tooltip: a colour swatch, a name, and its value on the right. */
export function TooltipRow({ colour, label, value }: { colour?: string; label: ReactNode; value: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-6 py-0.5">
      <span className="flex items-center gap-2 text-muted-foreground">
        {colour && <span className="size-2 rounded-[3px]" style={{ background: colour }} aria-hidden="true" />}
        {label}
      </span>
      <span className="font-medium tabular-nums">{value}</span>
    </div>
  );
}
