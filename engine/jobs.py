"""The scheduled jobs and their slots.

Phase 0 has one: a daily heartbeat that proves the scheduler, database,
knowledge base and spend check all work in production, at no cost.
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


SLOTS: tuple[Slot, ...] = (
    Slot("heartbeat", at=time(7, 0), until=time(20, 0)),
)

JOBS: dict[str, JobFunc] = {
    "heartbeat": heartbeat,
}
