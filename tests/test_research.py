"""Phase 1, the researcher. Every Claude call is the scripted FakeClient: no network, no cost."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from engine import costs
from engine.config import DEFAULT_KNOWLEDGE_BASE, Settings, SettingsError
from engine.costs import SpendCapReached, Usage
from engine.knowledge import load_knowledge_base
from engine.llm import Claude, Refused, Truncated
from engine.models import DONE, FAILED, STOPPED, Evidence, EvidenceCluster, ResearchPlan, ResearchRun, UsageEntry
from engine.prices import UnknownModel
from engine.research import gather as gather_mod
from engine.research.gather import gather, normalise_url
from engine.research.prompts import record_tool
from engine.research.report import report
from engine.research.rotation import pick_pain_points
from engine.research.run import run_research
from engine.research.scoring import Post, score_theme
from tests import fake_claude as fc

TODAY = date(2026, 12, 15)
STREAMS = ["PP-01", "PP-02", "industry-news", "competitor"]


@pytest.fixture
def research_services(services):
    services.settings.research_options = ("A", "B")
    return services


# ---------------------------------------------------------------- rotation and scoring


def test_rotation_never_researched_first_then_oldest_then_severity():
    kb = load_knowledge_base(DEFAULT_KNOWLEDGE_BASE)  # PP-01, 02, 04 high; 03, 05 medium
    last = {"PP-01": date(2026, 12, 14), "PP-02": date(2026, 12, 10), "PP-04": date(2026, 12, 12)}
    assert [pp.id for pp in pick_pain_points(kb.pain_points, last, 2)] == ["PP-03", "PP-05"]
    last.update({"PP-03": date(2026, 12, 13), "PP-05": date(2026, 12, 13)})
    assert [pp.id for pp in pick_pain_points(kb.pain_points, last, 2)] == ["PP-02", "PP-04"]
    everyone_today = {pp.id: TODAY for pp in kb.pain_points}
    assert [pp.id for pp in pick_pain_points(kb.pain_points, everyone_today, 2)] == ["PP-01", "PP-02"]  # high severity first


def test_scoring():
    fresh_strong = [Post(TODAY - timedelta(days=1), 500, 499, 5)] * 5
    top = score_theme(fresh_strong, similar_to_recent=False, today=TODAY)
    assert top.score == Decimal("1.0") and top.fresh and top.newest_on == TODAY - timedelta(days=1)
    stale = score_theme([Post(None, None, None, None)], similar_to_recent=True, today=TODAY)
    assert stale.score == Decimal(str(round(0.25 * 0.3 + 0.2 * 0.2 + 0.15 * 0.3, 4))) and not stale.fresh
    month_old = score_theme([Post(TODAY - timedelta(days=20), 0, 0, 3)], False, TODAY)
    assert month_old.fresh and month_old.score < top.score


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://www.reddit.com/r/MedSpa/abc/", "https://reddit.com/r/MedSpa/abc"),
        ("http://old.reddit.com/r/MedSpa/abc", "https://reddit.com/r/MedSpa/abc"),
        ("https://Forum.Example.com/t?id=5#reply", "https://forum.example.com/t?id=5"),
        ("ftp://example.com/x", None),
        ("not a url", None),
    ],
)
def test_normalise_url(raw, expected):
    assert normalise_url(raw) == expected


# ---------------------------------------------------------------- the gather loop


def _gather(services, client, over_budget=lambda: False):
    return gather(
        Claude(services, client), step="research.gather.A", model="claude-haiku-5-5", effort="medium", system="s",
        prompt="p", record_tool=record_tool(STREAMS), streams=set(STREAMS), today=TODAY, over_budget=over_budget,
    )


def test_only_urls_its_own_searches_returned_are_kept(services):
    """A source Claude did not actually see in a search or fetch is refused: no invented evidence."""
    real, fetched, invented = "https://reddit.com/r/MedSpa/real", "https://forum.example.com/t/9", "https://made-up.example/x"
    client = fc.FakeClient(gather=[
        fc.message([fc.search_results(real), fc.fetch_result(fetched),
                    fc.record("t1", [fc.item(real), fc.item(fetched, source_type="forum"), fc.item(invented)])], stop="tool_use"),
        fc.message([fc.text("Done.")]),
    ])
    result = _gather(services, client)
    assert [i["url"] for i in result.items] == [real, fetched]
    assert result.rejected == {"URL not in its search results": 1}


def test_items_are_checked_and_cleaned(services):
    url = "https://reddit.com/r/MedSpa/{}"
    recorded = [
        fc.item(url.format(1), quote="  We  miss\ncalls.  "),  # kept, whitespace tidied
        fc.item(url.format(1) + "/"),  # same page again
        fc.item(url.format(2), published="2026-10-01"),  # older than 30 days
        fc.item(url.format(3), published="2027-01-01"),  # future: kept, date dropped
        fc.item(url.format(4), quote="   "),  # no quote
        fc.item(url.format(5), stream="PP-99"),  # not today's stream
        fc.item(url.format(6), quote="x" * 900, upvotes=-3, comments=True),  # long quote cut, bad numbers dropped
        fc.item(url.format(7), published="unknown"),  # undated is fine
    ]
    seen = fc.search_results(*[url.format(n) for n in range(1, 8)])
    client = fc.FakeClient(gather=[fc.message([seen, fc.record("t1", recorded)], stop="tool_use"), fc.message([fc.text("ok")])])
    result = _gather(services, client)
    by_url = {i["url"]: i for i in result.items}
    assert list(by_url) == [url.format(n) for n in (1, 3, 6, 7)]
    assert by_url[url.format(1)]["quote"] == "We miss calls."
    assert by_url[url.format(3)]["published_on"] is None
    assert len(by_url[url.format(6)]["quote"]) == 500
    assert by_url[url.format(6)]["upvotes"] is None and by_url[url.format(6)]["comments"] is None
    assert by_url[url.format(7)]["published_on"] is None
    assert result.rejected == {"duplicate": 1, "older than 30 days": 1, "no quote": 1, "unknown stream": 1}


def test_pause_turn_resumes_with_the_same_container_and_no_extra_message(services):
    url = "https://reddit.com/r/MedSpa/a"
    client = fc.FakeClient(gather=[
        fc.message([fc.search_results(url)], stop="pause_turn", container="cntr_1"),
        fc.message([fc.record("t1", [fc.item(url)])], stop="tool_use"),  # no container this time: keep the old one
        fc.message([fc.text("Done.")]),
    ])
    result = _gather(services, client)
    assert len(result.items) == 1
    first, second, third = client.calls
    assert "container" not in first and second["container"] == "cntr_1" and third["container"] == "cntr_1"
    assert second["messages"][-1]["role"] == "assistant"  # resumed as is, no "continue" message
    assert third["messages"][-1]["role"] == "user" and third["messages"][-1]["content"][0]["tool_use_id"] == "t1"


def test_a_search_error_block_does_not_break_the_loop(services):
    client = fc.FakeClient(gather=[fc.message([fc.search_error(), fc.text("Nothing found.")])])
    assert _gather(services, client).items == []


def test_the_loop_stops_at_the_cost_ceiling(services):
    client = fc.FakeClient(gather=lambda kw: fc.message([fc.search_results("https://a.example/1")], stop="pause_turn"))
    calls = {"n": 0}

    def over_budget():
        calls["n"] += 1
        return calls["n"] > 2

    result = _gather(services, client, over_budget)
    assert len(client.calls) == 2 and result.stopped == "the run's cost ceiling was reached"


def test_the_loop_has_a_turn_limit(services):
    client = fc.FakeClient(gather=lambda kw: fc.message([fc.text("thinking")], stop="pause_turn"))
    result = _gather(services, client)
    assert len(client.calls) == gather_mod.MAX_TURNS and "turn limit" in result.stopped


def test_a_refusal_in_gathering_is_returned_with_what_was_found(services):
    client = fc.FakeClient(gather=[fc.message([], stop="refusal")])
    result = _gather(services, client)
    assert isinstance(result.error, Refused) and result.items == []


def test_web_tools_are_bounded():
    search, fetch = gather_mod.web_tools()
    assert search["type"] == "web_search_20260318" and search["max_uses"] == gather_mod.SEARCHES_PER_REQUEST == 4
    assert gather_mod.web_tools() == gather_mod.web_tools()  # identical on every request
    assert search["user_location"]["country"] == "US"
    assert fetch["type"] == "web_fetch_20260318" and fetch["max_uses"] == gather_mod.FETCHES_PER_REQUEST
    assert record_tool(STREAMS)["strict"] is True


# ---------------------------------------------------------------- the Claude wrapper


def test_every_call_is_costed_with_its_searches(services, session):
    response = fc.message([fc.text("x")], model="claude-haiku-5-5", input_tokens=50_000, output_tokens=1000, searches=8)
    client = fc.FakeClient(gather=[response])
    claude = Claude(services, client, run_id=None)
    claude.create(step="research.gather.A", model="claude-haiku-5-5", tools=[], messages=[])
    entry = session.scalar(select(UsageEntry))
    expected = costs.cost_of("claude-haiku-5-5", Usage(input_tokens=50_000, output_tokens=1000, web_searches=8))
    assert entry.web_searches == 8 and Decimal(entry.cost_usd) == expected == claude.spent
    assert claude.searches == 8


def test_an_unknown_model_is_refused_before_any_call(services):
    client = fc.FakeClient(gather=[])
    with pytest.raises(UnknownModel):
        Claude(services, client).create(step="x", model="claude-mystery-9", tools=[])
    assert client.calls == []


def test_no_call_is_made_over_the_spend_cap(services, session):
    costs.record_external(session, step="t", provider="t", model="t", cost_usd=Decimal("150"))
    client = fc.FakeClient(gather=[])
    with pytest.raises(SpendCapReached):
        Claude(services, client).create(step="x", model="claude-opus-5-5", tools=[])
    assert client.calls == []


def test_structured_answers_handle_refusal_and_truncation(services):
    for stop, error in (("refusal", Refused), ("max_tokens", Truncated)):
        client = fc.FakeClient(plan=[fc.message([fc.text("{")], stop=stop, model="claude-opus-5-5")])
        with pytest.raises(error):
            Claude(services, client).structured(
                step="research.plan", model="claude-opus-5-5", system="s", prompt="p",
                schema={"type": "object", "properties": {"queries": {}}}, effort="medium",
            )


# ---------------------------------------------------------------- a whole day


def _day_client(prefix_a="", gather=None):
    return fc.FakeClient(plan=fc.plan_for_all_streams, judge=fc.judge_keep_all, gather=gather or fc.gather_two_posts_per_stream(prefix_a))


def test_research_is_off_without_options(services):
    client = _day_client()
    assert run_research(services, client=client, today=TODAY).startswith("Research is off")
    assert client.calls == []


def test_a_full_day_with_both_options(research_services, session):
    client = _day_client()
    summary = run_research(research_services, client=client, today=TODAY)
    assert "Option A (claude-haiku-5-5): done" in summary and "Option B (claude-opus-5-5): done" in summary

    plan = session.scalar(select(ResearchPlan))
    assert plan.streams == "PP-01,PP-02,industry-news,competitor"  # nothing researched yet: PP-01 and PP-02 by severity
    runs = {r.option: r for r in session.scalars(select(ResearchRun))}
    assert set(runs) == {"A", "B"}
    for run in runs.values():
        assert run.status == DONE and run.items_kept == 8 and run.searches == 8 and run.items_rejected == 0
        assert Decimal(run.cost_usd) > 0
        clusters = session.scalars(select(EvidenceCluster).where(EvidenceCluster.research_run_id == run.id)).all()
        assert len(clusters) == 4 and all(c.fresh and c.evidence_count == 2 for c in clusters)
    # The gatherer models really differ per option; planning and judging are Opus.
    gather_models = {c["model"] for c in client.calls if "tools" in c}
    assert gather_models == {"claude-haiku-5-5", "claude-opus-5-5"}
    steps = dict(session.execute(select(UsageEntry.step, func.count()).group_by(UsageEntry.step)).all())
    assert steps == {"research.plan": 1, "research.gather.A": 8, "research.gather.B": 8, "research.judge.A": 1, "research.judge.B": 1}

    text = report(session, 7, TODAY)
    assert "Evidence kept" in text and "Kept pages found by both: 8" in text


def test_rotation_moves_on_the_next_day(research_services, session):
    run_research(research_services, client=_day_client(), today=TODAY)
    run_research(research_services, client=_day_client("day2-"), today=TODAY + timedelta(days=1))
    plans = session.scalars(select(ResearchPlan).order_by(ResearchPlan.run_date)).all()
    assert plans[1].streams.startswith("PP-04,PP-03")  # PP-04 is high severity, PP-03 medium


def test_pages_used_on_an_earlier_day_are_not_counted_again(research_services, session):
    run_research(research_services, client=_day_client(), today=TODAY)
    research_services.settings.research_options = ("A",)
    research_services.settings.research_pain_points_per_day = 5  # same streams come round again
    run_research(research_services, client=_day_client(), today=TODAY + timedelta(days=1))
    second = session.scalars(select(ResearchRun).order_by(ResearchRun.id.desc())).first()
    assert "already used on an earlier day" in second.detail


def test_the_run_ceiling_stops_an_option_early(research_services, session):
    research_services.settings.research_run_max_usd = Decimal("0.001")  # less than one call
    summary = run_research(research_services, client=_day_client(), today=TODAY)
    runs = session.scalars(select(ResearchRun)).all()
    assert all(r.status == STOPPED for r in runs) and "ceiling" in summary


def test_the_spend_cap_mid_day_stops_research_without_failing_the_job(research_services, session):
    research_services.settings.monthly_spend_cap_usd = Decimal("0.05")  # the plan fits; gathering soon does not
    summary = run_research(research_services, client=_day_client(), today=TODAY)
    runs = session.scalars(select(ResearchRun)).all()
    assert [r.status for r in runs] == [STOPPED]  # option B never starts
    assert "spend cap" in summary


def test_one_option_failing_keeps_the_other_and_alerts_once(research_services, session):
    working = fc.gather_two_posts_per_stream()

    def gather(kwargs):
        if kwargs["model"] == "claude-haiku-5-5":
            raise RuntimeError("Haiku is down")
        return working(kwargs)

    summary = run_research(research_services, client=_day_client(gather=gather), today=TODAY)
    runs = {r.option: r.status for r in session.scalars(select(ResearchRun))}
    assert runs == {"A": FAILED, "B": DONE} and "Haiku is down" in summary
    assert [e.subject for e in research_services.mailer.sent] == ["Content engine: research option A failed"]


def test_both_options_failing_fails_the_job(research_services):
    def gather(kwargs):
        raise RuntimeError("search is down")

    with pytest.raises(RuntimeError, match="search is down"):
        run_research(research_services, client=_day_client(gather=gather), today=TODAY)


def test_the_judge_cannot_keep_or_theme_an_item_twice_or_invent_ids(research_services, session):
    research_services.settings.research_options = ("A",)

    def judge(kwargs):
        resp = fc.judge_keep_all(kwargs)
        data = __import__("json").loads(resp.content[0].text)
        data["themes"].append({"stream": "PP-01", "title": "dupe", "summary": "s", "item_ids": [0, 0, 999], "similar_to_recent": True})
        resp.content[0].text = __import__("json").dumps(data)
        return resp

    run_research(research_services, client=fc.FakeClient(plan=fc.plan_for_all_streams, judge=judge,
                                                          gather=fc.gather_two_posts_per_stream()), today=TODAY)
    assert session.scalar(select(func.count()).select_from(EvidenceCluster).where(EvidenceCluster.title == "dupe")) == 0
    assert session.scalar(select(func.count()).select_from(Evidence).where(Evidence.cluster_id.is_(None), Evidence.kept)) == 0


# ---------------------------------------------------------------- settings


def test_research_settings():
    assert Settings.from_env({}).research_options == ()
    assert Settings.from_env({"RESEARCH_OPTIONS": "b,a"}).research_options == ("A", "B")
    with pytest.raises(SettingsError, match="RESEARCH_OPTIONS"):
        Settings.from_env({"RESEARCH_OPTIONS": "C"})
    with pytest.raises(SettingsError, match="RESEARCH_PAIN_POINTS_PER_DAY"):
        Settings.from_env({"RESEARCH_PAIN_POINTS_PER_DAY": "9"})
    base = {"RUN_JOBS": "1", "DATABASE_URL": "postgresql://x/y", "MAIL_FROM": "a@b.test", "FOUNDER_EMAIL": "f@x.test",
            "OPS_EMAIL": "o@x.test", "MONTHLY_SPEND_CAP_USD": "150", "RESEARCH_OPTIONS": "A"}
    with pytest.raises(SettingsError, match="ANTHROPIC_API_KEY"):
        Settings.from_env(base)
    assert Settings.from_env({**base, "ANTHROPIC_API_KEY": "sk-test"}).research_options == ("A",)


# ---------------------------------------------------------------- self-review fixes


def test_searches_are_capped_per_stream_so_news_and_competitors_survive():
    from engine.research.run import _clean_queries

    raw = [{"stream": "PP-01", "query": f"pp1 query {n}", "intent": ""} for n in range(9)]
    raw += [{"stream": "industry-news", "query": f"news {n}", "intent": ""} for n in range(5)]
    raw += [{"stream": "competitor", "query": "rival complaints", "intent": ""},
            {"stream": "competitor", "query": "RIVAL  complaints", "intent": ""}]  # same search twice
    raw += [{"stream": "PP-99", "query": "unknown stream", "intent": ""}, {"stream": "PP-01", "query": "   ", "intent": ""}]
    queries = _clean_queries(raw, set(STREAMS))
    per_stream = {s: sum(q["stream"] == s for q in queries) for s in STREAMS}
    assert per_stream == {"PP-01": 4, "PP-02": 0, "industry-news": 2, "competitor": 1}


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("u/spa_owner99 said we miss calls", "[user] said we miss calls"),
        ("as /u/Jane-Doe put it", "as [user] put it"),
        ("thanks @frontdesk.queen for this", "thanks [user] for this"),
        ("email me at info@example.com", "email me at info@example.com"),  # an address is not a handle
        ("We lose 3/u/nit calls", "We lose 3/u/nit calls"),  # not a username position
    ],
)
def test_usernames_are_scrubbed_from_quotes(raw, expected):
    assert gather_mod.scrub_handles(raw) == expected
