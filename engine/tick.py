"""One tick: everything the worker does every 5 minutes. `python -m engine tick` runs the same."""

from __future__ import annotations

import logging
from datetime import datetime

from .content.flow import process_picks, process_renders
from .content.handoff import process_handoffs
from .content.tracking import process_tracking
from .ideas.flow import process_suggestions
from .jobs import JOBS, SLOTS
from .schedule import run_due
from .services import Services

log = logging.getLogger(__name__)


def run_tick(services: Services, now: datetime) -> list[str]:
    """The scheduled jobs that are due, then the suggestions, what the poster did with earlier posts, the day's
    pick, its render and its hand-off. One failing part never stops the others or the next tick. Returns a line per
    thing done."""
    lines = [f"{run.job} {run.run_date}: {run.status}. {run.detail or ''}".rstrip()
             for run in run_due(services, SLOTS, JOBS, now=now)]
    # Following the poster first: a rejection read now is remade, rendered and handed back in the same tick.
    steps = (("Suggestion", process_suggestions), ("Poster", process_tracking), ("Piece", process_picks),
             ("Render", process_renders), ("Hand-off", process_handoffs))
    for name, step in steps:
        try:
            lines += [f"{name}: {line}" for line in step(services)]
        except Exception:
            log.exception("%s processing failed", name)
            lines.append(f"{name}: processing failed (see the log).")
    return lines
