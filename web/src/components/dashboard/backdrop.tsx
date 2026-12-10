"use client";

import DotGrid from "@/components/DotGrid";
import { useDark } from "@/lib/use-dark";

// Quieter than the poster's header band: dots barely above the page colour, warming to Brin
// blue near the pointer.
const COLOURS = {
  light: { base: "#E4E0D7", active: "#4356C9" },
  dark: { base: "#141E35", active: "#8FA0FF" },
};

/**
 * A field of dots behind every page that leans away from the pointer (React Bits DotGrid, as in
 * the social poster). Decoration only: hidden from screen readers, never takes a click, fades out
 * towards the bottom so it never sits under the work, and stays still with reduced motion.
 */
export function Backdrop() {
  const dark = useDark();
  const colours = dark ? COLOURS.dark : COLOURS.light;
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 -z-10 [mask-image:radial-gradient(120%_70%_at_50%_0%,#000_20%,transparent_75%)]"
    >
      <DotGrid
        dotSize={2.5}
        gap={20}
        baseColor={colours.base}
        activeColor={colours.active}
        proximity={140}
        strength={0.6}
        swell={0.5}
        glow={0.3}
        clickShock={false}
        intro={false}
      />
    </div>
  );
}
