"""Phase 2: ideas and the daily email. Every Claude call is the scripted FakeClient: no network, no cost."""

import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from engine import costs, state
from engine.config import Settings, SettingsError
from engine.ideas import flow, links
from engine.models import (
    AUTO_PICKED, BANKED, DROPPED, EMPTY, EVERGREEN, FRESH, PICKED, PROPOSED, SENT, DayPick, Evidence, EvidenceCluster,
    Idea, IdeaBatch, IdeaLink, ResearchPlan, ResearchRun, UsageEntry,
)
from engine.web import create_app
from tests import fake_claude as fc

TODAY = date(2026, 12, 15)  # a Tuesday
MORNING = datetime(2026, 12, 15, 14, 5, tzinfo=timezone.utc)  # 08:05 Central
AFTER_CUTOFF = datetime(2026, 12, 15, 21, 1, tzinfo=timezone.utc)  # 15:01 Central
MARKETING = ["maria@x.test", "sam@x.test"]


@pytest.fixture
def ideas_services(services):
    services.settings.ideas_enabled = True
    services.settings.marketing_emails = list(MARKETING)
    services.settings.public_base_url = "https://engine.example"
    return services


def seed_research(session, day=TODAY, themes=3, per_theme=2, age_days=1, verified=True):
    plan = ResearchPlan(run_date=day, streams="PP-01,PP-02,industry-news,competitor", queries="[]")
    session.add(plan)
    session.flush()
    run = ResearchRun(plan_id=plan.id, option="A", gatherer_model="claude-haiku-5-5", status="done", searches=0, fetches=0,
                      items_found=0, items_rejected=0, items_kept=0, cost_usd=Decimal(0), gathered_streams="PP-01")
    session.add(run)
    session.flush()
    streams = ["PP-01", "PP-02", "industry-news"]
    for n in range(themes):
        cluster = EvidenceCluster(research_run_id=run.id, stream=streams[n % 3], title=f"Theme {n}", summary="People say it.",
                                  evidence_count=per_theme, newest_on=day - timedelta(days=age_days), similar_to_recent=False,
                                  fresh=age_days <= 30, score=Decimal(str(round(0.9 - n * 0.1, 2))))
        session.add(cluster)
        session.flush()
        for k in range(per_theme):
            session.add(Evidence(
                research_run_id=run.id, cluster_id=cluster.id, stream=cluster.stream, url=f"https://reddit.com/r/MedSpa/t{n}-{k}",
                site="r/MedSpa", source_type="reddit", title="t", quote=f"Quote {n}-{k}: we miss calls while with clients",
                quote_verified=verified, published_on=day - timedelta(days=age_days), upvotes=5, comments=2,
                why_relevant="w", kept=True,
            ))
    session.commit()


def client(**overrides):
    steps = dict(generate=fc.generate_from_themes, review=fc.review_pass_all, rewrite=fc.rewrite_cleanly)
    steps.update(overrides)
    return fc.FakeClient(**steps)


def tokens(email, purpose):
    return re.findall(rf"https://engine\.example/{purpose}/([A-Za-z0-9_-]+)", email.text)


# ---------------------------------------------------------------- the morning email


def test_the_morning_email_end_to_end(ideas_services, session):
    seed_research(session)
    summary = flow.morning(ideas_services, TODAY, client=client())
    assert summary.startswith("Sent 5 idea(s) to 2 recipient(s)")
    batch = session.scalar(select(IdeaBatch))
    assert batch.status == SENT and batch.kind == "morning"
    ideas = session.scalars(select(Idea).order_by(Idea.rank)).all()
    assert [i.label for i in ideas] == [FRESH, FRESH, FRESH, EVERGREEN, EVERGREEN]
    first = ideas[0]
    sources = json.loads(first.sources)
    assert [s["url"] for s in sources] == ["https://reddit.com/r/MedSpa/t0-0", "https://reddit.com/r/MedSpa/t0-1"]
    assert first.evidence_summary.startswith("Derived from 2 posts on r/MedSpa, newest yesterday")
    assert json.loads(ideas[3].sources) == [] and ideas[3].evidence_summary.startswith("Evergreen")
    # One email per marketing person, each with their own links: 5 picks and 1 suggestion.
    sent = ideas_services.mailer.sent
    assert sorted(e.to[0] for e in sent) == sorted(MARKETING)
    assert all(len(tokens(e, "pick")) == 5 and len(tokens(e, "suggest")) == 1 for e in sent)
    assert tokens(sent[0], "pick")[0] != tokens(sent[1], "pick")[0]
    assert sent[0].subject == "5 content ideas for Tue 15 Dec"


