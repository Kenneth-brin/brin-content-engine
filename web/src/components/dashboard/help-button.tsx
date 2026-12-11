"use client";

import { MotionConfig, motion, type Variants } from "motion/react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import Magnet from "@/components/Magnet";

import { HoverTip } from "./hover-tip";

// The question mark wonders: on hover or focus it tilts side to side and its dot bounces; a press squeezes the
// button; and as the pointer comes near, the button leans toward it (React Bits' Magnet, gentle: at most 6 px).
// Drawn by hand (the same shape as lucide's circle-help) so its parts can move. All still with reduced motion.
const MARK: Variants = {
  rest: { rotate: 0 },
  wonder: { rotate: [0, -14, 10, -6, 0], transition: { duration: 0.7, ease: "easeInOut" } },
};
const DOT: Variants = {
  rest: { y: 0 },
  wonder: { y: [0, -3.5, 0, -1.5, 0], transition: { duration: 0.6, ease: "easeOut", delay: 0.08 } },
};

const MotionLink = motion.create(Link);

// Floats in the bottom-right corner of every dashboard page, on the card colour with a soft shadow.
const CORNER = "fixed right-4 bottom-4 z-40 sm:right-6 sm:bottom-6";
const BUTTON =
  "grid size-12 place-items-center rounded-full border border-border shadow-card transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

export function HelpButton() {
  const here = usePathname() === "/help";
  return (
    <MotionConfig reducedMotion="user">
      <div className={CORNER}>
      <Magnet padding={40} magnetStrength={3} maxOffset={6} scale={1.06} spring={{ stiffness: 220, damping: 18 }}>
      <HoverTip label="Help" side="left">
      <MotionLink
        href="/help"
        aria-label="Help"
        aria-current={here ? "page" : undefined}
        initial="rest"
        animate="rest"
        whileHover="wonder"
        whileFocus="wonder"
        whileTap={{ scale: 0.88 }}
        className={`${BUTTON} ${here ? "bg-[color-mix(in_srgb,var(--action)_15%,var(--card))] text-action" : "bg-card text-foreground hover:bg-[color-mix(in_srgb,var(--foreground)_6%,var(--card))]"}`}
      >
        <QuestionMark />
      </MotionLink>
      </HoverTip>
      </Magnet>
      </div>
    </MotionConfig>
  );
}

/** The resting button, shown while the address is being read. */
export function HelpButtonStill() {
  return (
    <div className={CORNER}>
      <Link href="/help" aria-label="Help" className={`${BUTTON} bg-card text-foreground`}>
        <QuestionMark />
      </Link>
    </div>
  );
}

function QuestionMark() {
  return (
    <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="10" />
      <motion.path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" variants={MARK} />
      <motion.path d="M12 17h.01" variants={DOT} />
    </svg>
  );
}
