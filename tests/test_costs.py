from datetime import datetime, timezone
from decimal import Decimal

import pytest

from engine import costs
from engine.costs import STOP, WARN, SpendCapReached, Usage, cost_of
from engine.prices import UnknownModel

NOW = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)


def test_opus_cost():
    usage = Usage(input_tokens=1_000_000, output_tokens=100_000, cache_read_tokens=1_000_000)
    assert cost_of("claude-opus-5-5", usage) == Decimal("4") + Decimal("2") + Decimal("0.20")


def test_web_searches_cost_a_cent_each():
    assert cost_of("claude-opus-5-5", Usage(web_searches=30)) == Decimal("0.30")


def test_haiku_price_jumps_above_100k_prompt_tokens():
    small = cost_of("claude-haiku-5-5", Usage(input_tokens=100_000))
    large = cost_of("claude-haiku-5-5", Usage(input_tokens=100_001))
    assert small == Decimal("0.01")
    assert large > small * 4
    # Cache reads count towards the prompt size that picks the tier.
    assert cost_of("claude-haiku-5-5", Usage(input_tokens=1, cache_read_tokens=100_000)) > Decimal("0.005")


def test_an_unknown_model_is_refused_not_free():
    with pytest.raises(UnknownModel):
        cost_of("claude-mystery-9", Usage(input_tokens=10))


def test_the_month_is_us_central():
    # 03:00 UTC on 1 December is still 30 November in Houston.
    assert costs.month_key(datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)) == "2026-11"
    assert costs.month_key(datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)) == "2026-12"


def test_recording_and_month_to_date(session):
    costs.record_claude(session, step="research.gather", model="claude-opus-5-5", usage=Usage(input_tokens=1_000_000), now=NOW)
    costs.record_external(session, step="reel.broll", provider="higgsfield", model="kling", cost_usd=Decimal("0.84"), now=NOW)
    costs.record_claude(
        session, step="ideas", model="claude-opus-5-5", usage=Usage(input_tokens=1_000_000),
        now=datetime(2026, 11, 20, tzinfo=timezone.utc),
    )
    assert costs.month_to_date(session, "2026-12") == Decimal("4.84")
    assert costs.month_to_date(session, "2026-11") == Decimal("4")


def _spend(session, dollars: str):
    costs.record_external(session, step="test", provider="test", model="test", cost_usd=Decimal(dollars), now=NOW)


def test_budget_ok_then_one_warning_at_80_percent(services, session):
    _spend(session, "100")
    assert costs.check_budget(session, services.settings, services.mailer, NOW).status == costs.OK
    assert services.mailer.sent == []
    _spend(session, "20.01")  # 120.01 of 150
    assert costs.check_budget(session, services.settings, services.mailer, NOW).status == WARN
    assert costs.check_budget(session, services.settings, services.mailer, NOW).status == WARN
    assert len(services.mailer.sent) == 1  # once a month, not once a check
    email = services.mailer.sent[0]
    assert email.to == ["ops@example.test", "founder@example.test"]
    assert "80%" in email.subject


def test_budget_stops_at_the_cap_and_paid_work_is_refused(services, session):
    _spend(session, "150")
    with pytest.raises(SpendCapReached):
        costs.ensure_budget(session, services.settings, services.mailer, NOW)
    with pytest.raises(SpendCapReached):
        costs.ensure_budget(session, services.settings, services.mailer, NOW)
    assert [e.subject for e in services.mailer.sent] == ["Content engine paused: the $150 monthly cap is reached"]


def test_a_mail_outage_does_not_block_paid_work_under_the_cap(services, session):
    """The 80% warning email failing used to raise and stop all paid work."""
    services.mailer.fail = True
    _spend(session, "130")
    assert costs.ensure_budget(session, services.settings, services.mailer, NOW).status == WARN
    services.mailer.fail = False
    from engine import notices

    assert notices.send_pending(session, services.mailer) == 1  # the warning still arrives


def test_a_cap_with_cents_is_shown_with_cents(services, session):
    services.settings.monthly_spend_cap_usd = Decimal("99.50")
    _spend(session, "99.50")
    with pytest.raises(SpendCapReached, match=r"\$99\.50 spent of \$99\.50"):
        costs.ensure_budget(session, services.settings, services.mailer, NOW)
    assert services.mailer.sent[0].subject == "Content engine paused: the $99.50 monthly cap is reached"
    assert costs.usd(Decimal("150")) == "$150"


def test_no_cap_means_no_paid_work(services, session):
    services.settings.monthly_spend_cap_usd = None
    budget = costs.check_budget(session, services.settings, services.mailer, NOW)
    assert budget.status == STOP
    with pytest.raises(SpendCapReached, match="not set"):
        costs.ensure_budget(session, services.settings, services.mailer, NOW)


def test_a_new_month_starts_fresh(services, session):
    _spend(session, "150")
    january = datetime(2027, 1, 5, 18, 0, tzinfo=timezone.utc)
    assert costs.ensure_budget(session, services.settings, services.mailer, january).status == costs.OK
