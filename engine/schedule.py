"""The daily schedule.

The worker ticks every few minutes and asks what is due. Each slot runs at
most once per day in the schedule's zone (SCHEDULE_TIMEZONE) (job_runs has a unique (job, run_date)), so a
restart or a double tick can never run a job twice. A slot whose window has
passed (the worker was down or busy) is recorded as skipped instead of running
late, so the 8 AM ideas email never goes out at 11 PM.

Every tick also retries alert emails that failed to send, and marks runs that
were interrupted (the process died mid-job) as failed, with an alert.

Later phases add their slots in jobs.py: research, ideas email, reminder, cutoff.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import notices, state
from .config import zone, zone_words
from .models import DONE, FAILED, RUNNING, SKIPPED, JobRun, utcnow
from .services import Services

log = logging.getLogger(__name__)

# A run still marked running after this long was interrupted (redeploy, crash,
# out of memory). No job is expected to take this long.
STALE_AFTER = timedelta(hours=3)


@dataclass(frozen=True)
class Slot:
    job: str
    at: time  # in the schedule's zone
    until: time  # after this, a slot that has not run is skipped for the day
    weekdays: frozenset[int] | None = None  # only on these days (Monday 0); None: every run day


@dataclass(frozen=True)
class RunResult:
    """What a run ended as. Plain data, safe to read after the session is gone."""

    job: str
    run_date: date
    status: str
    detail: str | None


# The job functions: they get the services and their run, and return a short
# line saying what they did (kept in job_runs.detail).
JobFunc = Callable[[Services, JobRun], str]


def due_slots(now: datetime, run_days: frozenset[int], slots: tuple[Slot, ...], done: set[str]) -> list[tuple[Slot, bool]]:
    """Slots that need handling now: (slot, still_in_window). done holds the
    jobs that already have a run today."""
    local = now.astimezone(zone())
    if local.weekday() not in run_days:
        return []
    clock = local.time()
    return [(slot, clock <= slot.until) for slot in slots
            if slot.job not in done and clock >= slot.at and (slot.weekdays is None or local.weekday() in slot.weekdays)]


def today(now: datetime) -> date:
    return now.astimezone(zone()).date()


def run_due(services: Services, slots: tuple[Slot, ...], jobs: dict[str, JobFunc], now: datetime | None = None) -> list[RunResult]:
    """Run whatever is due. Does nothing unless RUN_JOBS=1; runs no job while paused."""
    settings = services.settings
    if not settings.run_jobs:
        return []
    now = now or utcnow()
    run_date = today(now)
    results: list[RunResult] = []
    with services.sessions() as session:
        # Housekeeping first, even while paused: alerts must still reach people.
        notices.send_pending(session, services.mailer)
        _fail_interrupted(services, session, now)
        if state.is_paused(session):
            log.info("Engine paused: no jobs run.")
            return []
        done = set(session.scalars(select(JobRun.job).where(JobRun.run_date == run_date)))
        for slot, in_window in due_slots(now, settings.run_days, slots, done):
            run = JobRun(job=slot.job, run_date=run_date, started_at=now, status=RUNNING)
            session.add(run)
            try:
                session.commit()
            except IntegrityError:  # another tick took it first
                session.rollback()
                continue
            if not in_window:
                run.status, run.finished_at = SKIPPED, utcnow()
                run.detail = (f"Missed: no tick ran it between {slot.at:%H:%M} and {slot.until:%H:%M} {zone_words()} "
                              "(jobs were off or the worker was busy or down).")
            else:
                try:
                    run.detail = jobs[slot.job](services, run)
                    run.status = DONE
                except Exception as exc:  # one job failing never stops the scheduler
                    session.rollback()
                    log.exception("Job %s failed", slot.job)
                    run.status = FAILED
                    run.detail = f"{type(exc).__name__}: {exc}"[:2000]
                run.finished_at = utcnow()
            session.commit()
            results.append(RunResult(run.job, run.run_date, run.status, run.detail))
            if run.status == FAILED:
                _alert_failure(services, session, run)
    return results


def _fail_interrupted(services: Services, session: Session, now: datetime) -> None:
    stale = session.scalars(select(JobRun).where(JobRun.status == RUNNING, JobRun.started_at < now - STALE_AFTER)).all()
    for run in stale:
        run.status = FAILED
        run.finished_at = utcnow()
        run.detail = "Interrupted: the run never finished (the service restarted or stopped mid-job)."
        session.commit()
        _alert_failure(services, session, run)


def _alert_failure(services: Services, session: Session, run: JobRun) -> None:
    notices.notify_once(
        session, services.mailer, key=f"job-failed:{run.job}:{run.run_date}",
        recipients=services.settings.alert_recipients,
        subject=f"Content engine: the {run.job} job failed",
        text=f"The {run.job} job for {run.run_date} failed.\n\n{run.detail}\n\nIt will not run again today on its own.",
    )
