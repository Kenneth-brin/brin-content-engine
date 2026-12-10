"""The weekly summary (PLAN.md, Topic 7: Visibility), to Kenneth and the founder on Friday afternoon.

Plain words, no code terms: what was proposed and picked, what was made and what became of it (posted, with
the founder, not approved and why, not made and why), the evidence behind the ideas, which pain points and
formats were posted, and spend against the monthly cap. Results per post (signups, reach) are not counted
yet: the tracked links are in place for when the signup source is found (PLAN.md, Phase 5).
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import costs
from .config import CENTRAL
from .models import (
    EVERGREEN, FAILED, FRESH, HANDING_OFF, MORNING, NO_TEMPLATE, NOT_POSTED, POSTED, READING_FEEDBACK, REJECTED,
    RENDERED, RENDERING, SCRIPTED, SCRIPTING, SENT, SUGGESTION, WAITING, WITH_MARKETING, WITH_POSTER, WITHDRAWN,
    DayPick, Evidence, EvidenceCluster, Idea, IdeaBatch, JobRun, Piece, ResearchPlan, ResearchRun, UsageEntry,
)
from .services import Services

IN_PROGRESS = (WAITING, SCRIPTING, SCRIPTED, RENDERING, RENDERED, HANDING_OFF, REJECTED, READING_FEEDBACK)


def week_of(day: date) -> tuple[date, date]:
    """Monday to Sunday of the week holding day."""
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)


def _first_sentence(text: str | None, limit: int = 160) -> str:
    text = " ".join((text or "").split())
    end = text.find(". ")
    text = text[: end + 1] if 0 < end < limit else text
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def build(session: Session, settings, today: date, now: datetime) -> tuple[str, str]:
    monday, sunday = week_of(today)
    days = (IdeaBatch.run_date >= monday) & (IdeaBatch.run_date <= sunday)
    lines: list[str] = [f"The content engine's week, {monday:%a %d %b} to {sunday:%a %d %b %Y}."]

    # ---- ideas and picks
    mornings = session.scalar(select(func.count()).select_from(IdeaBatch).where(days, IdeaBatch.kind == MORNING,
                                                                                    IdeaBatch.status == SENT)) or 0
    suggestions = session.scalar(select(func.count()).select_from(IdeaBatch).where(days, IdeaBatch.kind == SUGGESTION,
                                                                                       IdeaBatch.status == SENT)) or 0
    labels = Counter(session.scalars(select(Idea.label).join(IdeaBatch).where(days, IdeaBatch.status == SENT)))
    picks = session.scalars(select(DayPick).where(DayPick.run_date >= monday, DayPick.run_date <= sunday)).all()
    automatic = sum(1 for p in picks if p.automatic)
    lines += ["", "Ideas",
              f"- {_plural(mornings, 'ideas email')} and {_plural(suggestions, 'set')} made from marketing's suggestions.",
              f"- Ideas sent: {labels.get(FRESH, 0)} backed by fresh research, {labels.get(EVERGREEN, 0)} from "
              "the knowledge base's standing angles.",
              f"- {_plural(len(picks), 'day')} with a pick: {len(picks) - automatic} chosen by marketing, "
              f"{automatic} chosen automatically at 3 PM."]

    # ---- evidence
    runs = session.scalars(select(ResearchRun).join(ResearchPlan)
                           .where(ResearchPlan.run_date >= monday, ResearchPlan.run_date <= sunday)).all()
    run_ids = [r.id for r in runs]
    kept = session.scalar(select(func.count()).select_from(Evidence).where(Evidence.research_run_id.in_(run_ids),
                                                                           Evidence.kept.is_(True))) if run_ids else 0
    themes = session.scalar(select(func.count()).select_from(EvidenceCluster)
                            .where(EvidenceCluster.research_run_id.in_(run_ids))) if run_ids else 0
    lines += ["", "Research",
              f"- {_plural(len(runs), 'research run')}: {_plural(kept or 0, 'post or page')} kept as evidence, "
              f"grouped into {_plural(themes or 0, 'theme')}." if runs else "- No research ran this week."]
    skipped = session.scalar(select(func.count()).select_from(JobRun).where(
        JobRun.job == "research", JobRun.run_date >= monday, JobRun.run_date <= sunday,
        JobRun.detail.like("Research skipped:%"))) or 0
    if skipped:  # RESEARCH_MODE=as_needed: days the stock of unused themes was enough
        lines.append(f"- Skipped on {_plural(skipped, 'day')}: enough unused research was in stock, so nothing was paid.")

    # ---- what was made and what became of it
    pieces = session.scalars(select(Piece).where(Piece.run_date >= monday, Piece.run_date <= sunday)
                             .order_by(Piece.run_date)).all()
    ideas = {i.id: i for i in session.scalars(select(Idea).where(Idea.id.in_([p.idea_id for p in pieces])))} if pieces else {}
    groups: dict[str, list[str]] = {}
    for piece in pieces:
        idea = ideas.get(piece.idea_id)
        title = f"\"{idea.title}\" ({piece.run_date:%a})" if idea else f"piece {piece.id}"
        version = f", version {piece.revision + 1}" if piece.revision else ""
        if piece.status == POSTED:
            groups.setdefault("Posted", []).append(f"{title}{version}")
        elif piece.status == WITH_POSTER:
            groups.setdefault("With the founder for approval", []).append(f"{title}{version}")
        elif piece.status == NOT_POSTED:
            groups.setdefault("Not approved, and not to be posted", []).append(f"{title}: \"{_first_sentence(piece.feedback)}\"")
        elif piece.status == WITH_MARKETING:
            groups.setdefault("Not approved, left with marketing", []).append(
                f"{title}: {_first_sentence(piece.detail)}"
                + (f" The founder said: \"{_first_sentence(piece.feedback)}\"" if piece.feedback else ""))
        elif piece.status in (FAILED, NO_TEMPLATE):
            groups.setdefault("Not made", []).append(f"{title}: {_first_sentence(piece.detail)}")
        elif piece.status == WITHDRAWN:
            groups.setdefault("Withdrawn (its folder was deleted)", []).append(title)
        elif piece.status in IN_PROGRESS:
            note = " (a new version from the founder's feedback)" if piece.revision else ""
            groups.setdefault("Still being made", []).append(f"{title}{note}")
    remade = [p for p in pieces if p.revision]
    lines += ["", "Posts",
              f"- {_plural(len(pieces), 'post')} started this week; "
              f"{_plural(len(remade), 'was', 'were')} remade from the founder's feedback." if pieces
              else "- No posts were started this week."]
    for heading in ("Posted", "With the founder for approval", "Still being made", "Not approved, and not to be posted",
                    "Not approved, left with marketing", "Not made", "Withdrawn (its folder was deleted)"):
        if heading in groups:
            lines += [f"{heading}:"] + [f"  - {entry}" for entry in groups[heading]]

    # ---- what is working
    posted = Counter((ideas[p.idea_id].stream, ideas[p.idea_id].format) for p in pieces
                     if p.status == POSTED and p.idea_id in ideas)
    lines += ["", "Pain points and formats posted"]
    lines += ([f"- {stream}, {fmt}: {_plural(n, 'post')}" for (stream, fmt), n in sorted(posted.items())]
              or ["- Nothing was posted this week."])
    lines += ["- Results per post (demo tries, signups, reach) are not counted yet. Every Facebook and LinkedIn post "
              "carries its own tracked link, so they can be counted once the signup source is connected."]

    # ---- spend
    budget_month = costs.month_key(now)
    spent = costs.month_to_date(session, budget_month)
    start = datetime.combine(monday, time.min, tzinfo=CENTRAL)
    week_spent = Decimal(session.scalar(select(func.coalesce(func.sum(UsageEntry.cost_usd), 0))
                                        .where(UsageEntry.created_at >= start)) or 0)
    cap = settings.monthly_spend_cap_usd
    lines += ["", "Spend",
              f"- This week: {costs.usd(week_spent)}.",
              f"- This month so far: {costs.usd(spent)}" + (f" of the {costs.usd(cap)} cap ({spent / cap:.0%})." if cap
                                                            else " (no monthly cap is set).")]
    subject = (f"Content engine weekly summary, week of {monday:%d %b}: "
               f"{_plural(len(groups.get('Posted', [])), 'post')} posted, {len(pieces)} started")
    return subject, "\n".join(lines)


def weekly(services: Services, run) -> str:
    """The Friday job: the summary to Kenneth and the founder. Free (no paid call)."""
    from . import notices
    from .models import utcnow

    now = utcnow()
    with services.sessions() as session:
        subject, text = build(session, services.settings, run.run_date, now)
        recipients = services.settings.alert_recipients
        if not recipients:
            return "Weekly summary not sent: no addresses for Kenneth or the founder."
        # Stored first and retried every tick until it goes out (notices.py): never lost to a mail outage.
        sent = notices.notify_once(session, services.mailer, key=f"weekly-summary:{run.run_date.isoformat()}",
                                   recipients=recipients, subject=subject, text=text)
    return f"Weekly summary sent to {len(recipients)}." if sent else "Weekly summary stored; its email will be retried."
