"""The scheduled jobs and their slots (US Central).

  research   06:00 to 07:45  Phase 1: the day's research, ready for the 8 AM ideas email
  heartbeat  07:00 to 20:00  proves the scheduler, database, knowledge base and spend check work, at no cost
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

    return run_research(services, job_run_id=run.id, today=run.run_date)


SLOTS: tuple[Slot, ...] = (
    Slot("research", at=time(6, 0), until=time(7, 45)),
    Slot("heartbeat", at=time(7, 0), until=time(20, 0)),
)

JOBS: dict[str, JobFunc] = {
    "research": research,
    "heartbeat": heartbeat,
}
