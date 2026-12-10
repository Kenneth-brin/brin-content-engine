// Plain-words formatting for the dashboard. Every time is shown in US Central, the engine's own clock.

const CENTRAL = "America/Chicago";

export const money = (n: number | null | undefined) =>
  n === null || n === undefined
    ? "no cap"
    : `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export function when(iso: string | null | undefined, fallback = "never"): string {
  if (!iso) return fallback;
  return new Date(iso).toLocaleString("en-US", {
    timeZone: CENTRAL,
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** A calendar day (YYYY-MM-DD) as "Dec 14". */
export function day(isoDate: string | null | undefined): string {
  if (!isoDate) return "";
  const [y, m, d] = isoDate.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-US", { timeZone: "UTC", month: "short", day: "numeric" });
}

export function ago(iso: string | null | undefined, now: number): string {
  if (!iso) return "";
  const minutes = Math.round((now - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

/** Engine step names ("research.gather.A") as words. */
export function stepName(step: string): string {
  const names: Record<string, string> = {
    research: "Research",
    ideas: "Ideas",
    content: "Posts",
    compliance: "Checks",
  };
  return names[step.split(".")[0]] ?? step;
}

/** US Central wall-clock parts of an instant. */
export function centralParts(at: Date): { year: number; month: number; day: number; hour: number; minute: number; second: number } {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-US", {
      timeZone: CENTRAL,
      year: "numeric",
      month: "numeric",
      day: "numeric",
      hour: "numeric",
      minute: "numeric",
      second: "numeric",
      hourCycle: "h23",
    })
      .formatToParts(at)
      .filter((p) => p.type !== "literal")
      .map((p) => [p.type, Number(p.value)]),
  );
  return parts as { year: number; month: number; day: number; hour: number; minute: number; second: number };
}
