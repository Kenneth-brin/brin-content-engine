"use client";

import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useEffect, useRef, useState, type ReactNode } from "react";

const DELAY_MS = 350; // long enough not to flicker while the pointer crosses the header

const SIDES = {
  bottom: {
    place: "top-full left-1/2 mt-2 -translate-x-1/2",
    arrow: "-top-1 left-1/2 -translate-x-1/2",
    from: { x: 0, y: -6 },
    origin: { originX: 0.5, originY: 0 },
  },
  left: {
    place: "right-full top-1/2 mr-3 -translate-y-1/2",
    arrow: "-right-1 top-1/2 -translate-y-1/2",
    from: { x: 6, y: 0 },
    origin: { originX: 1, originY: 0.5 },
  },
} as const;

/**
 * A small label beside an icon button (below it, or to its left), in place of the browser's own title tooltip (which cannot be styled or
 * animated). It springs out from the button after a short pause on hover, or at once on keyboard focus; Escape,
 * a click, or leaving hides it. The button already carries the same words as its accessible name, so the label is
 * hidden from screen readers rather than read twice. With reduced motion it only fades.
 */
export function HoverTip({ label, side = "bottom", children }: { label: string; side?: keyof typeof SIDES; children: ReactNode }) {
  const at = SIDES[side];
  const [open, setOpen] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  const show = (now: boolean) => {
    window.clearTimeout(timer.current);
    if (now) setOpen(true);
    else timer.current = window.setTimeout(() => setOpen(true), DELAY_MS);
  };
  const hide = () => {
    window.clearTimeout(timer.current);
    setOpen(false);
  };

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  return (
    <MotionConfig reducedMotion="user">
      <span
        className="relative inline-grid"
        onPointerEnter={(event) => event.pointerType === "mouse" && show(false)}
        onPointerLeave={hide}
        onPointerDown={hide}
        onFocus={(event) => event.target.matches(":focus-visible") && show(true)}
        onBlur={hide}
      >
        {children}
        <AnimatePresence>
          {open && (
            <span className={`pointer-events-none absolute z-50 ${at.place}`} aria-hidden="true">
              <motion.span
                data-hover-tip=""
                initial={{ opacity: 0, ...at.from, scale: 0.9 }}
                animate={{ opacity: 1, x: 0, y: 0, scale: 1 }}
                exit={{ opacity: 0, x: at.from.x / 2, y: at.from.y / 2, scale: 0.96, transition: { duration: 0.12 } }}
                transition={{ type: "spring", stiffness: 520, damping: 30, opacity: { duration: 0.15 } }}
                style={at.origin}
                className="relative block rounded-lg bg-foreground px-2.5 py-1.5 text-xs font-medium whitespace-nowrap text-background shadow-card"
              >
                <span className={`absolute size-2 rotate-45 rounded-[1px] bg-foreground ${at.arrow}`} />
                <span className="relative">{label}</span>
              </motion.span>
            </span>
          )}
        </AnimatePresence>
      </span>
    </MotionConfig>
  );
}
