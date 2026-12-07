"""Which pain points to research today (PLAN.md, Topic 2, step 1).

Least recently researched first, so no pain point takes over; never-researched
ones first of all; ties go to higher severity, then to the lower PP number.
Industry news and competitor reviews are researched every day as their own
streams (Topic 2 decisions).
"""

from __future__ import annotations

from datetime import date

from ..knowledge import PainPoint

INDUSTRY_NEWS = "industry-news"
COMPETITOR = "competitor"
EXTRA_STREAMS = (INDUSTRY_NEWS, COMPETITOR)

_SEVERITY = {"high": 0, "medium": 1, "low": 2}


def pick_pain_points(pain_points: list[PainPoint], last_researched: dict[str, date], count: int) -> list[PainPoint]:
    def order(pp: PainPoint):
        last = last_researched.get(pp.id)
        return (last is not None, last or date.min, _SEVERITY.get(pp.severity, 3), pp.id)

    return sorted(pain_points, key=order)[:count]
