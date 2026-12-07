"""The option A vs option B comparison for the research test week (PLAN.md, Topic 5).

Both options run on the same plan each day, so the numbers compare like for
like. The deciding question is whether option B (Opus gathers) finds kept
evidence that option A (Haiku gathers) misses, and what that costs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Evidence, EvidenceCluster, ResearchPlan, ResearchRun


@dataclass
class OptionTotals:
    option: str
    run_dates: set = field(default_factory=set)
    searches: int = 0
    candidates: int = 0
    rejected: int = 0
    kept: int = 0
    themes: int = 0
    fresh_themes: int = 0
    best_scores: list[Decimal] = field(default_factory=list)
    cost: Decimal = Decimal(0)
    kept_urls: set[str] = field(default_factory=set)


def compare(session: Session, since: date, until: date) -> dict[str, OptionTotals]:
    totals: dict[str, OptionTotals] = {}
    runs = session.scalars(
        select(ResearchRun).join(ResearchPlan).where(ResearchPlan.run_date >= since, ResearchPlan.run_date <= until)
    ).all()
    for run in runs:
        t = totals.setdefault(run.option, OptionTotals(run.option))
        t.run_dates.add(session.get(ResearchPlan, run.plan_id).run_date)
        t.searches += run.searches
        t.candidates += run.items_found
        t.rejected += run.items_rejected
        t.kept += run.items_kept
        t.cost += Decimal(run.cost_usd)
        clusters = session.scalars(select(EvidenceCluster).where(EvidenceCluster.research_run_id == run.id)).all()
        t.themes += len(clusters)
        t.fresh_themes += sum(1 for c in clusters if c.fresh)
        if clusters:
            t.best_scores.append(max(Decimal(c.score) for c in clusters))
        t.kept_urls |= set(session.scalars(select(Evidence.url).where(Evidence.research_run_id == run.id, Evidence.kept.is_(True))))
    return totals


def render(totals: dict[str, OptionTotals], since: date, until: date) -> str:
    if not totals:
        return f"No research runs between {since} and {until}."
    lines = [f"Research {since} to {until}", ""]
    header = f"{'':28}" + "".join(f"{'Option ' + o:>14}" for o in sorted(totals))
    lines.append(header)

    def row(label: str, value) -> None:
        lines.append(f"{label:28}" + "".join(f"{value(totals[o]):>14}" for o in sorted(totals)))

    row("Days run", lambda t: len(t.run_dates))
    row("Searches", lambda t: t.searches)
    row("Candidates found", lambda t: t.candidates)
    row("Rejected by checks", lambda t: t.rejected)
    row("Evidence kept", lambda t: t.kept)
    row("Themes (fresh)", lambda t: f"{t.themes} ({t.fresh_themes})")
    row("Average best theme score", lambda t: f"{sum(t.best_scores) / len(t.best_scores):.2f}" if t.best_scores else "-")
    row("Cost", lambda t: f"${t.cost:.2f}")
    row("Cost per kept item", lambda t: f"${t.cost / t.kept:.3f}" if t.kept else "-")
    if {"A", "B"} <= set(totals):
        a, b = totals["A"].kept_urls, totals["B"].kept_urls
        lines += [
            "",
            f"Kept pages found by both: {len(a & b)}",
            f"Kept pages only option A found (Haiku gathers): {len(a - b)}",
            f"Kept pages only option B found (Opus gathers): {len(b - a)}",
        ]
    return "\n".join(lines)


def report(session: Session, days: int, until: date) -> str:
    since = until - timedelta(days=days - 1)
    return render(compare(session, since, until), since, until)
