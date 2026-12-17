"""Tests for the findings of the independent Phase 1 review. Each one fails on the code as reviewed."""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from engine import jobs, state
from engine.models import DONE, STOPPED, Evidence, ResearchPlan, ResearchRun, UsageEntry
from engine.research import gather as gather_mod
from engine.research.report import report
from engine.research.run import MAX_JUDGE_ITEMS, NOT_JUDGED, run_research
from engine.schedule import run_due
from tests import fake_claude as fc
from tests.test_research import TODAY, _day_client, _gather


@pytest.fixture
def research_services(services):
    services.settings.research_options = ("A",)
    return services


def _judge_calls(client):
    return [c for c in client.calls if "tools" not in c and "themes" in c["output_config"]["format"]["schema"]["properties"]]


# ---------------------------------------------------------------- 1 and 11: the ceiling covers the judge


def test_the_judge_never_runs_past_the_ceiling(research_services, session):
    research_services.settings.research_run_max_usd = Decimal("0.02")
    client = _day_client()
    run_research(research_services, client=client, today=TODAY)
    run = session.scalar(select(ResearchRun))
    assert run.status == STOPPED and _judge_calls(client) == []
    biggest_call = max(Decimal(c) for c in session.scalars(select(UsageEntry.cost_usd).where(UsageEntry.step.like("%.A"))))
    assert Decimal(run.cost_usd) <= Decimal("0.02") + biggest_call  # at most one call crosses it
    assert session.scalar(select(func.count()).select_from(Evidence).where(Evidence.judge_reason.like("%ceiling%"))) > 0


def test_a_ceiling_hit_inside_the_last_stream_reports_stopped(research_services, session):
    research_services.settings.research_run_max_usd = Decimal("0.1")  # gathering share 0.07: crossed in the 4th stream
    run_research(research_services, client=_day_client(), today=TODAY)
    run = session.scalar(select(ResearchRun))
    assert run.status == STOPPED and "competitor: the run's cost ceiling was reached" in run.detail


# ---------------------------------------------------------------- 2: one ceiling per option per day


def test_the_daily_ceiling_is_shared_by_manual_and_scheduled_runs(research_services, session):
    research_services.settings.research_run_max_usd = Decimal("0.03")
    run_research(research_services, client=_day_client(), today=TODAY)  # research-now
    assert run_research(research_services, client=_day_client(), today=TODAY).startswith("Already researched today")
    again = _day_client()
    summary = run_research(research_services, client=again, today=TODAY, again=True)
    assert "ceiling for option A was already used" in summary
    assert [c for c in again.calls if "tools" in c] == []  # no gathering paid for twice


# ---------------------------------------------------------------- 3: the pause switch


def test_research_does_not_run_while_paused(research_services, session):
    state.set_paused(session, True, by="test")
    client = _day_client()
    assert "paused" in run_research(research_services, client=client, today=TODAY)
    assert client.calls == []


# ---------------------------------------------------------------- 4: searches capped per conversation


def test_searches_are_capped_per_conversation_not_per_request(services):
    client = fc.FakeClient(gather=lambda kw: fc.message([fc.search_results("https://a.example/x")], stop="pause_turn", searches=3))
    result = _gather(services, client)
    assert len(client.calls) == 3  # 3, 6, 9 searches: the third request crossed 8, so no fourth
    assert result.stopped == "the 8-search limit was reached"


def test_the_tool_list_never_changes_within_a_conversation(services):
    # Live failure, 14 Dec 2026: the search allowance counted down per request, and the API refused
    # every second turn because the earlier thinking was bound to the first turn's tool list.
    client = fc.FakeClient(gather=lambda kw: fc.message([fc.search_results("https://a.example/x")], stop="pause_turn", searches=2))
    _gather(services, client)
    assert len(client.calls) == 4
    assert all(c["tools"] == client.calls[0]["tools"] for c in client.calls)
    search = next(t for t in client.calls[0]["tools"] if t.get("name") == "web_search")
    assert search["max_uses"] == gather_mod.SEARCHES_PER_REQUEST


# ---------------------------------------------------------------- 5: the A vs B comparison stays fair


def test_pages_kept_by_one_option_do_not_count_against_the_other(research_services, session):
    run_research(research_services, client=_day_client(), today=TODAY)  # option A keeps the news and competitor pages
    research_services.settings.research_options = ("B",)
    run_research(research_services, client=_day_client(), today=TODAY + timedelta(days=1))  # B finds the same pages
    b_run = session.scalar(select(ResearchRun).where(ResearchRun.option == "B"))
    assert "already used" not in b_run.detail and b_run.items_kept == 8


