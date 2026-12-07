"""The worker: Procrastinate runs the tick every 5 minutes.

Started by start.sh only when RUN_JOBS=1:
    python -m procrastinate --app=engine.worker.app worker

The queue lives in Postgres (Supabase). On SQLite there is no queue, so the
app gets an in-memory stand-in that is only good for tests; use
`python -m engine tick` to run due jobs by hand on a laptop.
"""

from __future__ import annotations

import logging

from procrastinate import App, PsycopgConnector
from procrastinate.testing import InMemoryConnector

from .config import database_url_from_env, procrastinate_conninfo
from .ideas.flow import process_suggestions
from .jobs import JOBS, SLOTS
from .models import utcnow
from .schedule import run_due
from .services import get_services

log = logging.getLogger(__name__)


def _connector():
    conninfo = procrastinate_conninfo(database_url_from_env())
    if conninfo is None:
        return InMemoryConnector()
    return PsycopgConnector(conninfo=conninfo)


app = App(connector=_connector())


@app.periodic(cron="*/5 * * * *", periodic_id="tick")
@app.task(name="tick", queueing_lock="tick")
def tick(timestamp: int) -> None:
    # The real time, not the tick's scheduled time: a tick that waited in the
    # queue behind a long job must see that its slots' windows may have closed.
    services = get_services()
    for run in run_due(services, SLOTS, JOBS, now=utcnow()):
        log.info("Job %s for %s: %s. %s", run.job, run.run_date, run.status, run.detail or "")
    try:  # suggestions from the ideas email, checked every tick rather than once a day
        for line in process_suggestions(services):
            log.info("Suggestion: %s", line)
    except Exception:  # a failure here must not stop the next tick
        log.exception("Processing suggestions failed")
