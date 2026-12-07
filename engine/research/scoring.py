"""Scoring a theme (PLAN.md, Topic 2, step 4).

score = 0.25 recency + 0.20 volume + 0.15 engagement + 0.25 product fit + 0.15 novelty,
each part from 0 to 1, so the score is from 0 to 1.

  recency     newest post: within 7 days 1.0, 14 days 0.7, 30 days 0.4, undated 0.3
  volume      posts in the theme, 5 or more counts as full
  engagement  upvotes plus comments across the theme, on a log scale (1,000 is full)
  product fit the judge's average fit (0 to 5) for the theme's posts
  novelty     1.0 unless the judge found a similar theme in the last 30 days (0.3)

A theme is "fresh" when at least one post is dated within the last 30 days;
ideas from themes that are not fresh are labelled evergreen in Phase 2.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

WEIGHTS = {"recency": 0.25, "volume": 0.20, "engagement": 0.15, "fit": 0.25, "novelty": 0.15}
FRESH_DAYS = 30


@dataclass(frozen=True)
class Post:
    published_on: date | None
    upvotes: int | None
    comments: int | None
    product_fit: int | None


@dataclass(frozen=True)
class ThemeScore:
    score: Decimal
    newest_on: date | None
    fresh: bool


def _recency(newest: date | None, today: date) -> float:
    if newest is None:
        return 0.3
    age = (today - newest).days
    if age <= 7:
        return 1.0
    if age <= 14:
        return 0.7
    if age <= 30:
        return 0.4
    return 0.0


def score_theme(posts: list[Post], similar_to_recent: bool, today: date) -> ThemeScore:
    dated = [p.published_on for p in posts if p.published_on is not None]
    newest = max(dated) if dated else None
    engagement = sum((p.upvotes or 0) + (p.comments or 0) for p in posts)
    fits = [p.product_fit for p in posts if p.product_fit is not None]
    parts = {
        "recency": _recency(newest, today),
        "volume": min(len(posts) / 5, 1.0),
        "engagement": min(math.log10(1 + engagement) / 3, 1.0),
        "fit": (sum(fits) / len(fits) / 5) if fits else 0.0,
        "novelty": 0.3 if similar_to_recent else 1.0,
    }
    total = sum(WEIGHTS[name] * value for name, value in parts.items())
    fresh = newest is not None and (today - newest).days <= FRESH_DAYS
    return ThemeScore(Decimal(str(round(total, 4))), newest, fresh)
