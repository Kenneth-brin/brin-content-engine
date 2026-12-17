"""Phase 2: ideas and the daily email. Every Claude call is the scripted FakeClient: no network, no cost."""

import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from engine import costs, state
from engine.config import Settings, SettingsError
from engine.ideas import flow, links
from engine.ideas.gate import Draft, run_gate
from engine.knowledge import load_knowledge_base
from engine.llm import Claude
from engine.models import (
    AUTO_PICKED, BANKED, DROPPED, EMPTY, EVERGREEN, FRESH, PICKED, PROPOSED, SENT, TURNED_DOWN, DayPick, Evidence,
    EvidenceCluster,
    Idea, IdeaBatch, IdeaLink, ResearchPlan, ResearchRun, UsageEntry,
)
from engine.web import create_app
from tests import fake_claude as fc

TODAY = date(2026, 12, 15)  # a Tuesday
MORNING = datetime(2026, 12, 15, 14, 5, tzinfo=timezone.utc)  # 08:05 Central
AFTER_CUTOFF = datetime(2026, 12, 15, 21, 1, tzinfo=timezone.utc)  # 15:01 Central
MARKETING = ["maria@x.test", "sam@x.test"]
# Before emailing, the flow asks the real clock whether 3 PM has passed for the day it is making ideas for. These
# tests run on fixed days around TODAY, so that clock is pinned before all of them; a test that needs another moment
# passes its own now= or sets flow.utcnow itself. (Unpinned, the bank tests began failing at 3 PM Central on
# 14 December 2026, the cutoff of TODAY - 1.)
CLOCK = datetime(2026, 12, 1, 14, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def pinned_clock(monkeypatch):
    monkeypatch.setattr(flow, "utcnow", lambda: CLOCK)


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
    assert first.evidence_summary == "Derived from 2 posts on r/MedSpa."  # the age is added when shown
    assert json.loads(ideas[3].sources) == [] and ideas[3].evidence_summary.startswith("Evergreen")
    # One email per marketing person, each with their own links: 5 picks and 1 suggestion.
    sent = ideas_services.mailer.sent
    assert sorted(e.to[0] for e in sent) == sorted(MARKETING)
    assert all(len(tokens(e, "pick")) == 5 and len(tokens(e, "suggest")) == 1 for e in sent)
    assert tokens(sent[0], "pick")[0] != tokens(sent[1], "pick")[0]
    assert sent[0].subject == "5 content ideas for Tue 15 Dec"
    assert "Derived from 2 posts on r/MedSpa. Newest yesterday." in sent[0].text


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


def _bank_two_fresh_ideas(ideas_services, session, day):
    """A day with 3 themes: 5 ideas sent, the cutoff picks the top one, 2 fresh and 2 evergreen are banked."""
    seed_research(session, day=day)
    flow.morning(ideas_services, day, client=client())
    flow.cutoff(ideas_services, day)
    return session.scalars(select(Idea).where(Idea.status == BANKED, Idea.label == FRESH).order_by(Idea.rank)).all()


def test_a_thin_day_uses_the_bank_before_evergreen(ideas_services, session):
    banked = _bank_two_fresh_ideas(ideas_services, session, TODAY - timedelta(days=1))
    seen = client()
    flow.morning(ideas_services, TODAY, client=seen)  # no research today: a thin day
    prompt = next(c for c in seen.calls if "ideas" in c["output_config"]["format"]["schema"]["properties"])["messages"][0]["content"]
    assert "Write 3 ideas." in prompt  # 5 wanted, 2 come from the bank
    today_ideas = session.scalars(select(Idea).join(IdeaBatch).where(IdeaBatch.run_date == TODAY).order_by(Idea.rank)).all()
    assert [i.banked_from_id for i in today_ideas[:2]] == [b.id for b in banked]  # banked first, evergreen after
    assert [i.label for i in today_ideas] == [FRESH, FRESH, EVERGREEN, EVERGREEN, EVERGREEN]


def test_a_banked_idea_is_offered_again_only_once(ideas_services, session):
    """Review finding: the re-offered copy used to be banked again and offered every day."""
    banked = _bank_two_fresh_ideas(ideas_services, session, TODAY - timedelta(days=2))
    offered = {}
    for day in (TODAY - timedelta(days=1), TODAY, TODAY + timedelta(days=1)):
        flow.morning(ideas_services, day, client=client())
        flow.cutoff(ideas_services, day)
        offered[day] = session.scalars(select(Idea.title).join(IdeaBatch).where(
            IdeaBatch.run_date == day, Idea.banked_from_id.is_not(None))).all()
    titles = [b.title for b in banked]
    assert offered[TODAY - timedelta(days=1)] == titles  # once
    assert offered[TODAY] == [] and offered[TODAY + timedelta(days=1)] == []  # never again


def test_a_reused_idea_shows_its_age_on_the_day_it_is_shown(ideas_services, session):
    """Review finding: a reused idea said "newest yesterday" when its evidence was 11 days old."""
    _bank_two_fresh_ideas(ideas_services, session, TODAY - timedelta(days=10))  # evidence from TODAY - 11
    flow.morning(ideas_services, TODAY, client=client())
    today_mail = [e for e in ideas_services.mailer.sent if "Tue 15 Dec" in e.subject][0]
    assert "Newest 11 days ago." in today_mail.text and "Newest yesterday." not in today_mail.text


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
    after_pick = client()
    flow.process_suggestions(ideas_services, client=after_pick, now=MORNING)
    assert set(session.scalars(select(IdeaBatch.status).where(IdeaBatch.kind == "suggestion"))) == {EMPTY}
    assert after_pick.calls == []  # nothing paid for ideas nobody can pick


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


def test_a_banked_idea_goes_through_the_whole_gate_again(ideas_services, session):
    """Rules may change after an idea is banked: re-offered ideas are checked again, LLM review included."""
    banked = _bank_two_fresh_ideas(ideas_services, session, TODAY - timedelta(days=1))
    banked[0].hook = "Your new assistant books appointments for you."  # as if the rules had changed since
    session.commit()
    reviewed = []

    def review(kwargs):
        reviewed.extend(json.loads(kwargs["messages"][0]["content"].split("Ideas:\n", 1)[1]))
        return fc.review_pass_all(kwargs)

    flow.morning(ideas_services, TODAY, client=client(review=review))
    reused = {i.banked_from_id: i for i in session.scalars(select(Idea).join(IdeaBatch).where(
        IdeaBatch.run_date == TODAY, Idea.banked_from_id.is_not(None)))}
    assert "books appointments" not in reused[banked[0].id].hook and "Round 1" in reused[banked[0].id].gate_notes
    assert banked[1].title in {r["title"] for r in reviewed}  # the clean one was reviewed too, not waved through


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


# ---------------------------------------------------------------- review 4 findings


def test_a_morning_set_that_crashed_mid_send_is_never_sent_again(ideas_services, session, monkeypatch):
    """Review finding: a crashed morning batch stayed 'queued' and the next tick re-sent it as a suggestion."""
    seed_research(session)

    def crash(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(flow, "_email_everyone", crash)
    with pytest.raises(RuntimeError):
        flow.morning(ideas_services, TODAY, client=client())
    monkeypatch.undo()
    assert session.scalar(select(IdeaBatch.status)) == "sending"  # never "queued": nothing will pick it up
    ideas_services.settings.run_jobs = True
    tick = client()
    assert flow.process_suggestions(ideas_services, client=tick, now=MORNING) == [] and tick.calls == []
    assert ideas_services.mailer.sent == [] and session.scalar(select(func.count()).select_from(Idea)) == 5


def test_a_suggestion_finished_after_the_pick_is_not_emailed(ideas_services, session):
    """Review finding: a pick made while a suggestion was being written still got the new ideas emailed."""
    sent = _sent_day(ideas_services, session)
    flow.suggest(ideas_services, tokens(sent["sam@x.test"], "suggest")[0], "Something about weekend calls", now=MORNING)
    maria = tokens(sent["maria@x.test"], "pick")[0]

    def generate_while_maria_picks(kwargs):
        flow.pick(ideas_services, maria)  # Maria picks while the suggestion is being written
        return fc.generate_from_themes(kwargs)

    before = len(ideas_services.mailer.sent)
    ideas_services.settings.run_jobs = True
    results = flow.process_suggestions(ideas_services, client=client(generate=generate_while_maria_picks), now=MORNING)
    assert results[0].startswith("Not emailed") and len(ideas_services.mailer.sent) == before
    batch = session.scalar(select(IdeaBatch).where(IdeaBatch.kind == "suggestion"))
    assert batch.status == EMPTY
    assert set(session.scalars(select(Idea.status).where(Idea.batch_id == batch.id))) == {BANKED}


def test_a_suggestion_is_claimed_once(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    flow.suggest(ideas_services, tokens(sent["sam@x.test"], "suggest")[0], "Something about weekend calls", now=MORNING)
    ideas_services.settings.run_jobs = True
    first = flow.process_suggestions(ideas_services, client=client(), now=MORNING)
    second = client()
    assert first and flow.process_suggestions(ideas_services, client=second, now=MORNING) == [] and second.calls == []


def test_a_double_submit_queues_one_suggestion_and_the_day_has_three_slots(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    token = tokens(sent["sam@x.test"], "suggest")[0]
    assert flow.suggest(ideas_services, token, "Weekend calls please", now=MORNING).status == "queued"
    assert flow.suggest(ideas_services, token, "weekend  calls PLEASE", now=MORNING).status == "queued"
    assert session.scalar(select(func.count()).select_from(IdeaBatch).where(IdeaBatch.kind == "suggestion")) == 1
    session.add(IdeaBatch(run_date=TODAY, slot=1, kind="suggestion", suggestion="x", status="queued"))
    with pytest.raises(IntegrityError):  # the database refuses a second batch in the same slot
        session.commit()
    session.rollback()


def test_a_stuck_suggestion_is_failed_and_the_person_told(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    flow.suggest(ideas_services, tokens(sent["sam@x.test"], "suggest")[0], "Something about weekend calls", now=MORNING)
    batch = session.scalar(select(IdeaBatch).where(IdeaBatch.kind == "suggestion"))
    batch.status, batch.created_at = "sending", MORNING - timedelta(hours=1)  # the worker died while making it
    session.commit()
    ideas_services.settings.run_jobs = True
    flow.process_suggestions(ideas_services, client=client(), now=MORNING)
    session.expire_all()
    assert session.get(IdeaBatch, batch.id).status == "failed"
    subjects = [(e.to, e.subject) for e in ideas_services.mailer.sent]
    assert (["sam@x.test"], "Your suggestion did not produce new ideas (Tue 15 Dec)") in subjects
    assert any(s == "Content engine: a suggestion could not be turned into ideas" for _, s in subjects)


def test_a_reminder_that_reaches_nobody_fails_the_job(ideas_services, session):
    _sent_day(ideas_services, session)
    ideas_services.mailer.fail = True
    with pytest.raises(flow.NobodyReached):
        flow.reminder(ideas_services, TODAY)


def test_a_missed_cutoff_is_settled_the_next_morning(ideas_services, session):
    yesterday = TODAY - timedelta(days=1)
    seed_research(session, day=yesterday)
    flow.morning(ideas_services, yesterday, client=client())  # no cutoff ran: the worker was down
    flow.morning(ideas_services, TODAY, client=client())
    left = session.scalars(select(Idea.status).join(IdeaBatch).where(IdeaBatch.run_date == yesterday)).all()
    assert PROPOSED not in left


def test_pick_links_never_reach_the_access_log():
    from engine.config import ROOT

    assert "--no-access-log" in (ROOT / "start.sh").read_text(encoding="utf-8")


def test_a_huge_form_is_refused_without_reading_it_all(ideas_services, session):
    sent = _sent_day(ideas_services, session)
    web = TestClient(create_app(ideas_services))
    token = tokens(sent["sam@x.test"], "suggest")[0]
    page = web.post(f"/suggest/{token}", content=b"suggestion=" + b"x" * 100_000,
                    headers={"content-type": "application/x-www-form-urlencoded"})
    assert page.status_code == 200 and "at least 10 characters" in page.text
    assert session.scalar(select(func.count()).select_from(IdeaBatch).where(IdeaBatch.kind == "suggestion")) == 0


# ---------------------------------------------------------------- ideas the founder turned down


def _turn_down(session, title=None, feedback="Never post about prices."):
    """The day's pick, as if the founder had turned it down."""
    idea = session.scalars(select(Idea).where(Idea.status.in_((PICKED, AUTO_PICKED))).order_by(Idea.id)).first()
    idea.status, idea.founder_feedback = TURNED_DOWN, feedback
    if title is not None:
        idea.title = title
    session.commit()
    return idea


def _shown(kwargs):
    return json.loads(kwargs["messages"][0]["content"].split("Ideas:\n", 1)[1])


def _verdicts(verdicts):
    return fc.message([fc.text(json.dumps({"verdicts": verdicts}))], model="claude-opus-5-5")


def _rows(session, day):
    return session.scalars(select(Idea).join(IdeaBatch).where(IdeaBatch.run_date == day).order_by(Idea.id)).all()


def test_a_banked_idea_close_to_a_turned_down_one_is_dropped_not_rewritten(ideas_services, session):
    """Known gap closed: banked ideas used to be offered again without being compared with turned-down ones."""
    banked = _bank_two_fresh_ideas(ideas_services, session, TODAY - timedelta(days=1))
    refused = _turn_down(session)
    prompts_seen, rewrites = [], []

    def review(kwargs):
        prompts_seen.append(kwargs["messages"][0]["content"])
        return _verdicts([{"id": i["id"], "passes": True, "repeats_turned_down": i["title"] == banked[0].title,
                           "problems": [f"Same point as \"{refused.title}\"."] if i["title"] == banked[0].title else []}
                          for i in _shown(kwargs)])

    def rewrite(kwargs):
        rewrites.append(kwargs)
        return fc.rewrite_cleanly(kwargs)

    flow.morning(ideas_services, TODAY, client=client(review=review, rewrite=rewrite))
    assert refused.title in prompts_seen[0] and "Never post about prices." in prompts_seen[0]  # the review sees both
    assert rewrites == []  # never reworded until it slips through
    today_rows = _rows(session, TODAY)
    offered = {i.banked_from_id for i in today_rows if i.status != DROPPED}
    assert banked[0].id not in offered and banked[1].id in offered
    (drop,) = [i for i in today_rows if i.status == DROPPED]
    assert drop.banked_from_id == banked[0].id and "too close to an idea the founder turned down" in drop.gate_notes

    later = []

    def review_later(kwargs):
        later.extend(i["title"] for i in _shown(kwargs))
        return fc.review_pass_all(kwargs)

    flow.cutoff(ideas_services, TODAY)
    flow.morning(ideas_services, TODAY + timedelta(days=1), client=client(review=review_later))
    assert later and banked[0].title not in later  # used up: not offered, not paid for again


def test_a_banked_idea_with_a_turned_down_title_is_dropped_before_any_review(ideas_services, session):
    banked = _bank_two_fresh_ideas(ideas_services, session, TODAY - timedelta(days=1))
    _turn_down(session, title=f"  {banked[0].title.upper()}!")  # case, spaces and punctuation aside
    reviewed = []

    def review(kwargs):
        reviewed.extend(i["title"] for i in _shown(kwargs))
        return fc.review_pass_all(kwargs)

    flow.morning(ideas_services, TODAY, client=client(review=review))
    assert reviewed and banked[0].title not in reviewed
    (drop,) = [i for i in _rows(session, TODAY) if i.status == DROPPED]
    assert drop.banked_from_id == banked[0].id and "turned down an idea with this title" in drop.gate_notes


def test_a_banked_idea_the_gate_drops_is_not_offered_again(ideas_services, session):
    """Found while closing the gap: a dropped copy was saved without banked_from_id, so its
    original stayed in the bank and was offered, and paid for, every day for two weeks."""
    banked = _bank_two_fresh_ideas(ideas_services, session, TODAY - timedelta(days=1))

    def review(kwargs):
        return _verdicts([{"id": i["id"], "passes": not i["title"].startswith(banked[0].title), "repeats_turned_down": False,
                           "problems": ["Says too much."] if i["title"].startswith(banked[0].title) else []}
                          for i in _shown(kwargs)])

    flow.morning(ideas_services, TODAY, client=client(review=review))
    (drop,) = [i for i in _rows(session, TODAY) if i.status == DROPPED]
    assert drop.banked_from_id == banked[0].id and "Round 3" in drop.gate_notes
    later = []

    def review_later(kwargs):
        later.extend(i["title"] for i in _shown(kwargs))
        return fc.review_pass_all(kwargs)

    flow.cutoff(ideas_services, TODAY)
    flow.morning(ideas_services, TODAY + timedelta(days=1), client=client(review=review_later))
    assert later and not any(t.startswith(banked[0].title) for t in later)


def test_a_rewrite_that_lands_on_a_turned_down_title_is_dropped(services):
    kb = load_knowledge_base(services.settings.knowledge_base_path)
    reviews = []

    def review(kwargs):
        reviews.append([i["title"] for i in _shown(kwargs)])
        return _verdicts([{"id": i["id"], "passes": False, "repeats_turned_down": False, "problems": ["Says too much."]}
                          for i in _shown(kwargs)])

    def rewrite(kwargs):
        failed = json.loads(kwargs["messages"][0]["content"].split("each with its problems:\n", 1)[1])
        return fc.message([fc.text(json.dumps({"rewrites": [
            {"id": f["id"], "title": "Price menus that never change", "hook": f["hook"], "angle": f["angle"], "cta": f["cta"]}
            for f in failed]}))], model="claude-opus-5-5")

    draft = Draft("Missed calls at night", "reel", "PP-01", "Every missed call, answered.",
                  "The practice stays in control.", "Hear it answer before you decide: try the live demo.")
    passed, dropped = run_gate(Claude(services, fc.FakeClient(review=review, rewrite=rewrite)), kb, [draft],
                               [("Price menus that never change!", "No.")])
    assert passed == [] and dropped == [draft] and len(reviews) == 1  # dropped before a second review
    assert "Round 2: dropped, the founder turned down an idea with this title." in draft.notes


def test_the_ideas_step_is_told_what_each_template_can_show(services):
    # Live, 14 Dec 2026: a reel idea no template could show was picked, and no post could be made.
    from engine.content.templates import TEMPLATES
    from engine.ideas.prompts import GENERATE_SYSTEM, generate_prompt

    prompt = generate_prompt(load_knowledge_base(services.settings.knowledge_base_path), [], [], 5, None)
    made = prompt.split("What can be made:\n", 1)[1].split("\n\n", 1)[0]
    for template in TEMPLATES.values():
        assert f"- {template.id}: {template.description}" in made
    assert "one that no template can tell is not made today" in GENERATE_SYSTEM