# ---------------------------------------------------------------- 6: dates and quotes


URL = "https://reddit.com/r/MedSpa/{}"


def test_unreadable_and_old_dates_are_refused(services):
    urls = [URL.format(n) for n in range(1, 7)]
    ages = {urls[2]: "March 3, 2021", urls[3]: "3 days ago", urls[4]: "2 years ago", urls[5]: "December 12, 2026"}
    recorded = [
        fc.item(urls[0], published="March 3, 2021"),  # not ISO: refused, not kept as undated
        fc.item(urls[1], published="3 years ago"),
        fc.item(urls[2], published="unknown"),  # the search result says 2021
        fc.item(urls[3], published="unknown"),  # the search result says 3 days ago: that date is used
        fc.item(urls[4], published="2026-12-14"),  # claims recent, the search result says two years old
        fc.item(urls[5], published="unknown"),
    ]
    client = fc.FakeClient(gather=[
        fc.message([fc.search_results(*urls, page_ages=ages), fc.record("t1", recorded)], stop="tool_use"),
        fc.message([fc.text("Done.")]),
    ])
    result = _gather(services, client)
    kept = {i["url"]: i["published_on"] for i in result.items}
    assert kept == {urls[3]: TODAY - timedelta(days=3), urls[5]: TODAY - timedelta(days=3)}
    assert result.rejected == {"unreadable date": 2, "older than 30 days": 2}


def test_quotes_are_checked_against_fetched_pages(services):
    page = "Honestly, we miss SO many calls while I'm with a client!  It's killing our bookings."
    good, ellipsis, wrong, unfetched = (URL.format(n) for n in ("good", "ellipsis", "wrong", "unfetched"))
    recorded = [
        fc.item(good, quote="we miss so many calls while I'm with a client"),
        fc.item(ellipsis, quote="Honestly, we miss so many calls... It's killing our bookings."),
        fc.item(wrong, quote="We lose ten thousand dollars a month to voicemail."),  # not on the page
        fc.item(unfetched, quote="Phones ring nonstop during treatments."),  # only in search results: cannot be checked
    ]
    client = fc.FakeClient(gather=[
        fc.message([fc.search_results(unfetched), fc.fetch_result(good, page), fc.fetch_result(ellipsis, page),
                    fc.fetch_result(wrong, page), fc.record("t1", recorded)], stop="tool_use"),
        fc.message([fc.text("Done.")]),
    ])
    result = _gather(services, client)
    verified = {i["url"]: i["quote_verified"] for i in result.items}
    assert verified == {good: True, ellipsis: True, unfetched: False}
    assert result.rejected == {"quote not on the fetched page": 1}


# ---------------------------------------------------------------- 7: usernames in every field


def test_usernames_are_scrubbed_from_every_text_field(services):
    url = URL.format(1)
    recorded = [fc.item(url, title="Posted by u/jane_injector", why_relevant="U/Jane_Injector says calls are missed",
                        quote="see reddit.com/user/jane_injector for the whole story about missed calls")]
    client = fc.FakeClient(gather=[fc.message([fc.search_results(url), fc.record("t1", recorded)], stop="tool_use"),
                                   fc.message([fc.text("Done.")])])
    item = _gather(services, client).items[0]
    for field_name in ("title", "why_relevant", "quote"):
        assert "jane" not in item[field_name].lower() and "[user]" in item[field_name]


# ---------------------------------------------------------------- 8: nothing paid for is thrown away


def test_evidence_recorded_before_an_error_is_kept(services):
    urls = [URL.format(1), URL.format(2)]

    def respond(kwargs):
        if len(kwargs["messages"]) == 1:
            return fc.message([fc.search_results(*urls), fc.record("t1", [fc.item(u) for u in urls])], stop="tool_use")
        raise RuntimeError("API overloaded")

    result = _gather(services, fc.FakeClient(gather=respond))
    assert len(result.items) == 2 and isinstance(result.error, RuntimeError)


