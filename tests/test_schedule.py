from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select

from engine import jobs, notices, state
from engine.models import DONE, FAILED, SKIPPED, JobRun, Notice
from engine.schedule import Slot, due_slots, run_due

WEEKDAYS = frozenset({0, 1, 2, 3, 4})
SLOT = Slot("job", at=time(8, 0), until=time(12, 0))

# Tuesday 15 December 2026. Central is UTC-6 in December.
TUE_0759 = datetime(2026, 12, 15, 13, 59, tzinfo=timezone.utc)
TUE_0805 = datetime(2026, 12, 15, 14, 5, tzinfo=timezone.utc)
TUE_1300 = datetime(2026, 12, 15, 19, 0, tzinfo=timezone.utc)
SAT_0900 = datetime(2026, 12, 19, 15, 0, tzinfo=timezone.utc)


def test_due_slots():
    assert due_slots(TUE_0759, WEEKDAYS, (SLOT,), set()) == []
    assert due_slots(TUE_0805, WEEKDAYS, (SLOT,), set()) == [(SLOT, True)]
    assert due_slots(TUE_0805, WEEKDAYS, (SLOT,), {"job"}) == []
    assert due_slots(TUE_1300, WEEKDAYS, (SLOT,), set()) == [(SLOT, False)]
    assert due_slots(SAT_0900, WEEKDAYS, (SLOT,), set()) == []
    assert due_slots(SAT_0900, WEEKDAYS | {5}, (SLOT,), set()) == [(SLOT, True)]


def test_central_time_follows_daylight_saving():
    july_0805_cdt = datetime(2026, 7, 14, 13, 5, tzinfo=timezone.utc)  # UTC-5 in summer
    assert due_slots(july_0805_cdt, WEEKDAYS, (SLOT,), set()) == [(SLOT, True)]


def _counter():
    calls = []

    def job(services, run):
        calls.append(run.run_date)
        return "did it"

    return calls, {"job": job}


def test_nothing_runs_unless_jobs_are_switched_on(services):
    services.settings.run_jobs = False
    calls, registry = _counter()
    assert run_due(services, (SLOT,), registry, now=TUE_0805) == []
    assert calls == []


def test_nothing_runs_while_paused(services, session):
    state.set_paused(session, True, by="test")
    calls, registry = _counter()
    assert run_due(services, (SLOT,), registry, now=TUE_0805) == []
    state.set_paused(session, False, by="test")
    assert len(run_due(services, (SLOT,), registry, now=TUE_0805)) == 1


def test_a_slot_runs_once_a_day(services, session):
    calls, registry = _counter()
    first = run_due(services, (SLOT,), registry, now=TUE_0805)
    assert [r.status for r in first] == [DONE] and first[0].detail == "did it"
    assert run_due(services, (SLOT,), registry, now=TUE_0805) == []
    assert len(calls) == 1


def test_a_missed_window_is_skipped_not_run_late(services):
    calls, registry = _counter()
    runs = run_due(services, (SLOT,), registry, now=TUE_1300)
    assert [r.status for r in runs] == [SKIPPED]
    assert runs[0].detail.startswith("Missed: no tick ran it") and "worker was busy or down" in runs[0].detail
    assert calls == []


def test_a_failing_job_is_recorded_and_alerted_once(services, session):
    def broken(services, run):
        raise ValueError("boom")

    runs = run_due(services, (SLOT,), {"job": broken}, now=TUE_0805)
    assert runs[0].status == FAILED and "boom" in runs[0].detail
    assert len(services.mailer.sent) == 1
    assert services.mailer.sent[0].to == ["ops@example.test", "founder@example.test"]
    assert session.scalar(select(Notice.key)) == "job-failed:job:2026-12-15"