def test_links_are_stored_as_digests_never_as_tokens(ideas_services, session):
    seed_research(session)
    flow.morning(ideas_services, TODAY, client=client())
    token = tokens(ideas_services.mailer.sent[0], "pick")[0]
    stored = session.scalars(select(IdeaLink.digest)).all()
    assert token not in stored and links.digest(token) in stored


def test_an_invented_evidence_id_cannot_become_a_source(ideas_services, session):
    seed_research(session, themes=1)

    def generate(kwargs):
        ideas = [fc.idea("Cites nothing real", "PP-01", [999999], theme_id=1)] + [fc.idea(f"Evergreen {n}") for n in range(4)]
        return fc.message([fc.text(json.dumps({"ideas": ideas}))], model="claude-opus-5-5")

    flow.morning(ideas_services, TODAY, client=client(generate=generate))
    made_up = session.scalar(select(Idea).where(Idea.title == "Cites nothing real"))
    assert made_up.label == EVERGREEN and made_up.stream == "evergreen" and json.loads(made_up.sources) == []


def test_html_in_ideas_is_escaped_in_the_email(ideas_services, session):
    def generate(kwargs):
        ideas = [fc.idea("<script>alert(1)</script> calls")] + [fc.idea(f"Evergreen {n}") for n in range(4)]
        return fc.message([fc.text(json.dumps({"ideas": ideas}))], model="claude-opus-5-5")

    flow.morning(ideas_services, TODAY, client=client(generate=generate))
    html = ideas_services.mailer.sent[0].html
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_the_morning_email_goes_once_and_not_when_ideas_are_off(ideas_services, session):
    seed_research(session)
    flow.morning(ideas_services, TODAY, client=client())
    again = client()
    assert flow.morning(ideas_services, TODAY, client=again) == "Today's ideas were already sent." and again.calls == []
    ideas_services.settings.ideas_enabled = False
    off = client()
    assert flow.morning(ideas_services, TODAY + timedelta(days=1), client=off).startswith("Ideas are off") and off.calls == []


# ---------------------------------------------------------------- the compliance gate


def test_banned_wording_is_rewritten_and_the_notes_kept(ideas_services, session):
    def generate(kwargs):
        ideas = [fc.idea("Your AI front desk", hook="It books appointments for you.")] + [fc.idea(f"Evergreen {n}") for n in range(4)]
        return fc.message([fc.text(json.dumps({"ideas": ideas}))], model="claude-opus-5-5")

    review_calls = []

    def review(kwargs):
        review_calls.append(kwargs)
        return fc.review_pass_all(kwargs)

    flow.morning(ideas_services, TODAY, client=client(generate=generate, review=review))
    fixed = session.scalar(select(Idea).where(Idea.rank == 1))
    assert "AI" not in fixed.title and fixed.status == PROPOSED and "Round 1" in fixed.gate_notes
    # The LLM reviewer never saw the version the automatic checks had already failed.
    first_review = json.loads(review_calls[0]["messages"][0]["content"].split("Ideas:\n", 1)[1])
    assert all("AI" not in i["title"] for i in first_review)


def test_an_idea_failing_three_rounds_is_dropped_not_sent(ideas_services, session):
    def generate(kwargs):
        ideas = [fc.idea("Risky claim")] + [fc.idea(f"Evergreen {n}") for n in range(4)]
        return fc.message([fc.text(json.dumps({"ideas": ideas}))], model="claude-opus-5-5")

    def rewrite_keeps_word(kwargs):
        failed = json.loads(kwargs["messages"][0]["content"].split("each with its problems:\n", 1)[1])
        out = [{"id": f["id"], "title": f["title"], "hook": f["hook"], "angle": f["angle"], "cta": f["cta"]} for f in failed]
        return fc.message([fc.text(json.dumps({"rewrites": out}))], model="claude-opus-5-5")

    summary = flow.morning(ideas_services, TODAY, client=client(generate=generate, review=fc.review_failing("Risky"),
                                                                 rewrite=rewrite_keeps_word))
    dropped = session.scalar(select(Idea).where(Idea.title == "Risky claim"))
    assert dropped.status == DROPPED and dropped.gate_notes.count("Round") == 3
    assert "4 idea(s) passed the gate, 1 dropped" in summary
    assert all("Risky" not in e.text for e in ideas_services.mailer.sent)


