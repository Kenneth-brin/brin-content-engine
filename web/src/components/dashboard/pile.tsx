"use client";

import { motion, type Transition, type Variants } from "motion/react";
import Link from "next/link";
import { useState } from "react";

import type { Stage } from "@/lib/engine-types";

import { StageDot } from "./stage";

export type PileItem = {
  id: number;
  title: string;
  thumb: string | null; // null: no picture on this server
  stage: Stage;
  status: string;
  note?: string | null; // what the founder said, shown under the card
};

// A blank card for posts with no picture (not made yet, or the file is gone after a deploy).
export const NO_PICTURE =
  "data:image/svg+xml;charset=utf-8," +
  encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 5"><rect width="4" height="5" fill="#1D2840"/></svg>');

// How the top four cards lie in a pile, and how far they fan when the pointer is over it.
const LIE = [
  { rotate: 0, x: 0, y: 0 },
  { rotate: -6, x: -9, y: 3 },
  { rotate: 7, x: 10, y: 5 },
  { rotate: -11, x: -14, y: 8 },
];
const SPRING: Transition = { type: "spring", stiffness: 420, damping: 36, mass: 0.9 };

const FAN_ROTATE = 1.9;
const FAN_SPREAD = 2.4;
// Offsets are for a 120 px card; k scales them to the pile's size, so a small pile fans as far, relatively.
const lying: Variants = {
  rest: ({ i, k }: { i: number; k: number }) => ({ rotate: LIE[i].rotate, x: LIE[i].x * k, y: LIE[i].y * k, transition: SPRING }),
  fan: ({ i, k }: { i: number; k: number }) => ({
    rotate: LIE[i].rotate * FAN_ROTATE,
    x: LIE[i].x * FAN_SPREAD * k,
    y: (LIE[i].y - 4) * k,
    transition: SPRING,
  }),
};
// Room each side for the widest fan, rotation included, so no card ever hangs past the page edge.
const roomFor = (width: number) => Math.ceil(Math.abs(LIE[3].x) * FAN_SPREAD * (width / 120) + width * 0.12) + 4;

function Still({ item, className = "" }: { item: PileItem; className?: string }) {
  const [src, setSrc] = useState(item.thumb ?? NO_PICTURE);
  return (
    // eslint-disable-next-line @next/next/no-img-element -- a private, signed-in still
    <img
      src={src}
      alt=""
      width={400}
      height={500}
      loading="lazy"
      draggable={false}
      onError={() => setSrc(NO_PICTURE)}
      className={`size-full object-cover ${className}`}
    />
  );
}

/** The pile, closed: up to four cards lying at angles, with how many more there are. A button that opens it. */
export function ClosedPile({
  group,
  items,
  onOpen,
  label,
  width = 120,
}: {
  group: string;
  items: PileItem[];
  onOpen: () => void;
  label: string;
  width?: number;
}) {
  const top = items.slice(0, LIE.length);
  const k = width / 120;
  const room = roomFor(width);
  return (
    <motion.button
      type="button"
      onClick={onOpen}
      aria-expanded={false}
      aria-label={label}
      initial="rest"
      animate="rest"
      whileHover="fan"
      whileFocus="fan"
      className="relative grid shrink-0 cursor-pointer place-items-center rounded-xl py-3 focus-visible:outline-2 focus-visible:outline-ring"
      style={{ width: width + room * 2, paddingInline: room }}
    >
      {top.map((item, i) => (
        <motion.span
          key={item.id}
          layoutId={`${group}-${item.id}`}
          custom={{ i, k }}
          variants={lying}
          transition={SPRING}
          className="block aspect-[4/5] overflow-hidden rounded-lg bg-card shadow-card ring-1 ring-foreground/10"
          style={{ gridArea: "1 / 1", width, zIndex: top.length - i }}
        >
          <Still item={item} />
        </motion.span>
      ))}
      {items.length > top.length && (
        <span className="absolute right-1 top-0 z-10 rounded-full bg-primary px-2 py-0.5 text-xs font-semibold tabular-nums text-primary-foreground">
          +{items.length - top.length}
        </span>
      )}
    </motion.button>
  );
}

/** The pile, open: every card in a grid, each having travelled from its place in the pile. */
export function OpenPile({ group, items }: { group: string; items: PileItem[] }) {
  return (
    <ul className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-x-4 gap-y-6 sm:grid-cols-[repeat(auto-fill,minmax(170px,1fr))]">
      {items.map((item, i) => (
        <motion.li
          key={item.id}
          className="grid min-w-0 content-start gap-2"
          initial={i < LIE.length ? false : { opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ ...SPRING, delay: i < LIE.length ? 0 : Math.min(i - LIE.length, 10) * 0.03 }}
        >
          <Link
            href={`/posts/${item.id}`}
            className="group grid gap-2 rounded-xl text-foreground no-underline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring"
          >
            <motion.span
              layoutId={`${group}-${item.id}`}
              transition={SPRING}
              className="block aspect-[4/5] overflow-hidden rounded-xl bg-card shadow-card ring-1 ring-foreground/10"
            >
              <Still item={item} className="transition-transform duration-300 ease-out group-hover:scale-[1.04] motion-reduce:transition-none" />
            </motion.span>
            <span className="grid gap-0.5">
              <span className="line-clamp-2 text-sm font-medium leading-snug group-hover:underline">{item.title}</span>
              <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <StageDot stage={item.stage} />
                {item.status}
              </span>
            </span>
          </Link>
          {item.note && (
            <blockquote className="border-l-2 border-warn pl-2.5 text-sm text-muted-foreground">&ldquo;{item.note}&rdquo;</blockquote>
          )}
        </motion.li>
      ))}
    </ul>
  );
}
