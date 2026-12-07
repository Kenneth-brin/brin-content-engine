"""Prices used to work out what each call cost.

Checked 2026-12-07 on https://platform.claude.com/docs/en/about-claude/pricing
(US dollars per million tokens). Update this file when prices change; the
cost log is only as right as this table.

A model missing here is refused rather than logged as free, so a new model
cannot slip past the spend cap.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

MILLION = Decimal(1_000_000)

# Claude's web search tool: $10 per 1,000 searches, on top of the tokens its results add.
# Web fetch has no fee beyond tokens. The code execution behind web search's
# dynamic filtering is free whenever web search or web fetch is in the request
# (code execution tool docs, checked 2026-12-07), so nothing else needs logging.
WEB_SEARCH_USD = Decimal("0.01")


@dataclass(frozen=True)
class TokenPrices:
    input: Decimal
    output: Decimal
    cache_read: Decimal
    cache_write_5m: Decimal
    cache_write_1h: Decimal


def _p(inp: str, out: str, read: str, w5: str, w1h: str) -> TokenPrices:
    return TokenPrices(Decimal(inp), Decimal(out), Decimal(read), Decimal(w5), Decimal(w1h))


# Opus 5.5 and Haiku 5.5 figures are from the pricing page. Sonnet 5.5 input,
# output and cache read are from the pricing page; its cache writes follow the
# same rule as the others (1.25x input for 5 minutes, 2x for 1 hour). Verify
# before relying on Sonnet cache-write costs.
CLAUDE = {
    "claude-opus-5-5": _p("4", "20", "0.20", "5", "8"),
    "claude-sonnet-5-5": _p("2", "10", "0.10", "2.50", "4"),
}

# Haiku 5.5 costs 5x more for prompts over 100,000 tokens. Above-tier cache
# writes follow the same 1.25x / 2x rule.
HAIKU = "claude-haiku-5-5"
HAIKU_TIER_LIMIT = 100_000
HAIKU_SMALL = _p("0.10", "0.50", "0.01", "0.125", "0.20")
HAIKU_LARGE = _p("0.50", "2.50", "0.05", "0.625", "1.00")


class UnknownModel(ValueError):
    """A model with no price in this file."""


def token_prices(model: str, prompt_tokens: int) -> TokenPrices:
    """Prices for one request. prompt_tokens is every input token the request
    sent (fresh, cache read and cache write), which picks Haiku's tier."""
    if model == HAIKU:
        return HAIKU_LARGE if prompt_tokens > HAIKU_TIER_LIMIT else HAIKU_SMALL
    try:
        return CLAUDE[model]
    except KeyError:
        raise UnknownModel(f"No price for model {model!r}. Add it to engine/prices.py.") from None
