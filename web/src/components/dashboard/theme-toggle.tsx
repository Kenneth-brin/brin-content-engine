"use client";

import { motion, MotionConfig } from "motion/react";
import { useTheme } from "next-themes";
import { useId, useRef, useSyncExternalStore } from "react";

import { HoverTip } from "./hover-tip";

const noop = () => () => {};
const SPRING = { type: "spring", stiffness: 260, damping: 22 } as const;
const RAYS = Array.from({ length: 8 }, (_, i) => i * 45);

/**
 * Light or dark. The icon is one drawing: a sun whose rays spin away while a shadow slides across
 * it into a crescent moon, and back. On a click the new theme grows from the switch as a circle
 * (a view transition); with reduced motion, or a browser without view transitions, it just switches.
 */
export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  const mounted = useSyncExternalStore(noop, () => true, () => false);
  const button = useRef<HTMLButtonElement>(null);
  const mask = useId();
  const dark = mounted && resolvedTheme === "dark";
  const next = dark ? "light" : "dark";

  const flip = () => {
    const root = document.documentElement;
    const apply = () => {
      root.classList.toggle("dark", next === "dark");
      root.style.colorScheme = next;
      setTheme(next);
    };
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced || !("startViewTransition" in document)) {
      apply();
      return;
    }
    const box = button.current?.getBoundingClientRect();
    const x = box ? box.left + box.width / 2 : window.innerWidth;
    const y = box ? box.top + box.height / 2 : 0;
    const r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    root.style.setProperty("--reveal-x", `${x}px`);
    root.style.setProperty("--reveal-y", `${y}px`);
    root.style.setProperty("--reveal-r", `${r}px`);
    root.dataset.themeSwitching = "";
    const transition = document.startViewTransition(apply);
    transition.finished.finally(() => delete root.dataset.themeSwitching);
  };

  return (
    <MotionConfig reducedMotion="user">
      <HoverTip label={mounted ? `Switch to ${next} mode` : "Switch light or dark mode"}>
      <button
        ref={button}
        type="button"
        onClick={flip}
        aria-label={mounted ? `Switch to ${next} mode` : "Switch light or dark mode"}
        className="grid size-10 place-items-center rounded-full text-foreground transition-colors hover:bg-foreground/[0.07] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        <motion.svg
          viewBox="0 0 24 24"
          width="22"
          height="22"
          aria-hidden="true"
          initial={false}
          animate={{ rotate: dark ? 40 : 0 }}
          transition={SPRING}
        >
          <mask id={mask}>
            <rect width="24" height="24" fill="white" />
            {/* The shadow that turns the sun into a crescent. */}
            <motion.circle r="7" fill="black" initial={false} animate={{ cx: dark ? 16.5 : 30, cy: dark ? 7.5 : 0 }} transition={SPRING} />
          </mask>
          <motion.circle
            cx="12"
            cy="12"
            fill="currentColor"
            mask={`url(#${mask})`}
            initial={false}
            animate={{ r: dark ? 8 : 4.5 }}
            transition={SPRING}
          />
          <motion.g
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            style={{ transformOrigin: "12px 12px" }}
            initial={false}
            animate={{ rotate: dark ? -90 : 0, scale: dark ? 0.4 : 1, opacity: dark ? 0 : 1 }}
            transition={SPRING}
          >
            {RAYS.map((deg) => (
              <line key={deg} x1="12" y1="2.5" x2="12" y2="4.5" transform={`rotate(${deg} 12 12)`} />
            ))}
          </motion.g>
        </motion.svg>
      </button>
      </HoverTip>
    </MotionConfig>
  );
}
