"""From the day's pick to an approved script (PLAN.md, Topic 4).

Every worker tick, process_picks():
  1. claims today's picked idea: a piece row (one per idea, unique), status
     waiting. Claiming is free, so it happens even while the engine is paused
     or at the spend cap: a pick is never lost at midnight.
  2. unless paused, makes each waiting piece. Each is moved from waiting to
     scripting in one conditional update before anything is paid for, so two
     workers or a retry never write the same script twice.

  reel   the structured script, through the compliance gate (script.py):
         passed -> scripted (rendering is the next step); cannot be told
         with a template we have -> no_template; failed 3 times -> failed.
  image  no image templates yet -> no_template.

Back to waiting: the spend cap (until it allows), or a passing outage at
Anthropic (up to MAX_ATTEMPTS tries). A piece still waiting MAX_WAIT after
its day, or stuck in scripting STUCK_AFTER after its last paid call (the
worker stopped mid-run), is failed. no_template and failed tell Kenneth, the
founder and marketing, so the day is never silently without a post.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from .. import notices, state
from ..costs import SpendCapReached
from ..knowledge import load_knowledge_base
from ..llm import Claude
from ..models import FAILED, NO_TEMPLATE, SCRIPTED, SCRIPTING, WAITING, DayPick, Idea, Piece, utcnow
from ..schedule import today as central_today
from ..services import Services
from .script import links_for, write_script
from .templates import REEL_TEMPLATES

log = logging.getLogger(__name__)

# Longer than the worst single call: the SDK's 10 minute timeout, tried 4 times.
STUCK_AFTER = timedelta(minutes=60)
MAX_WAIT = timedelta(days=3)  # a post this late is no longer the day's post
MAX_ATTEMPTS = 3  # tries through passing outages at Anthropic


def process_picks(services: Services, client=None, now: datetime | None = None) -> list[str]:
    settings = services.settings
    if not (settings.run_jobs and settings.ideas_enabled and settings.content_enabled):
        return []
    moment = now or utcnow()
    with services.sessions() as session:
        _claim_todays_picks(session, central_today(moment), moment)
        if state.is_paused(session):
            return []
        _fail_stuck(services, session, moment)
        _fail_overdue(services, session, central_today(moment))
        waiting = session.scalars(select(Piece.id).where(Piece.status == WAITING).order_by(Piece.id)).all()
    results = []
    for piece_id in waiting:
        try:
            line = _make(services, client, piece_id, now)
        except SpendCapReached as exc:
            results.append(f"Piece {piece_id} waits: {exc}")
            break
        if line:
            results.append(line)
    return results


def _claim_todays_picks(session, today, moment: datetime) -> None:
    picks = session.scalars(
        select(DayPick).outerjoin(Piece, Piece.idea_id == DayPick.idea_id)
        .where(DayPick.run_date == today, Piece.id.is_(None))
    ).all()
    for pick in picks:
        idea = session.get(Idea, pick.idea_id)
        session.add(Piece(idea_id=pick.idea_id, run_date=pick.run_date, format=idea.format, status=WAITING,
                          created_at=moment, updated_at=moment))
        try:
            session.commit()
        except IntegrityError:  # another worker claimed it first
            session.rollback()


def _make(services: Services, client, piece_id: int, now: datetime | None) -> str | None:
    moment = now or utcnow()
    with services.sessions() as session:
        claimed = session.execute(  # waiting to scripting, only if still waiting: never twice
            update(Piece).where(Piece.id == piece_id, Piece.status == WAITING)
            .values(status=SCRIPTING, updated_at=moment, attempts=Piece.attempts + 1)
        ).rowcount
        session.commit()
        if claimed != 1:
            return None
        piece = session.get(Piece, piece_id)
        idea = session.get(Idea, piece.idea_id)
        template = REEL_TEMPLATES[0] if idea.format == "reel" and REEL_TEMPLATES else None
        if template is None:
            reason = f"There is no {idea.format} template yet."
            _no_template(services, session, piece, idea, reason)
            return f"Piece {piece.id}: {reason}"
        piece.template = template.id
        session.commit()

        def alive() -> None:  # before each paid call, so a long run is not taken for a stuck one
            with services.sessions() as s:
                s.execute(update(Piece).where(Piece.id == piece_id, Piece.status == SCRIPTING).values(updated_at=utcnow()))
                s.commit()

        try:
            kb = load_knowledge_base(services.settings.knowledge_base_path)
            links = links_for(piece.run_date, idea.stream, template, piece.id)
            outcome = write_script(Claude(services, client), kb, idea, template, links, alive)
        except SpendCapReached:
            _back_to_waiting(session, piece, "Waiting: the monthly spend cap is reached.", count_attempt=False)
            raise
        except Exception as exc:
            if _passing(exc) and piece.attempts < MAX_ATTEMPTS:
                log.warning("Piece %s: a passing error, tried again on a later tick: %s", piece.id, exc)
                _back_to_waiting(session, piece, f"Will try again: {type(exc).__name__}: {exc}")
                return f"Piece {piece.id} will be tried again: {exc}"
            log.exception("Piece %s failed", piece.id)
            _failed(services, session, piece, idea, f"{type(exc).__name__}: {exc}")
            return f"Piece {piece.id} failed: {exc}"
        values = {"gate_notes": "\n".join(outcome.notes), "updated_at": utcnow()}
        if outcome.script is not None:
            values["script"] = json.dumps(outcome.script.as_json(), ensure_ascii=False)
        if outcome.status == "passed":
            values.update(status=SCRIPTED, detail=None, variables=json.dumps(outcome.variables, ensure_ascii=False),
                          captions=json.dumps(outcome.captions, ensure_ascii=False))
        written = session.execute(  # only if nobody failed it meanwhile as stuck
            update(Piece).where(Piece.id == piece_id, Piece.status == SCRIPTING).values(**values)
        ).rowcount
        session.commit()
        session.refresh(piece)
        if written != 1:
            log.warning("Piece %s finished after it was failed as stuck; left failed", piece_id)
            return f"Piece {piece_id} finished too late: it had already been reported as failed."
        if outcome.status == "passed":
            return f"Piece {piece.id}: script for \"{idea.title}\" passed the compliance gate."
        if outcome.status == "no_fit":
            _no_template(services, session, piece, idea, f"It does not fit the {template.id} reel: {outcome.reason}")
            return f"Piece {piece.id}: does not fit {template.id}."
        _failed(services, session, piece, idea, outcome.reason)
        return f"Piece {piece.id}: {outcome.reason}"


def _passing(exc: Exception) -> bool:
    """An outage worth trying again on a later tick: no connection, a timeout, overloaded, a server error."""
    try:
        import anthropic
    except ImportError:  # pragma: no cover
        return False
    if isinstance(exc, anthropic.APIConnectionError):  # timeouts included
        return True
    return isinstance(exc, anthropic.APIStatusError) and (exc.status_code >= 500 or exc.status_code == 429)


def _back_to_waiting(session, piece: Piece, detail: str, count_attempt: bool = True) -> None:
    piece.status, piece.detail, piece.updated_at = WAITING, detail, utcnow()
    if not count_attempt:
        piece.attempts -= 1
    session.commit()


def _recipients(services: Services) -> list[str]:
    return list(dict.fromkeys(services.settings.alert_recipients + services.settings.marketing_emails))


def _no_template(services: Services, session, piece: Piece, idea: Idea, reason: str) -> None:
    piece.status, piece.detail, piece.updated_at = NO_TEMPLATE, reason[:2000], utcnow()
    session.commit()
    notices.notify_once(
        session, services.mailer, key=f"piece-no-template:{piece.id}", recipients=_recipients(services),
        subject=f"No post made: \"{idea.title}\" needs a template we do not have yet",
        text=(f"The idea picked on {piece.run_date:%a %d %b}, \"{idea.title}\" ({idea.format}), was not made. {reason}\n\n"
              "Nothing goes to the founder for approval for it unless someone makes this post by hand."),
    )


def _failed(services: Services, session, piece: Piece, idea: Idea, reason: str) -> None:
    piece.status, piece.detail, piece.updated_at = FAILED, reason[:2000], utcnow()
    session.commit()
    notes = f"\n\nWhat the compliance gate said:\n{piece.gate_notes}" if piece.gate_notes else ""
    notices.notify_once(
        session, services.mailer, key=f"piece-failed:{piece.id}", recipients=_recipients(services),
        subject=f"No post made: \"{idea.title}\" could not be made",
        text=(f"The idea picked on {piece.run_date:%a %d %b}, \"{idea.title}\", was not made. {reason}{notes}\n\n"
              "Nothing goes to the founder for approval for it unless someone makes this post by hand."),
    )


def _aware(moment: datetime, like: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=like.tzinfo)  # SQLite drops the time zone


def _fail_stuck(services: Services, session, now: datetime) -> None:
    for piece in session.scalars(select(Piece).where(Piece.status == SCRIPTING)).all():
        if now - _aware(piece.updated_at, now) >= STUCK_AFTER:
            idea = session.get(Idea, piece.idea_id)
            _failed(services, session, piece, idea, "Interrupted: the worker stopped while writing the script.")


def _fail_overdue(services: Services, session, today) -> None:
    for piece in session.scalars(select(Piece).where(Piece.status == WAITING)).all():
        if today - piece.run_date >= MAX_WAIT:
            idea = session.get(Idea, piece.idea_id)
            why = piece.detail or "The engine was paused."
            _failed(services, session, piece, idea, f"It waited {MAX_WAIT.days} days and was not made. {why}")