def test_heartbeat_end_to_end(services, session):
    runs = run_due(services, jobs.SLOTS, jobs.JOBS, now=TUE_0805)
    # At 08:05 the research window (06:00 to 07:45) has closed: recorded as missed, never run late.
    # Ideas (08:00) are off in tests, so that slot runs and says so.
    assert [(r.job, r.status) for r in runs] == [("research", SKIPPED), ("heartbeat", DONE), ("ideas", DONE)]
    assert runs[2].detail.startswith("Ideas are off")
    assert "5 pain points" in runs[1].detail and "of $150" in runs[1].detail
    assert session.scalar(select(JobRun.status).where(JobRun.job == "heartbeat")) == DONE


def test_notices_reopen_after_being_resolved(services, session):
    args = dict(key="k", subject="s", text="t", recipients=["a@x.test"])
    assert notices.notify_once(session, services.mailer, **args) is True
    assert notices.notify_once(session, services.mailer, **args) is False
    notices.resolve(session, "k")
    assert notices.notify_once(session, services.mailer, **args) is True
    assert len(services.mailer.sent) == 2


def test_a_failed_alert_email_never_raises_and_is_sent_later(services, session):
    services.mailer.fail = True
    assert notices.notify_once(session, services.mailer, key="k", subject="s", text="t", recipients=["a@x.test"]) is False
    assert services.mailer.sent == []
    services.mailer.fail = False
    assert notices.send_pending(session, services.mailer) == 1
    assert [e.subject for e in services.mailer.sent] == ["s"]
    assert notices.send_pending(session, services.mailer) == 0  # sent once, not again


def test_a_job_failure_alert_survives_a_mail_outage(services, session):
    """Reviewer finding 1: the failure alert used to be lost if email was down at that moment."""

    def broken(services, run):
        raise ValueError("boom")

    services.mailer.fail = True
    runs = run_due(services, (SLOT,), {"job": broken}, now=TUE_0805)
    assert runs[0].status == FAILED and services.mailer.sent == []
    services.mailer.fail = False
    assert run_due(services, (SLOT,), {"job": broken}, now=TUE_0805 + timedelta(minutes=5)) == []  # not run twice
    assert [e.subject for e in services.mailer.sent] == ["Content engine: the job job failed"]


def test_an_interrupted_run_is_failed_and_alerted(services, session):
    """Reviewer finding 6: a run left 'running' by a crash used to stay that way silently."""
    session.add(JobRun(job="job", run_date=TUE_0805.date(), status="running", started_at=TUE_0805 - timedelta(hours=4)))
    session.add(JobRun(job="other", run_date=TUE_0805.date(), status="running", started_at=TUE_0805 - timedelta(minutes=30)))
    session.commit()
    run_due(services, (), {}, now=TUE_0805)
    statuses = dict(session.execute(select(JobRun.job, JobRun.status)).all())
    assert statuses == {"job": FAILED, "other": "running"}  # only the stale one
    assert [e.subject for e in services.mailer.sent] == ["Content engine: the job job failed"]


def test_a_tick_racing_another_tick_does_not_crash(services, session):
    """Reviewer finding 9: losing a slot to another tick used to break reading earlier results."""
    slot_b = Slot("b", at=time(8, 0), until=time(12, 0))

    def job_a(services, run):
        with services.sessions() as other:  # another tick takes slot b meanwhile
            other.add(JobRun(job="b", run_date=run.run_date, status="done", started_at=TUE_0805))
            other.commit()
        return "a done"

    results = run_due(services, (SLOT, slot_b), {"job": job_a, "b": lambda s, r: "b"}, now=TUE_0805)
    assert [(r.job, r.status, r.detail) for r in results] == [("job", DONE, "a done")]


def test_the_worker_uses_the_real_time_not_the_ticks_scheduled_time(monkeypatch):
    """Reviewer finding 5: a tick that waited in the queue used to think it was still its old time."""
    from engine import worker

    seen = {}
    monkeypatch.setattr(worker, "get_services", lambda: None)
    monkeypatch.setattr(worker, "run_tick", lambda services, now: seen.setdefault("now", now) and [])
    worker.tick.func(timestamp=0)  # 1970
    assert seen["now"].year >= 2026