def test_nothing_passing_sends_nothing_and_alerts(ideas_services, session):
    summary = flow.morning(ideas_services, TODAY, client=client(review=fc.review_failing("idea")))
    assert summary.startswith("Nothing sent") and session.scalar(select(IdeaBatch.status)) == EMPTY
    assert [e.to for e in ideas_services.mailer.sent] == [["ops@example.test", "founder@example.test"]]


# ---------------------------------------------------------------- thin days: the bank


def test_a_thin_day_is_filled_from_the_bank_once(ideas_services, session):
    yesterday = TODAY - timedelta(days=1)
    seed_research(session, day=yesterday)
    flow.morning(ideas_services, yesterday, client=client())
    flow.cutoff(ideas_services, yesterday)  # picks one, banks the other 4 (3 fresh, 1 evergreen)

    def two_ideas(kwargs):
        ideas = [fc.idea("Today A"), fc.idea("Today B")]
        return fc.message([fc.text(json.dumps({"ideas": ideas}))], model="claude-opus-5-5")

    flow.morning(ideas_services, TODAY, client=client(generate=two_ideas))
    today_ideas = session.scalars(select(Idea).join(IdeaBatch).where(IdeaBatch.run_date == TODAY).order_by(Idea.rank)).all()
    assert [i.title for i in today_ideas[:2]] == ["Today A", "Today B"]
    reused = [i for i in today_ideas if i.banked_from_id]
    # Yesterday's top idea was picked at the cutoff, so 2 fresh ideas were banked; evergreen ones are not reused.
    assert len(reused) == 2 and all(i.label == FRESH for i in reused)
    tomorrow = TODAY + timedelta(days=1)
    flow.morning(ideas_services, tomorrow, client=client(generate=two_ideas))
    again = session.scalars(select(Idea.banked_from_id).join(IdeaBatch).where(IdeaBatch.run_date == tomorrow,
                                                                                Idea.banked_from_id.is_not(None))).all()
    assert set(again).isdisjoint(i.banked_from_id for i in reused)  # never offered twice


# ---------------------------------------------------------------- picking


def _sent_day(ideas_services, session):
    seed_research(session)
    flow.morning(ideas_services, TODAY, client=client())
    return {e.to[0]: e for e in ideas_services.mailer.sent}


def test_opening_a_link_never_picks(ideas_services, session):
    """Email scanners open every link: only the page's button picks."""
    sent = _sent_day(ideas_services, session)
    web = TestClient(create_app(ideas_services))
    token = tokens(sent["maria@x.test"], "pick")[1]
    page = web.get(f"/pick/{token}")
    assert page.status_code == 200 and "Create this idea?" in page.text and "<form method=post>" in page.text
    assert session.scalar(select(func.count()).select_from(DayPick)) == 0
    assert page.headers["cache-control"] == "no-store"


