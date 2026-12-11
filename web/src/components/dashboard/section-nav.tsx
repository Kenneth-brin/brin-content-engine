"use client";

import { MotionConfig, motion } from "motion/react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { SECTIONS } from "@/lib/sections";

/** The highlighted section, or null on a page that is none of them (Help). */
function sectionOf(pathname: string): number | null {
  if (pathname === "/") return 0;
  if (pathname.startsWith("/posts")) return 1;
  if (pathname.startsWith("/weekly")) return 2;
  if (pathname.startsWith("/insights")) return 3;
  if (pathname.startsWith("/spend")) return 4;
  return null;
}

/** The section links. One highlight slides to the current section (and simply appears when motion is reduced). */
export function SectionNav() {
  const active = sectionOf(usePathname());
  return (
    <MotionConfig reducedMotion="user">
      <SectionList active={active} animated />
    </MotionConfig>
  );
}

export function SectionList({ active, animated = false }: { active: number | null; animated?: boolean }) {
  return (
    <ul className="flex max-w-full overflow-x-auto rounded-full bg-foreground/[0.06] p-1 [scrollbar-width:none] max-sm:w-full max-sm:justify-between">
      {SECTIONS.map((section, i) => (
        <li key={section.href} className="relative shrink-0">
          {i === active &&
            (animated ? (
              <motion.span
                layoutId="section-highlight"
                className="absolute inset-0 rounded-full bg-primary"
                transition={{ type: "spring", bounce: 0.18, duration: 0.4 }}
                aria-hidden="true"
              />
            ) : (
              <span className="absolute inset-0 rounded-full bg-primary" aria-hidden="true" />
            ))}
          <Link
            href={section.href}
            aria-current={i === active ? "page" : undefined}
            className={`relative block rounded-full px-2 py-1.5 text-[13px] font-medium sm:px-4 sm:text-sm no-underline transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ${
              i === active ? "text-primary-foreground" : "text-muted-foreground hover:text-foreground"
            }`}
          >
            {section.label}
          </Link>
        </li>
      ))}
    </ul>
  );
}
