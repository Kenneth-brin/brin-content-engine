"""Research as needed (RESEARCH_MODE=as_needed): research only when the stock of unused themes runs low.
Every Claude call is the scripted FakeClient: no network, no cost."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from engine.config import DEFAULT_KNOWLEDGE_BASE, Settings, SettingsError
from engine.ideas import flow
from engine.knowledge import load_knowledge_base
from engine.models import (
    BANKED, EVERGREEN, FRESH, SENT, Evidence, EvidenceCluster, Idea, IdeaBatch, JobRun, ResearchPlan, ResearchRun,
)
from engine.research import stock
from engine.research.run import run_research
from engine.summary import build
from tests import fake_claude as fc

TODAY = date(2026, 12, 15)  # a Tuesday
ALL = ["PP-01", "PP-02", "PP-03", "PP-04", "PP-05", "industry-news", "competitor"]
PAIN_POINTS = load_knowledge_base(DEFAULT_KNOWLEDGE_BASE).pain_points


@pytest.fixture(autouse=True)
def pinned_clock(monkeypatch):
    """The ideas flow asks the real clock whether 3 PM has passed for the day it emails: pinned before every day used
    here (see tests/test_ideas.py CLOCK)."""
    monkeypatch.setattr(flow, "utcnow", lambda: datetime(2026, 12, 1, 14, 0, tzinfo=timezone.utc))


@pytest.fixture
def as_needed(services):
    services.settings.research_options = ("A",)
    services.settings.research_mode = "as_needed"
    return services


def seed(session, day, themes: dict[str, int], gathered=ALL, age_days=1) -> list[int]:
    """A research run on day that searched the gathered streams and found these themes (count per stream)."""
    plan = ResearchPlan(run_date=day, streams=",".join(gathered), queries="[]")
    session.add(plan)
    session.flush()
    run = ResearchRun(plan_id=plan.id, option="A", gatherer_model="claude-haiku-5-5", status="done", searches=0, fetches=0,
                      items_found=0, items_rejected=0, items_kept=0, cost_usd=Decimal(0), gathered_streams=",".join(gathered))
    session.add(run)
    session.flush()
    ids = []
    for stream, count in themes.items():
        for n in range(count):
            cluster = EvidenceCluster(research_run_id=run.id, stream=stream, title=f"{stream} theme {n} {day}",
                                      summary="People say it.", evidence_count=1, newest_on=day - timedelta(days=age_days),
                                      similar_to_recent=False, fresh=age_days <= 30, score=Decimal("0.5"))
            session.add(cluster)
            session.flush()
            session.add(Evidence(
                research_run_id=run.id, cluster_id=cluster.id, stream=stream, url=f"https://reddit.com/r/MedSpa/{cluster.id}",
                site="r/MedSpa", source_type="reddit", title="t", quote="We miss calls while with clients.",
                quote_verified=True, published_on=day - timedelta(days=age_days), upvotes=5, comments=2,
                why_relevant="w", kept=True,
            ))
            ids.append(cluster.id)
    session.commit()
    return ids


def day_client():
    return fc.FakeClient(plan=fc.plan_for_all_streams, judge=fc.judge_keep_all, gather=fc.gather_two_posts_per_stream())


def researched_today(session) -> str | None:
    plan = session.scalar(select(ResearchPlan).where(ResearchPlan.run_date == TODAY))
    return plan.streams if plan else None


def decide(session, settings, last):
    return stock.decide(session, settings, PAIN_POINTS, last, TODAY)


# ---------------------------------------------------------------- settings


def test_research_mode_settings():
    settings = Settings.from_env({})
    assert settings.research_mode == "daily"  # the test week, and anyone who sets nothing, research every day
    assert (settings.research_stock_min_themes, settings.research_max_gap_days, settings.research_news_max_age_days) == (10, 7, 3)
    assert Settings.from_env({"RESEARCH_MODE": " As-Needed "}).research_mode == "as_needed"
    for bad in ({"RESEARCH_MODE": "weekly"}, {"RESEARCH_STOCK_MIN_THEMES": "0"}, {"RESEARCH_STOCK_MIN_THEMES": "101"},
                {"RESEARCH_MAX_GAP_DAYS": "31"}, {"RESEARCH_NEWS_MAX_AGE_DAYS": "15"}):
        with pytest.raises(SettingsError):
            Settings.from_env(bad)


def test_a_days_worth_of_stock_matches_the_morning_email():
    assert stock.IDEAS_PER_DAY == flow.WANT_MORNING


# ---------------------------------------------------------------- daily mode is unchanged


def test_daily_mode_researches_every_day_whatever_the_stock(services, session):
    services.settings.research_options = ("A",)
    seed(session, TODAY - timedelta(days=1), {s: 3 for s in ALL})
    summary = run_research(services, client=day_client(), today=TODAY, scheduled=True)
    assert researched_today(session) == "PP-01,PP-02,industry-news,competitor"  # the usual rotation
    assert not summary.startswith("As needed")


# ---------------------------------------------------------------- as needed


def test_a_full_stock_skips_research_and_pays_nothing(as_needed, session):
    seed(session, TODAY - timedelta(days=1), {s: 2 for s in ALL})  # 14 unused themes, everything searched yesterday
    client = day_client()
    summary = run_research(as_needed, client=client, today=TODAY, scheduled=True)
    assert summary == ("Research skipped: 14 unused themes in stock, enough for about 2 days; "
                       "last research 1 day ago.")
    assert client.calls == [] and researched_today(session) is None


def test_low_stock_researches_only_the_pain_points_that_ran_low(as_needed, session):
    seed(session, TODAY - timedelta(days=4), {"PP-01": 3, "PP-02": 1})  # 4 themes; PP-01 still has plenty
    summary = run_research(as_needed, client=day_client(), today=TODAY, scheduled=True)
    # PP-01 is left out; the rest by the usual order (all searched the same day: severity, then number).
    assert researched_today(session) == "PP-02,PP-04,PP-03,PP-05,industry-news,competitor"
    assert summary.startswith("As needed: 4 unused themes in stock, fewer than 10; researching what ran low.")


def test_a_pain_point_researched_in_the_last_3_days_waits_its_turn(as_needed, session):
    seed(session, TODAY - timedelta(days=2), {"PP-01": 2, "PP-02": 2})  # low overall, but everything is 2 days old
    client = day_client()
    summary = run_research(as_needed, client=client, today=TODAY, scheduled=True)
    assert summary.startswith("Research skipped: 4 unused themes in stock, fewer than 10, but every pain point that ran "
                              "low was researched in the last 3 days")
    assert client.calls == []
    # The same, with news gone stale: news only.
    news = decide(session, as_needed.settings, {**{pp.id: TODAY - timedelta(days=2) for pp in PAIN_POINTS},
                                                "industry-news": TODAY - timedelta(days=3), "competitor": TODAY - timedelta(days=3)})
    assert news.run and news.pain_points == [] and "news and competitors only" in news.reason


def test_stale_news_is_refreshed_on_its_own(as_needed, session):
    seed(session, TODAY - timedelta(days=1), {s: 3 for s in ALL[:5]}, gathered=ALL[:5])  # 15 themes, pain points fresh
    seed(session, TODAY - timedelta(days=3), {}, gathered=["industry-news", "competitor"])
    summary = run_research(as_needed, client=day_client(), today=TODAY, scheduled=True)
    assert researched_today(session) == "industry-news,competitor"
    assert "news and competitor findings are 3 days old, so those only" in summary


def test_research_runs_at_least_once_a_week_whatever_the_stock(as_needed, session):
    seed(session, TODAY - timedelta(days=7), {s: 2 for s in ALL}, age_days=0)  # a full stock, but a week old
    summary = run_research(as_needed, client=day_client(), today=TODAY, scheduled=True)
    assert researched_today(session) == "PP-01,PP-02,industry-news,competitor"  # nothing ran low: the usual rotation
    assert "7 days since the last research; the usual rotation" in summary


def test_the_first_research_covers_every_pain_point(as_needed, session):
    decision = decide(session, as_needed.settings, {})
    assert decision.run and decision.reason == "nothing researched yet; researching what ran low"
    assert [pp.id for pp in decision.pain_points] == ["PP-01", "PP-02", "PP-04", "PP-03", "PP-05"]


def test_used_old_and_stale_themes_are_not_stock(as_needed, session):
    kept, used, _ = seed(session, TODAY - timedelta(days=1), {"PP-01": 3})
    seed(session, TODAY - timedelta(days=15), {"PP-02": 3})  # found more than 14 days ago
    seed(session, TODAY - timedelta(days=2), {"PP-03": 3}, age_days=40)  # evidence older than 30 days
    batch = IdeaBatch(run_date=TODAY - timedelta(days=1), slot=0, kind="morning", status=SENT)
    session.add(batch)
    session.flush()
    session.add(Idea(batch_id=batch.id, rank=1, title="t", format="reel", stream="PP-01", hook="h", angle="a", cta="c",
                     label=FRESH, cluster_id=used, evidence_summary="", sources="[]", status=BANKED))
    session.commit()
    assert stock.stock_by_stream(session, TODAY) == {"PP-01": 2}
    assert used not in [c.id for c in session.scalars(stock.unused_themes(TODAY))]


def test_research_now_by_hand_always_runs(as_needed, session):
    seed(session, TODAY - timedelta(days=1), {s: 2 for s in ALL})
    client = day_client()
    run_research(as_needed, client=client, today=TODAY)  # research-now: not the scheduled job
    assert client.calls and researched_today(session) == "PP-01,PP-02,industry-news,competitor"


# ---------------------------------------------------------------- ideas from the stock


def ideas_client():
    return fc.FakeClient(generate=fc.generate_from_themes, review=fc.review_pass_all, rewrite=fc.rewrite_cleanly)


def morning_labels(services, session, day, client=None):
    flow.morning(services, day, client=client or ideas_client())
    batch = session.scalar(select(IdeaBatch).where(IdeaBatch.run_date == day, IdeaBatch.slot == 0))
    return [i.label for i in session.scalars(select(Idea).where(Idea.batch_id == batch.id).order_by(Idea.rank))]


@pytest.fixture
def ideas_on(services):
    services.settings.ideas_enabled = True
    services.settings.marketing_emails = ["maria@x.test"]
    services.settings.public_base_url = "https://engine.example"
    return services


def test_as_needed_ideas_use_the_stock_and_each_theme_once(ideas_on, session):
    ideas_on.settings.research_mode = "as_needed"
    seed(session, TODAY - timedelta(days=2), {"PP-01": 1, "PP-02": 1, "industry-news": 1})  # no research today
    assert morning_labels(ideas_on, session, TODAY) == [FRESH, FRESH, FRESH, EVERGREEN, EVERGREEN]
    assert stock.stock_by_stream(session, TODAY) == {}  # all three now used
    flow.cutoff(ideas_on, TODAY)  # the day ends; the unpicked ideas are banked
    tomorrow = TODAY + timedelta(days=1)
    client = ideas_client()
    labels = morning_labels(ideas_on, session, tomorrow, client)
    asked = [c for c in client.calls if "ideas" in c["output_config"]["format"]["schema"]["properties"]]
    assert asked and all("Research themes, strongest first:\nnone today" in c["messages"][0]["content"] for c in asked)
    assert labels.count(FRESH) == 2  # only the two banked fresh ideas come back; no theme is offered twice


def test_daily_mode_ideas_still_use_only_todays_research(ideas_on, session):
    seed(session, TODAY - timedelta(days=2), {"PP-01": 1, "PP-02": 1, "industry-news": 1})
    assert morning_labels(ideas_on, session, TODAY) == [EVERGREEN] * 5  # as before: yesterday's themes are not used


# ---------------------------------------------------------------- the weekly summary


def test_the_weekly_summary_counts_the_days_research_was_skipped(services, session):
    for n in (0, 1):
        session.add(JobRun(job="research", run_date=TODAY - timedelta(days=n), status="done",
                           detail="Research skipped: 14 unused themes in stock, enough for about 2 days."))
    session.add(JobRun(job="research", run_date=TODAY - timedelta(days=7), status="done", detail="Research skipped: x."))
    session.commit()
    _, text = build(session, services.settings, TODAY, datetime(2026, 12, 15, 22, 0, tzinfo=timezone.utc))
    assert "Skipped on 2 days: enough unused research was in stock, so nothing was paid." in text


def test_the_6am_job_follows_the_mode(as_needed, session):
    from engine import jobs

    seed(session, TODAY - timedelta(days=1), {s: 2 for s in ALL})
    detail = jobs.research(as_needed, JobRun(job="research", run_date=TODAY))
    assert detail.startswith("Research skipped: 14 unused themes in stock")


def test_a_suggestion_draws_from_the_stock_too(ideas_on, session):
    from tests.test_ideas import MORNING, tokens

    ideas_on.settings.research_mode = "as_needed"
    seed(session, TODAY - timedelta(days=2), {"PP-01": 3, "PP-02": 2, "industry-news": 2})  # 7: the morning uses 5
    morning_labels(ideas_on, session, TODAY)
    email = next(m for m in ideas_on.mailer.sent if "maria@x.test" in m.to)
    assert flow.suggest(ideas_on, tokens(email, "suggest")[0], "Talk about weekend calls", now=MORNING).status == "queued"
    ideas_on.settings.run_jobs = True
    client = ideas_client()
    flow.process_suggestions(ideas_on, client=client, now=MORNING)
    asked = [c for c in client.calls if "ideas" in c["output_config"]["format"]["schema"]["properties"]]
    assert asked and "Research themes, strongest first:\nnone today" not in asked[0]["messages"][0]["content"]
