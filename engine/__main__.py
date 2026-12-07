"""Small commands for whoever runs the engine.

    python -m engine status    pause switch, this month's spend, recent runs
    python -m engine pause     stop all scheduled jobs until resumed
    python -m engine resume
    python -m engine check-kb  load the knowledge base and report what it found
    python -m engine tick      run whatever is due now (needs RUN_JOBS=1)
"""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select

from . import costs, state
from .jobs import JOBS, SLOTS
from .knowledge import load_knowledge_base
from .models import JobRun
from .schedule import run_due
from .services import get_services


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m engine")
    parser.add_argument("command", choices=("status", "pause", "resume", "check-kb", "tick"))
    args = parser.parse_args(argv)
    services = get_services()

    if args.command == "check-kb":
        kb = load_knowledge_base(services.settings.knowledge_base_path)
        print(f"{kb.title}: {len(kb.pain_points)} pain points")
        for pp in kb.pain_points:
            print(f"  {pp.id} [{pp.severity}] {pp.title} ({len(pp.search_phrases)} search phrases)")
        return 0

    if args.command == "tick":
        if not services.settings.run_jobs:
            print("RUN_JOBS is not 1, so nothing runs.")
            return 1
        for run in run_due(services, SLOTS, JOBS):
            print(f"{run.job} {run.run_date}: {run.status}. {run.detail or ''}")
        return 0

    with services.sessions() as session:
        if args.command in ("pause", "resume"):
            state.set_paused(session, args.command == "pause", by=f"cli:{getpass.getuser()}")
            print("Paused: no scheduled job runs until resumed." if args.command == "pause" else "Resumed.")
            return 0
        month = costs.month_key(costs.utcnow())
        cap = services.settings.monthly_spend_cap_usd
        print(f"Paused: {'yes' if state.is_paused(session) else 'no'}")
        print(f"Jobs enabled (RUN_JOBS): {'yes' if services.settings.run_jobs else 'no'}")
        print(f"Email: {'sent through Resend' if services.settings.mail_backend == 'resend' else 'written to a folder, not sent'}")
        print(f"Spend {month}: ${costs.month_to_date(session, month):.2f} of " + (costs.usd(cap) if cap else "no cap set"))
        for run in session.scalars(select(JobRun).order_by(JobRun.started_at.desc()).limit(10)):
            print(f"  {run.run_date} {run.job}: {run.status}. {run.detail or ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