def test_one_stream_failing_does_not_stop_the_option(research_services, session):
    working = fc.gather_two_posts_per_stream()

    def gather(kwargs):
        if "[competitor]" in kwargs["messages"][0]["content"]:
            raise RuntimeError("search unavailable")
        return working(kwargs)

    run_research(research_services, client=_day_client(gather=gather), today=TODAY)
    run = session.scalar(select(ResearchRun))
    assert run.status == DONE and run.items_kept == 6 and "competitor failed" in run.detail


# ---------------------------------------------------------------- 9 and 10: the judge's size


def test_a_cut_off_judge_is_retried_on_half_the_items(research_services, session):
    answers = []

    def judge(kwargs):
        answers.append(kwargs)
        if len(answers) == 1:
            return fc.message([fc.text("{")], stop="max_tokens", model="claude-opus-5-5")
        return fc.judge_keep_all(kwargs)

    run_research(research_services, client=fc.FakeClient(plan=fc.plan_for_all_streams, judge=judge,
                                                          gather=fc.gather_two_posts_per_stream()), today=TODAY)
    run = session.scalar(select(ResearchRun))
    assert run.status == DONE and run.items_kept == 4 and len(answers) == 2
    assert session.scalar(select(func.count()).select_from(Evidence).where(Evidence.judge_reason == NOT_JUDGED)) == 4


def test_items_over_the_judging_limit_are_saved_not_dropped(research_services, session):
    def gather(kwargs):
        if len(kwargs["messages"]) > 1:
            return fc.message([fc.text("Done.")])
        stream = fc.stream_of(kwargs["messages"][0]["content"])
        urls = [f"https://reddit.com/r/MedSpa/{stream}-{n}" for n in range(20)]
        return fc.message([fc.search_results(*urls), fc.record("t1", [fc.item(u, stream=stream) for u in urls])], stop="tool_use")

    run_research(research_services, client=_day_client(gather=gather), today=TODAY)
    run = session.scalar(select(ResearchRun))
    saved = session.scalar(select(func.count()).select_from(Evidence))
    assert run.items_found == 80 and saved == 80 and run.items_kept == MAX_JUDGE_ITEMS


# ---------------------------------------------------------------- 12 and 13: rotation and the report


def test_a_day_that_failed_does_not_advance_rotation(research_services, session):
    def broken(kwargs):
        raise RuntimeError("down")

    with pytest.raises(RuntimeError):
        run_research(research_services, client=_day_client(gather=broken), today=TODAY)
    run_research(research_services, client=_day_client(), today=TODAY + timedelta(days=1))
    plans = session.scalars(select(ResearchPlan).order_by(ResearchPlan.id)).all()
    assert plans[1].streams.startswith("PP-01,PP-02")  # the failed day's pain points come round again


def test_the_report_counts_days_not_runs(research_services, session):
    research_services.settings.research_run_max_usd = Decimal("10")
    run_research(research_services, client=_day_client(), today=TODAY)
    run_research(research_services, client=_day_client("again-"), today=TODAY, again=True)
    days_line = next(line for line in report(session, 1, TODAY).splitlines() if line.startswith("Days run"))
    assert days_line.split()[-1] == "1"


# ---------------------------------------------------------------- the research slot through the scheduler


def test_the_research_slot_runs_in_its_window(research_services, session, monkeypatch):
    client = _day_client()
    monkeypatch.setattr("anthropic.Anthropic", lambda **kwargs: client)
    six_oh_five_central = datetime(2026, 12, 15, 12, 5, tzinfo=timezone.utc)
    runs = run_due(research_services, jobs.SLOTS, jobs.JOBS, now=six_oh_five_central)
    assert [(r.job, r.status) for r in runs] == [("research", DONE)]
    plan = session.scalar(select(ResearchPlan))
    assert plan.job_run_id is not None and plan.run_date == TODAY
    assert json.loads(plan.queries)


def test_search_and_fetch_limits_are_what_the_docstring_says():
    assert gather_mod.MAX_SEARCHES == 8 and gather_mod.MAX_TURNS == 8 and gather_mod.MAX_URL == 1000


def test_a_url_too_long_in_bytes_is_refused(services):
    long_url = "https://reddit.com/r/MedSpa/" + chr(0x00E9) * 600  # 600 characters, 1,200 bytes
    client = fc.FakeClient(gather=[fc.message([fc.search_results(long_url), fc.record("t1", [fc.item(long_url)])], stop="tool_use"),
                                   fc.message([fc.text("Done.")])])
    assert _gather(services, client).rejected == {"bad URL": 1}
