"""Tests for the third review's findings (full-code review of the pushed branch).
Each one fails on commit 7d452ea."""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import func, select

from engine.compliance import check_text, passes
from engine.models import FAILED, RUNNING, STOPPED, Evidence, ResearchPlan, ResearchRun, UsageEntry, utcnow
from engine.research import run as run_mod
from engine.research.gather import parse_page_age
from engine.research.run import run_research
from tests import fake_claude as fc
from tests.test_research import TODAY, _day_client, _gather

URL = "https://reddit.com/r/MedSpa/{}"


@pytest.fixture
def research_services(services):
    services.settings.research_options = ("A",)
    return services


def _gather_calls(client):
    return [c for c in client.calls if "tools" in c]


# ---------------------------------------------------------------- 1: invented fragments in quotes


def test_an_invented_fragment_between_real_ones_is_caught(services):
    page = "Honestly, we miss so many calls while I'm with a client. It's killing our front desk."
    invented, real = URL.format("invented"), URL.format("real")
    recorded = [
        fc.item(invented, quote="we miss so many calls while I'm with a client... we lost $40k..."),
        fc.item(real, quote="we miss so many calls while I'm with a client... killing our front desk"),
    ]
    client = fc.FakeClient(gather=[
        fc.message([fc.fetch_result(invented, page), fc.fetch_result(real, page), fc.record("t1", recorded)], stop="tool_use"),
        fc.message([fc.text("Done.")]),
    ])
    result = _gather(services, client)
    assert [(i["url"], i["quote_verified"]) for i in result.items] == [(real, True)]
    assert result.rejected == {"quote not on the fetched page": 1}


# ---------------------------------------------------------------- 2: the day's ceiling survives a crash and an overlap


def _crash_the_last_run(session, minutes_ago):
    run = session.scalar(select(ResearchRun).order_by(ResearchRun.id.desc()))
    run.status, run.cost_usd, run.finished_at = RUNNING, Decimal(0), None
    run.started_at = utcnow() - timedelta(minutes=minutes_ago)
    session.commit()
    return run.id


def test_a_crashed_run_still_counts_against_the_days_ceiling(research_services, session):
    research_services.settings.research_run_max_usd = Decimal("0.03")
    run_research(research_services, client=_day_client(), today=TODAY)
    crashed = _crash_the_last_run(session, minutes_ago=240)  # looks like a kill mid-run, hours ago
    again = _day_client()
    summary = run_research(research_services, client=again, today=TODAY, again=True)
    assert "ceiling for option A was already used" in summary and _gather_calls(again) == []
    closed = session.get(ResearchRun, crashed)
    assert closed.status == FAILED and Decimal(closed.cost_usd) > 0 and "Interrupted" in closed.detail


def test_a_run_still_in_progress_is_not_doubled(research_services, session):
    run_research(research_services, client=_day_client(), today=TODAY)
    _crash_the_last_run(session, minutes_ago=5)  # still going, as far as anyone can tell
    again = _day_client()
    summary = run_research(research_services, client=again, today=TODAY, again=True)
    assert "another run of it is in progress" in summary and _gather_calls(again) == []


def test_usage_entries_carry_their_research_run(research_services, session):
    run_research(research_services, client=_day_client(), today=TODAY)
    run_id = session.scalar(select(ResearchRun.id))
    tagged = session.scalar(select(func.count()).select_from(UsageEntry).where(UsageEntry.research_run_id == run_id))
    assert tagged == 9  # 8 gather requests and the judge; the shared plan call belongs to no option


# ---------------------------------------------------------------- 3: the judge retry respects the ceiling


def test_the_judge_retry_does_not_run_past_the_ceiling(research_services, session):
    research_services.settings.research_run_max_usd = Decimal("1")
    judge_calls = []

    def judge(kwargs):
        judge_calls.append(kwargs)
        return fc.message([fc.text("{")], stop="max_tokens", model="claude-opus-5-5", input_tokens=300_000)  # $1.20

    run_research(research_services, client=fc.FakeClient(plan=fc.plan_for_all_streams, judge=judge,
                                                          gather=fc.gather_two_posts_per_stream()), today=TODAY)
    run = session.scalar(select(ResearchRun))
    assert len(judge_calls) == 1 and run.status == STOPPED
    assert session.scalar(select(func.count()).select_from(Evidence).where(Evidence.judge_reason.like("%ceiling%"))) == 8


# ---------------------------------------------------------------- 4: a failure while saving never leaves a run unfinished


def test_huge_counts_are_dropped_not_crashing_the_save(services):
    url = URL.format(1)
    client = fc.FakeClient(gather=[fc.message([fc.search_results(url), fc.record("t1", [fc.item(url, upvotes=10**20, comments=7)])],
                                              stop="tool_use"), fc.message([fc.text("Done.")])])
    item = _gather(services, client).items[0]
    assert item["upvotes"] is None and item["comments"] == 7