def test_the_first_pick_wins_and_the_rest_are_banked(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    web = TestClient(create_app(ideas_services))
    maria = web.post(f"/pick/{tokens(sent['maria@x.test'], 'pick')[1]}")
    sam = web.post(f"/pick/{tokens(sent['sam@x.test'], 'pick')[0]}")
    assert "Picked" in maria.text and "already picked" in sam.text and "maria@x.test" in sam.text
    pick = session.get(DayPick, TODAY)
    chosen = session.get(Idea, pick.idea_id)
    assert pick.picked_by == "maria@x.test" and chosen.rank == 2 and chosen.status == PICKED and not pick.automatic
    statuses = session.scalars(select(Idea.status).where(Idea.id != chosen.id)).all()
    assert set(statuses) == {BANKED}


def test_links_close_at_the_cutoff_and_bad_tokens_are_refused(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    token = tokens(sent["maria@x.test"], "pick")[0]
    assert flow.pick(ideas_services, token, now=AFTER_CUTOFF).status == "closed"
    assert session.scalar(select(func.count()).select_from(DayPick)) == 0
    web = TestClient(create_app(ideas_services))
    assert web.get("/pick/not-a-real-token").status_code == 404
    suggest_token = tokens(sent["maria@x.test"], "suggest")[0]
    assert web.post(f"/pick/{suggest_token}").status_code == 404  # a suggest link cannot pick


# ---------------------------------------------------------------- reminder and cutoff


def test_reminder_only_when_nothing_is_picked(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    before = len(ideas_services.mailer.sent)
    assert flow.reminder(ideas_services, TODAY) == "Reminder sent to 2 recipient(s)."
    reminders = ideas_services.mailer.sent[before:]
    assert all(e.subject.startswith("Reminder: pick today's content idea") for e in reminders)
    assert all(len(tokens(e, "pick")) == 5 for e in reminders)
    flow.pick(ideas_services, tokens(sent["sam@x.test"], "pick")[0])
    assert flow.reminder(ideas_services, TODAY) == "Already picked: no reminder needed."


def test_the_cutoff_chooses_the_top_idea_once(ideas_services, session):
    _sent_day(ideas_services, session)
    before = len(ideas_services.mailer.sent)
    summary = flow.cutoff(ideas_services, TODAY)
    top = session.scalar(select(Idea).where(Idea.rank == 1))
    assert top.status == AUTO_PICKED and session.get(DayPick, TODAY).automatic and str(top.id) in summary
    assert [e.to for e in ideas_services.mailer.sent[before:]] == [MARKETING]
    assert flow.cutoff(ideas_services, TODAY).startswith("Already picked by the 3 PM cutoff")


def test_the_cutoff_respects_a_pick(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    flow.pick(ideas_services, tokens(sent["maria@x.test"], "pick")[3])
    assert flow.cutoff(ideas_services, TODAY) == "Already picked by maria@x.test."


# ---------------------------------------------------------------- suggestions


def test_a_suggestion_becomes_new_ideas(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    web = TestClient(create_app(ideas_services))
    token = tokens(sent["sam@x.test"], "suggest")[0]
    assert "3 suggestion round(s) left today" in web.get(f"/suggest/{token}").text
    assert "at least 10 characters" in web.post(f"/suggest/{token}", data={"suggestion": "short"}).text
    queued = web.post(f"/suggest/{token}", data={"suggestion": "Something about after-hours calls from ads"})
    assert "Thanks, got it" in queued.text
    seen = client()
    ideas_services.settings.run_jobs = True
    before = len(ideas_services.mailer.sent)
    results = flow.process_suggestions(ideas_services, client=seen, now=MORNING)
    assert results and results[0].startswith("Sent 3 idea(s)")
    prompt = next(c for c in seen.calls if "ideas" in c["output_config"]["format"]["schema"]["properties"])["messages"][0]["content"]
    assert "<suggestion>\nSomething about after-hours calls from ads\n</suggestion>" in prompt
    new_mail = ideas_services.mailer.sent[before:]
    assert len(new_mail) == 2 and new_mail[0].subject.startswith("3 new content ideas from your suggestion")
    batch = session.scalar(select(IdeaBatch).where(IdeaBatch.kind == "suggestion"))
    assert batch.status == SENT and batch.requested_by == "sam@x.test"


def test_suggestions_are_limited_and_stop_once_picked(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    token = tokens(sent["sam@x.test"], "suggest")[0]
    for n in range(3):
        assert flow.suggest(ideas_services, token, f"Suggestion number {n} please", now=MORNING).status == "queued"
    assert flow.suggest(ideas_services, token, "One more suggestion please", now=MORNING).status == "limit"
    flow.pick(ideas_services, tokens(sent["sam@x.test"], "pick")[0], now=MORNING)
    assert flow.view_suggest(ideas_services, token, now=MORNING).status == "picked"
    ideas_services.settings.run_jobs = True
    flow.process_suggestions(ideas_services, client=client(), now=MORNING)
    assert set(session.scalars(select(IdeaBatch.status).where(IdeaBatch.kind == "suggestion"))) == {EMPTY}


def test_suggestions_wait_while_paused_or_switched_off(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    flow.suggest(ideas_services, tokens(sent["sam@x.test"], "suggest")[0], "Talk about weekend calls", now=MORNING)
    paused = client()
    state.set_paused(session, True, by="test")
    ideas_services.settings.run_jobs = True
    assert flow.process_suggestions(ideas_services, client=paused, now=MORNING) == [] and paused.calls == []
    state.set_paused(session, False, by="test")
    ideas_services.settings.run_jobs = False
    assert flow.process_suggestions(ideas_services, client=paused, now=MORNING) == [] and paused.calls == []


# ---------------------------------------------------------------- money and failures


def test_ideas_are_skipped_at_the_spend_cap(ideas_services, session):
    costs.record_external(session, step="t", provider="t", model="t", cost_usd=Decimal("150"))
    capped = client()
    assert flow.morning(ideas_services, TODAY, client=capped).startswith("Ideas skipped") and capped.calls == []


def test_every_ideas_call_is_costed(ideas_services, session):
    seed_research(session)
    flow.morning(ideas_services, TODAY, client=client())
    steps = set(session.scalars(select(UsageEntry.step)))
    assert steps == {"ideas.generate", "ideas.review"}


def test_an_email_nobody_received_fails_the_job(ideas_services, session):
    seed_research(session)
    ideas_services.mailer.fail = True
    with pytest.raises(RuntimeError, match="could not be sent to anyone"):
        flow.morning(ideas_services, TODAY, client=client())


# ---------------------------------------------------------------- settings


def test_ideas_settings():
    base = {"RUN_JOBS": "1", "DATABASE_URL": "postgresql://x/y", "MAIL_FROM": "a@b.test", "FOUNDER_EMAIL": "f@x.test",
            "OPS_EMAIL": "o@x.test", "MONTHLY_SPEND_CAP_USD": "150", "IDEAS_ENABLED": "1"}
    with pytest.raises(SettingsError, match="ANTHROPIC_API_KEY, MARKETING_EMAIL, PUBLIC_BASE_URL"):
        Settings.from_env(base)
    full = {**base, "ANTHROPIC_API_KEY": "k", "MARKETING_EMAIL": "m@x.test", "PUBLIC_BASE_URL": "http://engine.example"}
    with pytest.raises(SettingsError, match="https"):
        Settings.from_env(full)
    ok = Settings.from_env({**full, "PUBLIC_BASE_URL": "https://engine.example/"})
    assert ok.ideas_enabled and ok.public_base_url == "https://engine.example"
    assert Settings.from_env({}).ideas_enabled is False


def test_no_verdict_from_the_reviewer_is_not_a_pass(ideas_services, session):
    def silent_review(kwargs):
        return fc.message([fc.text(json.dumps({"verdicts": []}))], model="claude-opus-5-5")

    summary = flow.morning(ideas_services, TODAY, client=client(review=silent_review))
    assert summary.startswith("Nothing sent") and "0 idea(s) passed the gate, 5 dropped" in summary


def test_a_banked_idea_must_pass_todays_automatic_checks(ideas_services, session):
    yesterday = TODAY - timedelta(days=1)
    seed_research(session, day=yesterday)
    flow.morning(ideas_services, yesterday, client=client())
    flow.cutoff(ideas_services, yesterday)
    banked = session.scalars(select(Idea).where(Idea.status == BANKED, Idea.label == FRESH)).all()
    banked[0].hook = "Your new assistant books appointments for you."  # as if the rules had changed since
    session.commit()

    def two_ideas(kwargs):
        return fc.message([fc.text(json.dumps({"ideas": [fc.idea("Today A"), fc.idea("Today B")]}))], model="claude-opus-5-5")

    flow.morning(ideas_services, TODAY, client=client(generate=two_ideas))
    reused = session.scalars(select(Idea.banked_from_id).join(IdeaBatch).where(IdeaBatch.run_date == TODAY)).all()
    assert banked[0].id not in reused and banked[1].id in reused


def test_two_picks_at_the_same_moment_one_wins(ideas_services, session):
    """Another pick lands after this one's checks but before it is saved: the database's
    one-row-per-day rule decides, and the loser is told the day is already picked."""
    sent = _sent_day(ideas_services, session)
    ideas = session.scalars(select(Idea).order_by(Idea.rank)).all()
    session.add(DayPick(run_date=TODAY, idea_id=ideas[0].id, picked_by="maria@x.test", automatic=False))
    session.commit()  # Maria's pick is saved; nothing banked yet, so idea 2 still looks open
    result = flow.pick(ideas_services, tokens(sent["sam@x.test"], "pick")[1])
    assert result.status == "already" and result.picked_by == "maria@x.test"
    session.expire_all()
    assert session.get(Idea, ideas[1].id).status == PROPOSED and session.get(DayPick, TODAY).picked_by == "maria@x.test"
