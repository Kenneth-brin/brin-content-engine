"""Research as needed (RESEARCH_MODE=as_needed): research when the stock of unused themes runs low, not every day.

The stock is every theme research found in the last STOCK_DAYS days that is still backed by evidence from the
last EVIDENCE_DAYS days and that no idea has been made from yet (an idea keeps the theme it came from, whether
it was sent, picked, banked or dropped by the gate). The morning ideas draw from the same stock
(ideas/generate.py), so a theme is used once.

The 6 AM research job then decides, in this order:
  1. Stock below RESEARCH_STOCK_MIN_THEMES, or RESEARCH_MAX_GAP_DAYS since the last research: research. Only
     the pain points that ran low (fewer than LOW_PER_PAIN_POINT unused themes) and were not researched in the
     last REST_DAYS days, least recently researched first; when none ran low (the gap rule), the usual daily
     rotation. Industry news and competitors always come along.
  2. Otherwise, news and competitor findings RESEARCH_NEWS_MAX_AGE_DAYS old or more: a news-only run.
  3. Otherwise: no research today, and the job says why.
REST_DAYS stops a pain point that nobody is discussing from being searched again every morning: its stock stays
low, but it waits its turn. In daily mode none of this applies: every run day researches, as before.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import Select, exists, select
from sqlalchemy.orm import Session

from ..config import AS_NEEDED, Settings
from ..knowledge import PainPoint
from ..models import EvidenceCluster, Idea, ResearchPlan, ResearchRun
from .rotation import EXTRA_STREAMS, pick_pain_points

STOCK_DAYS = 14  # themes older than this are not counted (and not offered to ideas)
EVIDENCE_DAYS = 30  # a theme whose newest evidence is older than this is stale
LOW_PER_PAIN_POINT = 2  # a pain point with fewer unused themes than this has run low
REST_DAYS = 3  # a pain point researched this recently is not researched again for running low
IDEAS_PER_DAY = 5  # the morning email's ideas (ideas/flow.py WANT_MORNING): one theme each, at most


def unused_themes(today: date) -> Select:
    """The stock, strongest first: unused, recent and still fresh themes (as a query, so callers can limit it)."""
    used = exists().where(Idea.cluster_id == EvidenceCluster.id)
    return (
        select(EvidenceCluster).join(ResearchRun).join(ResearchPlan)
        .where(ResearchPlan.run_date >= today - timedelta(days=STOCK_DAYS), ResearchPlan.run_date <= today,
               EvidenceCluster.fresh.is_(True), EvidenceCluster.newest_on >= today - timedelta(days=EVIDENCE_DAYS),
               ~used)
        .order_by(EvidenceCluster.score.desc(), EvidenceCluster.id)
    )


def stock_by_stream(session: Session, today: date) -> dict[str, int]:
    """Unused themes per stream (PP-01 ..., industry-news, competitor). The stock is small: counted in Python."""
    counts: dict[str, int] = {}
    for cluster in session.scalars(unused_themes(today)):
        counts[cluster.stream] = counts.get(cluster.stream, 0) + 1
    return counts


@dataclass(frozen=True)
class Decision:
    run: bool
    pain_points: list[PainPoint]  # empty in a news-only run
    reason: str


def decide(session: Session, settings: Settings, pain_points: list[PainPoint], last: dict[str, date],
           today: date) -> Decision:
    """Whether today's scheduled research runs, and on what. last: the day each stream was last really searched."""
    if settings.research_mode != AS_NEEDED:
        return Decision(True, pick_pain_points(pain_points, last, settings.research_pain_points_per_day), "daily")
    stock = stock_by_stream(session, today)
    total = sum(stock.values())
    newest = max(last.values(), default=None)
    gap = (today - newest).days if newest else None
    news = [last.get(s) for s in EXTRA_STREAMS]
    news_age = None if None in news else (today - min(news)).days
    in_stock = f"{total} unused {'theme' if total == 1 else 'themes'} in stock"

    if gap is None or total < settings.research_stock_min_themes or gap >= settings.research_max_gap_days:
        why = ("nothing researched yet" if gap is None else
               f"{in_stock}, fewer than {settings.research_stock_min_themes}" if total < settings.research_stock_min_themes
               else f"{gap} days since the last research")
        ordered = pick_pain_points(pain_points, last, len(pain_points))
        low = [pp for pp in ordered if stock.get(pp.id, 0) < LOW_PER_PAIN_POINT
               and (pp.id not in last or (today - last[pp.id]).days >= REST_DAYS)]
        if low:
            return Decision(True, low, f"{why}; researching what ran low")
        if gap is None or gap >= settings.research_max_gap_days:
            return Decision(True, pick_pain_points(pain_points, last, settings.research_pain_points_per_day),
                            f"{why}; the usual rotation")
        if news_age is None or news_age >= settings.research_news_max_age_days:
            return Decision(True, [], f"{why}, but every pain point that ran low was researched in the last "
                                      f"{REST_DAYS} days; news and competitors only")
        return Decision(False, [], f"{why}, but every pain point that ran low was researched in the last "
                                   f"{REST_DAYS} days")

    if news_age is None or news_age >= settings.research_news_max_age_days:
        age = "never researched" if news_age is None else f"{news_age} days old"
        return Decision(True, [], f"{in_stock}; news and competitor findings are {age}, so those only")

    days = total // IDEAS_PER_DAY
    return Decision(False, [], f"{in_stock}, enough for about {days} {'day' if days == 1 else 'days'}; "
                               f"last research {gap} {'day' if gap == 1 else 'days'} ago")
