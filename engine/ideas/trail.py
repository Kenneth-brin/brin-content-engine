"""The evidence trail shown with each idea (PLAN.md, Topic 3): a one-line summary
and the sources, built in code from the research's own saved evidence, never
from what the model writes, so an idea can only cite what research found.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date

from ..models import Evidence

MAX_SOURCES = 5
MAX_QUOTE = 220

_KIND = {
    "reddit": ("post", "posts"), "forum": ("post", "posts"), "social": ("post", "posts"),
    "review_site": ("review", "reviews"), "news": ("article", "articles"), "blog": ("article", "articles"),
    "youtube": ("video", "videos"),
}


def age_phrase(newest: date | None, today: date) -> str:
    """How old the newest evidence is on the day the idea is shown (never stored, so a reused idea
    cannot claim the freshness it had when it was first made)."""
    if newest is None:
        return "Undated."
    days = (today - newest).days
    return "Newest today." if days <= 0 else "Newest yesterday." if days == 1 else f"Newest {days} days ago."


def build_trail(evidence: list[Evidence], today: date) -> tuple[str, str, date | None]:
    """(summary without the age, sources as JSON, newest date). Verified quotes and newer posts come first."""
    if not evidence:
        return "Evergreen: a knowledge base content angle, not backed by fresh research.", "[]", None
    groups = Counter((e.source_type, e.site) for e in evidence)
    phrases = []
    for (kind, site), n in groups.most_common(3):
        one, many = _KIND.get(kind, ("source", "sources"))
        phrases.append(f"{n} {one if n == 1 else many} on {site}")
    if len(groups) > 3:
        phrases.append(f"{sum(groups.values()) - sum(n for _, n in groups.most_common(3))} more")
    newest = max((e.published_on for e in evidence if e.published_on), default=None)
    summary = "Derived from " + ", ".join(phrases[:-1]) + (" and " if len(phrases) > 1 else "") + phrases[-1] + "."
    ordered = sorted(evidence, key=lambda e: (not e.quote_verified, -(e.published_on or date.min).toordinal()))
    sources = [
        {
            "url": e.url, "site": e.site, "published": e.published_on.isoformat() if e.published_on else None,
            "quote": e.quote if len(e.quote) <= MAX_QUOTE else e.quote[: MAX_QUOTE - 3].rstrip() + "...",
            "verified": bool(e.quote_verified),
        }
        for e in ordered[:MAX_SOURCES]
    ]
    return summary, json.dumps(sources, ensure_ascii=False), newest
