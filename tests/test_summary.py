"""Phase 3: the weekly summary to Kenneth and the founder."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from engine import costs, notices
from engine.jobs import JOBS, SLOTS
from engine.models import (
    EVERGREEN, FAILED, FRESH, NO_TEMPLATE, NOT_POSTED, PICKED, POSTED, SENT, WAITING, WITH_MARKETING, WITH_POSTER,
    WITHDRAWN, DayPick, Idea, IdeaBatch, JobRun, Piece,
)
from engine.schedule import due_slots, run_due
from engine.summary import build, week_of

MONDAY = date(2026, 12, 14)
CENTRAL = ZoneInfo("America/Chicago")  # these tests run on the default clock
FRIDAY = MONDAY + timedelta(days=4)
FRIDAY_5PM = datetime.combine(FRIDAY, time(17, 0), tzinfo=CENTRAL).astimezone(timezone.utc)


def seed_week(session):
    """One idea and piece per day, Monday to Friday, each ending differently."""
    outcomes = [
        (POSTED, "The 9 PM caller", "PP-04", None, None, 0),
        (WITH_POSTER, "Voicemail roulette", "PP-03", None, None, 0),
        (NOT_POSTED, "Emergency drill", "PP-02", "Never post about emergencies.", "The founder does not want it.", 0),
        (WITH_MARKETING, "Price questions", "PP-05", "Make it warmer.", "It was not approved after 2 new versions.", 2),
        (FAILED, "Missed calls", "PP-01", None, "Failed the compliance gate 3 times.", 0),
    ]
    for n, (status, title, stream, feedback, detail, revision) in enumerate(outcomes):
        day = MONDAY + timedelta(days=n)
        batch = IdeaBatch(run_date=day, slot=0, kind="morning", status=SENT)
        session.add(batch)
        session.flush()
        idea = Idea(batch_id=batch.id, rank=1, title=title, format="reel", stream=stream, hook="h", angle="a", cta="c",
                    label=FRESH if n % 2 == 0 else EVERGREEN, evidence_summary="", sources="[]", status=PICKED)
        session.add(idea)
        session.flush()
        session.add(DayPick(run_date=day, idea_id=idea.id, picked_by="the 3 PM cutoff" if n == 1 else "maria@x.test",
                            automatic=n == 1))
        session.add(Piece(idea_id=idea.id, run_date=day, format="reel", template="three-things", status=status,
                          feedback=feedback, detail=detail, revision=revision))
    session.add(IdeaBatch(run_date=MONDAY, slot=1, kind="suggestion", status=SENT))
    session.commit()


def test_the_week_in_plain_words(services, session):
    seed_week(session)
    costs.record_external(session, step="t", provider="t", model="t", cost_usd=Decimal("12.40"),
                          now=FRIDAY_5PM - timedelta(days=1))
    costs.record_external(session, step="t", provider="t", model="t", cost_usd=Decimal("5"),
                          now=datetime(2026, 12, 2, 18, 0, tzinfo=timezone.utc))  # earlier this month, not this week
    subject, text = build(session, services.settings, FRIDAY, FRIDAY_5PM)
    assert subject == "Content engine weekly summary, week of 14 Dec: 1 post posted, 5 started"
    for line in (
        "The content engine's week, Mon 14 Dec to Sun 20 Dec 2026.",
        "- 5 ideas emails and 1 set made from marketing's suggestions.",
        "- Ideas sent: 3 backed by fresh research, 2 from the knowledge base's standing angles.",
        "- 5 days with a pick: 4 chosen by marketing, 1 chosen automatically at 3 PM.",
        "- 5 posts started this week; 1 was remade from the founder's feedback.",
        "Posted:\n  - \"The 9 PM caller\" (Mon)",
        "With the founder for approval:\n  - \"Voicemail roulette\" (Tue)",
        "Not approved, and not to be posted:\n  - \"Emergency drill\" (Wed): \"Never post about emergencies.\"",
        "Not approved, left with marketing:\n  - \"Price questions\" (Thu): It was not approved after 2 new versions. "
        "The founder said: \"Make it warmer.\"",
        "Not made:\n  - \"Missed calls\" (Fri): Failed the compliance gate 3 times.",
        "- PP-04, reel: 1 post",
        "- This week: $12.40.",
        "- This month so far: $17.40 of the $150 cap (12%).",
    ):
        assert line in text, line
    assert "Results per post (demo tries, signups, reach) are not counted yet" in text
    for code in ("with_poster", "not_posted", "with_marketing", "failed", "None", chr(0x2014)):  # plain words only
        assert code not in text, code


def test_a_quiet_week_says_so(services, session):
    subject, text = build(session, services.settings, FRIDAY, FRIDAY_5PM)
    assert "- No posts were started this week." in text and "- No research ran this week." in text
    assert "- Nothing was posted this week." in text and subject.endswith("0 posts posted, 0 started")


def test_other_outcomes_are_grouped_too(services, session):
    seed_week(session)
    for piece in session.query(Piece).all():
        if piece.status == FAILED:
            piece.status, piece.detail = NO_TEMPLATE, "There is no image template yet."
        elif piece.status == WITH_POSTER:
            piece.status, piece.revision = WAITING, 1
        elif piece.status == POSTED:
            piece.status = WITHDRAWN
    session.commit()
    _, text = build(session, services.settings, FRIDAY, FRIDAY_5PM)
    assert "Not made:\n  - \"Missed calls\" (Fri): There is no image template yet." in text
    assert "Still being made:\n  - \"Voicemail roulette\" (Tue) (a new version from the founder's feedback)" in text
    assert "Withdrawn (its folder was deleted):\n  - \"The 9 PM caller\" (Mon)" in text


def test_the_week_runs_monday_to_sunday():
    assert week_of(FRIDAY) == (MONDAY, MONDAY + timedelta(days=6))
    assert week_of(MONDAY) == (MONDAY, MONDAY + timedelta(days=6))


# ---------------------------------------------------------------- when it goes out


def test_it_is_due_on_friday_afternoons_only():
    weekly = next(s for s in SLOTS if s.job == "weekly")
    run_days = frozenset(range(5))
    for day, due in ((FRIDAY, True), (FRIDAY - timedelta(days=1), False), (MONDAY, False)):
        at = datetime.combine(day, time(16, 30), tzinfo=CENTRAL)
        assert (weekly in [s for s, _ in due_slots(at, run_days, SLOTS, set())]) is due, day
    early = datetime.combine(FRIDAY, time(15, 59), tzinfo=CENTRAL)
    assert weekly not in [s for s, _ in due_slots(early, run_days, SLOTS, set())]
    assert JOBS["weekly"]


def test_the_friday_job_emails_kenneth_and_the_founder_once(services, session):
    seed_week(session)
    run_due(services, (next(s for s in SLOTS if s.job == "weekly"),), JOBS, now=FRIDAY_5PM)
    run_due(services, (next(s for s in SLOTS if s.job == "weekly"),), JOBS, now=FRIDAY_5PM + timedelta(minutes=5))
    sent = [m for m in services.mailer.sent if m.subject.startswith("Content engine weekly summary")]
    assert len(sent) == 1 and sorted(sent[0].to) == ["founder@example.test", "ops@example.test"]
    run = session.query(JobRun).filter_by(job="weekly").one()
    assert run.status == "done" and run.detail == "Weekly summary sent to 2."


def test_the_job_itself_never_sends_a_week_twice(services, session):
    from engine.summary import weekly

    seed_week(session)
    run = JobRun(job="weekly", run_date=FRIDAY)
    weekly(services, run)
    weekly(services, run)  # even if it were run again by hand
    assert len([m for m in services.mailer.sent if m.subject.startswith("Content engine weekly summary")]) == 1


def test_a_mail_outage_keeps_the_summary_for_the_next_tick(services, session):
    seed_week(session)
    services.mailer.fail = True
    run_due(services, (next(s for s in SLOTS if s.job == "weekly"),), JOBS, now=FRIDAY_5PM)
    assert session.query(JobRun).filter_by(job="weekly").one().detail == "Weekly summary stored; its email will be retried."
    services.mailer.fail = False
    notices.send_pending(session, services.mailer)
    assert any(m.subject.startswith("Content engine weekly summary") for m in services.mailer.sent)
