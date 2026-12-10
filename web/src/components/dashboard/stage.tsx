import type { Stage } from "@/lib/engine-types";

// Where a post stands, as one colour everywhere: being made, waiting on a person, out, or stopped.
export const STAGE_LABELS: Record<Stage, string> = {
  making: "Being made",
  with_people: "With people",
  done: "Posted",
  stopped: "Stopped",
};

const STAGE_CLASS: Record<Stage, string> = {
  making: "bg-action",
  with_people: "bg-warn",
  done: "bg-ok",
  stopped: "bg-muted-foreground/50",
};

export const STAGE_ACCENT: Record<Stage, string> = {
  making: "#8FA0FF",
  with_people: "#F2C46D",
  done: "#3FE0CF",
  stopped: "#6B7690",
};

export function StageDot({ stage }: { stage: Stage }) {
  return (
    <span className={`inline-block size-2 shrink-0 rounded-full ${STAGE_CLASS[stage]}`} aria-hidden="true" title={STAGE_LABELS[stage]} />
  );
}
