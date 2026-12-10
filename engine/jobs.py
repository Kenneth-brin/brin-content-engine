"""The scheduled jobs and their slots (US Central).

  research   06:00 to 07:45  Phase 1: the day's research, ready for the 8 AM ideas email (with RESEARCH_MODE=
                             as_needed, only when the stock of unused themes runs low: research/stock.py)
  heartbeat  07:00 to 20:00  proves the scheduler, database, knowledge base and spend check work, at no cost
  ideas      08:00 to 10:00  Phase 2: ideas emailed to marketing
  reminder   12:00 to 14:30  Phase 2: a reminder if nothing is picked yet
  cutoff     15:00 to 18:00  Phase 2: nothing picked, so the top idea is chosen
  weekly     Fridays 16:00 to 19:00  Phase 3: the weekly summary to Kenneth and the founder
Suggestions from the ideas email are processed on every tick (worker.py), not by a slot.
"""

from __future__ import annotations

from datetime import time

from . import costs
from .knowledge import load_knowledge_base
from .models import JobRun
from .schedule import JobFunc, Slot
from .services import Services


def heartbeat(services: Services, run: JobRun) -> str:
    kb = load_knowledge_base(services.settings.knowledge_base_path)
    with services.sessions() as session:
        budget = costs.check_budget(session, services.settings, services.mailer)
    cap = costs.usd(budget.cap) if budget.cap is not None else "no cap set"
    line = f"Knowledge base OK ({len(kb.pain_points)} pain points). Spent ${budget.spent:.2f} of {cap} in {budget.month}."
    if services.settings.mail_backend != "resend":
        # Jobs are on but email only goes to a folder: nobody would hear about failures.
        line += " Warning: MAIL_BACKEND is not resend, so no email (alerts included) is sent."
    return line


def research(services: Services, run: JobRun) -> str:
    from .research.run import run_research  # the Anthropic SDK loads only when research runs

    return run_research(services, job_run_id=run.id, today=run.run_date, scheduled=True)


def ideas(services: Services, run: JobRun) -> str:
    from .ideas import flow

    return flow.morning(services, run.run_date, job_run_id=run.id)


def reminder(services: Services, run: JobRun) -> str:
    from .ideas import flow

    return flow.reminder(services, run.run_date)


def weekly(services: Services, run: JobRun) -> str:
    from .summary import weekly as send_weekly

    return send_weekly(services, run)


def cutoff(services: Services, run: JobRun) -> str:
    from .ideas import flow

    return flow.cutoff(services, run.run_date)


SLOTS: tuple[Slot, ...] = (
    Slot("research", at=time(6, 0), until=time(7, 45)),
    Slot("heartbeat", at=time(7, 0), until=time(20, 0)),
    Slot("ideas", at=time(8, 0), until=time(10, 0)),
    Slot("reminder", at=time(12, 0), until=time(14, 30)),
    Slot("cutoff", at=time(15, 0), until=time(18, 0)),
    Slot("weekly", at=time(16, 0), until=time(19, 0), weekdays=frozenset({4})),  # Friday
)

JOBS: dict[str, JobFunc] = {
    "research": research,
    "heartbeat": heartbeat,
    "ideas": ideas,
    "reminder": reminder,
    "cutoff": cutoff,
    "weekly": weekly,
}
