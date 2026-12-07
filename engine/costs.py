"""The cost log and the monthly spend cap.

Every paid call is recorded with what it cost. Before a paid step runs, the
job asks ensure_budget(): at 80% of the cap Kenneth and the founder get one
warning a month; at 100% paid work stops until the month changes or the cap
is raised (PLAN.md, Topic 7).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import notices
from .config import CENTRAL, Settings
from .mailer import Mailer
from .models import UsageEntry, utcnow
from .prices import MILLION, WEB_SEARCH_USD, token_prices

WARN_FRACTION = Decimal("0.8")


def usd(amount: Decimal) -> str:
    """$150 for whole dollars, $99.50 otherwise."""
    amount = Decimal(amount)
    return f"${amount:.0f}" if amount == amount.to_integral_value() else f"${amount:.2f}"


@dataclass(frozen=True)
class Usage:
    """Token counts as the Claude API reports them in response.usage."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_5m_tokens: int = 0
    cache_write_1h_tokens: int = 0
    web_searches: int = 0


def cost_of(model: str, usage: Usage) -> Decimal:
    prompt = usage.input_tokens + usage.cache_read_tokens + usage.cache_write_5m_tokens + usage.cache_write_1h_tokens
    p = token_prices(model, prompt)
    tokens = (
        usage.input_tokens * p.input
        + usage.output_tokens * p.output
        + usage.cache_read_tokens * p.cache_read
        + usage.cache_write_5m_tokens * p.cache_write_5m
        + usage.cache_write_1h_tokens * p.cache_write_1h
    ) / MILLION
    return tokens + usage.web_searches * WEB_SEARCH_USD


def month_key(now: datetime) -> str:
    return now.astimezone(CENTRAL).strftime("%Y-%m")


def record_claude(
    session: Session,
    *,
    step: str,
    model: str,
    usage: Usage,
    run_id: int | None = None,
    research_run_id: int | None = None,
    now: datetime | None = None,
) -> UsageEntry:
    now = now or utcnow()
    entry = UsageEntry(
        run_id=run_id,
        research_run_id=research_run_id,
        step=step,
        provider="anthropic",
        model=model,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        cache_write_5m_tokens=usage.cache_write_5m_tokens,
        cache_write_1h_tokens=usage.cache_write_1h_tokens,
        web_searches=usage.web_searches,
        cost_usd=cost_of(model, usage),
        month=month_key(now),
        created_at=now,
    )
    session.add(entry)
    session.commit()
    return entry


def record_external(
    session: Session,
    *,
    step: str,
    provider: str,
    model: str,
    cost_usd: Decimal,
    run_id: int | None = None,
    now: datetime | None = None,
) -> UsageEntry:
    """A paid call priced by someone else (Higgsfield video, a voiceover, ...)."""
    now = now or utcnow()
    entry = UsageEntry(
        run_id=run_id, step=step, provider=provider, model=model, cost_usd=Decimal(cost_usd),
        month=month_key(now), created_at=now,
    )
    session.add(entry)
    session.commit()
    return entry


def month_to_date(session: Session, month: str) -> Decimal:
    total = session.scalar(select(func.coalesce(func.sum(UsageEntry.cost_usd), 0)).where(UsageEntry.month == month))
    return Decimal(total or 0)


class SpendCapReached(RuntimeError):
    """Paid work is stopped for the month."""


OK, WARN, STOP = "ok", "warn", "stop"


@dataclass(frozen=True)
class Budget:
    status: str
    spent: Decimal
    cap: Decimal | None
    month: str


def check_budget(session: Session, settings: Settings, mailer: Mailer, now: datetime | None = None) -> Budget:
    """Where this month stands, sending the 80% or 100% email the first time it is crossed."""
    now = now or utcnow()
    month = month_key(now)
    spent = month_to_date(session, month)
    cap = settings.monthly_spend_cap_usd
    if cap is None:
        # No cap set means no paid work: safe by default.
        return Budget(STOP, spent, None, month)
    recipients = settings.alert_recipients
    if spent >= cap:
        notices.notify_once(
            session, mailer, key=f"spend-cap-reached:{month}", recipients=recipients,
            subject=f"Content engine paused: the {usd(cap)} monthly cap is reached",
            text=(
                f"The content engine has spent ${spent:.2f} this month ({month}), which reaches the "
                f"{usd(cap)} cap.\n\nResearch and production are stopped until the month changes or "
                "the cap (MONTHLY_SPEND_CAP_USD) is raised. Nothing else needs doing."
            ),
        )
        return Budget(STOP, spent, cap, month)
    if spent >= cap * WARN_FRACTION:
        notices.notify_once(
            session, mailer, key=f"spend-cap-warning:{month}", recipients=recipients,
            subject=f"Content engine at {spent / cap:.0%} of its monthly cap",
            text=(
                f"The content engine has spent ${spent:.2f} of its {usd(cap)} cap this month ({month}).\n\n"
                "It keeps running. If it reaches the cap, research and production stop until the month changes."
            ),
        )
        return Budget(WARN, spent, cap, month)
    return Budget(OK, spent, cap, month)


def ensure_budget(session: Session, settings: Settings, mailer: Mailer, now: datetime | None = None) -> Budget:
    """Call before any paid step. Raises SpendCapReached when paid work must stop."""
    budget = check_budget(session, settings, mailer, now)
    if budget.status == STOP:
        reason = "MONTHLY_SPEND_CAP_USD is not set" if budget.cap is None else f"${budget.spent:.2f} spent of {usd(budget.cap)}"
        raise SpendCapReached(f"Paid work is stopped for {budget.month}: {reason}.")
    return budget