def test_a_save_error_on_the_failure_path_still_finishes_the_run(research_services, session, monkeypatch):
    def judge(kwargs):
        raise RuntimeError("judge down")

    def broken_save(*args, **kwargs):
        raise RuntimeError("database refused the rows")

    monkeypatch.setattr(run_mod, "_save_items", broken_save)
    with pytest.raises(RuntimeError, match="judge down"):  # the only option failed, so the day fails, as designed
        run_research(research_services, client=fc.FakeClient(plan=fc.plan_for_all_streams, judge=judge,
                                                              gather=fc.gather_two_posts_per_stream()), today=TODAY)
    run = session.scalar(select(ResearchRun))
    assert run.status == FAILED and run.finished_at is not None and Decimal(run.cost_usd) > 0


# ---------------------------------------------------------------- 5 and 6: PDFs and page dates


def test_a_fetched_pdf_is_kept_unverified_not_refused(services):
    url = "https://trade.example/report.pdf"
    pdf = NS(type="document", source=NS(type="base64", media_type="application/pdf", data="JVBERi0xLjQK"))
    fetched = NS(type="web_fetch_tool_result", tool_use_id="s", content=NS(type="web_fetch_result", url=url, content=pdf))
    client = fc.FakeClient(gather=[fc.message([fetched, fc.record("t1", [fc.item(url, stream="industry-news", source_type="news")])],
                                              stop="tool_use"), fc.message([fc.text("Done.")])])
    result = _gather(services, client)
    assert [(i["url"], i["quote_verified"]) for i in result.items] == [(url, False)] and result.rejected == {}


@pytest.mark.parametrize(
    "page_age,expected",
    [
        ("2026-12-01T10:00:00Z", date(2026, 12, 1)),
        ("2026-12-01T10:00:00", date(2026, 12, 1)),
        ("a month ago", TODAY - timedelta(days=30)),
        ("an hour ago", TODAY),
        ("5 hours ago", TODAY),
        ("Sept 3, 2025", date(2025, 9, 3)),
        ("nonsense", None),
    ],
)
def test_more_page_age_shapes_are_read(page_age, expected):
    assert parse_page_age(page_age, TODAY) == expected


# ---------------------------------------------------------------- 7: rotation counts what was really searched


def test_a_stream_the_cap_stopped_before_its_search_comes_round_again(research_services, session):
    research_services.settings.monthly_spend_cap_usd = Decimal("0.025")  # the plan and one PP-01 request, then stop
    run_research(research_services, client=_day_client(), today=TODAY)
    first = session.scalar(select(ResearchRun))
    assert first.status == STOPPED and first.gathered_streams == "PP-01"
    research_services.settings.monthly_spend_cap_usd = Decimal("150")
    run_research(research_services, client=_day_client("day2-"), today=TODAY + timedelta(days=1))
    second = session.scalars(select(ResearchPlan).order_by(ResearchPlan.id)).all()[1]
    assert second.streams.startswith("PP-02,PP-04")  # PP-02 was never searched; PP-01 was


def test_a_failed_day_can_be_rerun_the_same_day(research_services, session):
    def broken(kwargs):
        raise RuntimeError("down")

    with pytest.raises(RuntimeError):
        run_research(research_services, client=_day_client(gather=broken), today=TODAY)
    assert "Already researched" not in run_research(research_services, client=_day_client(), today=TODAY)


# ---------------------------------------------------------------- 8: compliance, both directions


@pytest.mark.parametrize(
    "text,rule",
    [
        ("We guarantee nothing but results", "guaranteed"),
        ("Just 79 dollars a month instead of 99 dollars", "two-prices"),
        ("Just 3 spots remain", "places-left"),
        ("Only a few seats available", "places-left"),
        ("Artificial-intelligence front desk", "ai-word"),
        ("HIPAA-ready and secure", "hipaa"),
        ("Answered fast - every time", "em-dash"),
        ("Answered fast " + chr(0x2212) + " every time", "em-dash"),
        ("Calls" + chr(0x2013) + "answered", "em-dash"),
        ("Your new assistant books appointments", "books-appointments"),  # the product is the subject
        ("We book appointments for you", "books-appointments"),
    ],
)
def test_more_banned_copy_is_caught(text, rule):
    assert rule in {v.rule for v in check_text(text)}, check_text(text)


@pytest.mark.parametrize(
    "text",
    [
        "You confirm every appointment",
        "Then you confirm the booking in one tap",
        "Front desk staff can confirm bookings from their phone",
        "Owners who book consultations themselves",
        "Guarantees nothing it cannot do.",
        "3" + chr(0x2013) + "5 ideas a day",
        "- a list item\n- another item",
    ],
)
def test_the_customer_doing_it_is_fine(text):
    assert passes(text), check_text(text)


# ---------------------------------------------------------------- 9: profile pages


def test_a_reddit_profile_page_is_refused(services):
    profile = "https://www.reddit.com/user/jane_injector/comments/abc/missed_calls/"
    client = fc.FakeClient(gather=[fc.message([fc.search_results(profile), fc.record("t1", [fc.item(profile)])], stop="tool_use"),
                                   fc.message([fc.text("Done.")])])
    assert _gather(services, client).rejected == {"a person's profile page, not a post": 1}
