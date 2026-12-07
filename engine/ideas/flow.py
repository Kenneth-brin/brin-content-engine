"""The ideas day (PLAN.md, Topic 3).

  08:00  morning(): ideas from today's research, through the compliance gate,
         emailed to marketing with a personal "Create this" link per idea and
         a "Suggest something" link. Thin days are filled with banked ideas,
         then evergreen ones. At least 3 are sent when 3 pass; none is sent if
         none passes (and Kenneth and the founder are told).
  ticks  process_suggestions(): a suggestion becomes 3 new ideas by email,
         at most 3 suggestion rounds a day, only until the day's idea is picked.
  12:00  reminder(): if nothing is picked yet.
  15:00  cutoff(): nothing picked, so the top idea of the latest set is chosen.
Picking is first come, first served: day_picks has one row per day.
Unpicked ideas are banked and may be offered again while their evidence is recent.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import notices, state
from ..costs import SpendCapReached
from ..knowledge import load_knowledge_base
from ..llm import Claude
from ..models import (
    AUTO_PICKED, BANKED, DROPPED, EMPTY, FAILED, MORNING, PICKED, PROPOSED, QUEUED, SENT, SUGGESTION,
    DayPick, Idea, IdeaBatch, utcnow,
)
from ..schedule import today as central_today
from ..services import Services
from . import emails, links
from .gate import automatic_problems
from .generate import Prepared, banked_ideas, draft_ideas

log = logging.getLogger(__name__)

WANT_MORNING = 5
MIN_IDEAS = 3
WANT_SUGGESTION = 3
MAX_SUGGESTIONS_PER_DAY = 3
SUGGESTION_MIN, SUGGESTION_MAX = 10, 1000
CUTOFF_PICKER = "the 3 PM cutoff"


# ---------------------------------------------------------------- the scheduled steps


def morning(services: Services, today: date, job_run_id: int | None = None, client=None) -> str:
    settings = services.settings
    if not settings.ideas_enabled:
        return "Ideas are off (IDEAS_ENABLED is not 1)."
    with services.sessions() as session:
        if session.scalar(select(IdeaBatch.id).where(IdeaBatch.run_date == today, IdeaBatch.kind == MORNING)):
            return "Today's ideas were already sent."
    kb = load_knowledge_base(settings.knowledge_base_path)
    claude = Claude(services, client, run_id=job_run_id)
    try:
        with services.sessions() as session:
            prepared, dropped = draft_ideas(claude, kb, session, today, WANT_MORNING)
            if len(prepared) < MIN_IDEAS:  # a thin day: banked ideas whose evidence is still recent
                for banked in banked_ideas(session, today, WANT_MORNING - len(prepared)):
                    if not automatic_problems(banked.draft):  # the rules may have changed since
                        prepared.append(banked)
    except SpendCapReached as exc:
        return f"Ideas skipped: {exc}"
    return _save_and_send(services, today, MORNING, prepared, dropped, None, None)


def reminder(services: Services, today: date) -> str:
    if not services.settings.ideas_enabled:
        return "Ideas are off."
    with services.sessions() as session:
        if session.get(DayPick, today):
            return "Already picked: no reminder needed."
        ideas = _open_ideas(session, today)
        if not ideas:
            return "No ideas were sent today: no reminder."
        batch_id = ideas[0].batch_id
        sent = _email_everyone(services, session, today, batch_id, ideas, reminder=True)
    return f"Reminder sent to {sent} recipient(s)."


def cutoff(services: Services, today: date) -> str:
    if not services.settings.ideas_enabled:
        return "Ideas are off."
    with services.sessions() as session:
        existing = session.get(DayPick, today)
        if existing is None:
            ideas = _open_ideas(session, today)
            if not ideas:
                return "No ideas today: nothing to choose."
            top = ideas[0]
            if not _claim(session, today, top, CUTOFF_PICKER, automatic=True):
                existing = session.get(DayPick, today)  # someone picked in the same moment
            else:
                _bank_the_rest(session, today)
                rendered = emails.auto_pick_email(today, top)
                _send(services, services.settings.marketing_emails, rendered, f"auto-pick:{today}")
                return f"No pick by 3 PM: chose idea {top.id}, \"{top.title}\"."
        _bank_the_rest(session, today)
        return f"Already picked by {existing.picked_by}."


def process_suggestions(services: Services, client=None, now: datetime | None = None) -> list[str]:
    """Turn queued suggestions into new ideas. Called on every worker tick."""
    settings = services.settings
    if not (settings.run_jobs and settings.ideas_enabled):
        return []
    now = now or utcnow()
    today = central_today(now)
    with services.sessions() as session:
        if state.is_paused(session):
            return []
        queued = session.scalars(select(IdeaBatch).where(IdeaBatch.status == QUEUED).order_by(IdeaBatch.id)).all()
        jobs = [(b.id, b.run_date, b.suggestion, b.requested_by) for b in queued]
    results = []
    for batch_id, run_date, suggestion, requested_by in jobs:
        with services.sessions() as session:
            batch = session.get(IdeaBatch, batch_id)
            if run_date != today or now >= links.cutoff_at(run_date) or session.get(DayPick, run_date):
                batch.status, batch.detail = EMPTY, "Not made: the day's idea was already picked or the cutoff passed."
                session.commit()
                results.append(batch.detail)
                continue
        kb = load_knowledge_base(settings.knowledge_base_path)
        try:
            with services.sessions() as session:
                prepared, dropped = draft_ideas(Claude(services, client), kb, session, today, WANT_SUGGESTION, suggestion)
        except SpendCapReached as exc:
            results.append(f"Suggestion {batch_id} waits: {exc}")
            break
        except Exception as exc:  # recorded on the batch; the next suggestion still goes ahead
            log.exception("Suggestion %s failed", batch_id)
            with services.sessions() as session:
                batch = session.get(IdeaBatch, batch_id)
                batch.status, batch.detail = FAILED, f"{type(exc).__name__}: {exc}"[:1000]
                session.commit()
            results.append(f"Suggestion {batch_id} failed: {exc}")
            continue
        results.append(_save_and_send(services, today, SUGGESTION, prepared, dropped, suggestion, requested_by, batch_id))
    return results


# ---------------------------------------------------------------- the pages' actions


@dataclass
class PickResult:
    status: str  # picked, already, closed, invalid
    idea: Idea | None = None
    picked_by: str | None = None
    picked_title: str | None = None


def view_pick(services: Services, token: str, now: datetime | None = None) -> PickResult:
    now = now or utcnow()
    with services.sessions() as session:
        link = links.find(session, token, links.PICK)
        if link is None:
            return PickResult("invalid")
        idea = session.get(Idea, link.idea_id)
        batch = session.get(IdeaBatch, link.batch_id)
        pick = session.get(DayPick, batch.run_date)
        if pick is not None:
            chosen = session.get(Idea, pick.idea_id)
            return PickResult("already", idea, pick.picked_by, chosen.title if chosen else None)
        if links.expired(link, now):
            return PickResult("closed", idea)
        return PickResult("open", idea)


def pick(services: Services, token: str, now: datetime | None = None) -> PickResult:
    now = now or utcnow()
    with services.sessions() as session:
        link = links.find(session, token, links.PICK)
        if link is None:
            return PickResult("invalid")
        idea = session.get(Idea, link.idea_id)
        day = session.get(IdeaBatch, link.batch_id).run_date
        if session.get(DayPick, day) is None and links.expired(link, now):
            return PickResult("closed", idea)
        if idea.status != PROPOSED or not _claim(session, day, idea, link.recipient, automatic=False):
            pick_row = session.get(DayPick, day)
            chosen = session.get(Idea, pick_row.idea_id) if pick_row else None
            return PickResult("already", idea, pick_row.picked_by if pick_row else None, chosen.title if chosen else None)
        link.used_at = now
        _bank_the_rest(session, day)
        session.commit()
        return PickResult("picked", idea, link.recipient, idea.title)


@dataclass
class SuggestResult:
    status: str  # open, queued, picked, closed, limit, invalid, too_short, too_long
    rounds_left: int = 0


def view_suggest(services: Services, token: str, now: datetime | None = None) -> SuggestResult:
    return _suggest(services, token, None, now or utcnow())


def suggest(services: Services, token: str, text: str, now: datetime | None = None) -> SuggestResult:
    return _suggest(services, token, " ".join((text or "").split()), now or utcnow())


def _suggest(services: Services, token: str, text: str | None, now: datetime) -> SuggestResult:
    with services.sessions() as session:
        link = links.find(session, token, links.SUGGEST)
        if link is None:
            return SuggestResult("invalid")
        day = session.get(IdeaBatch, link.batch_id).run_date
        if session.get(DayPick, day):
            return SuggestResult("picked")
        if links.expired(link, now):
            return SuggestResult("closed")
        used = len(session.scalars(select(IdeaBatch.id).where(IdeaBatch.run_date == day, IdeaBatch.kind == SUGGESTION)).all())
        left = MAX_SUGGESTIONS_PER_DAY - used
        if left <= 0:
            return SuggestResult("limit")
        if text is None:
            return SuggestResult("open", left)
        if len(text) < SUGGESTION_MIN:
            return SuggestResult("too_short", left)
        if len(text) > SUGGESTION_MAX:
            return SuggestResult("too_long", left)
        session.add(IdeaBatch(run_date=day, kind=SUGGESTION, suggestion=text, requested_by=link.recipient, status=QUEUED))
        session.commit()
        return SuggestResult("queued", left - 1)


# ---------------------------------------------------------------- helpers


def _open_ideas(session, day: date) -> list[Idea]:
    """The ideas still on offer today: the latest sent set's first, in rank order."""
    return session.scalars(
        select(Idea).join(IdeaBatch)
        .where(IdeaBatch.run_date == day, IdeaBatch.status == SENT, Idea.status == PROPOSED)
        .order_by(IdeaBatch.id.desc(), Idea.rank)
    ).all()


def _claim(session, day: date, idea: Idea, by: str, automatic: bool) -> bool:
    """Record the day's pick. False when another pick got there first."""
    session.add(DayPick(run_date=day, idea_id=idea.id, picked_by=by, automatic=automatic))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return False
    idea.status = AUTO_PICKED if automatic else PICKED
    session.commit()
    return True


def _bank_the_rest(session, day: date) -> None:
    for idea in session.scalars(select(Idea).join(IdeaBatch).where(IdeaBatch.run_date == day, Idea.status == PROPOSED)):
        idea.status = BANKED
    session.commit()


def _save_and_send(
    services: Services, today: date, kind: str, prepared: list[Prepared], dropped, suggestion, requested_by, batch_id=None,
) -> str:
    with services.sessions() as session:
        if batch_id is None:
            batch = IdeaBatch(run_date=today, kind=kind, suggestion=suggestion, requested_by=requested_by, status=QUEUED)
            session.add(batch)
            session.flush()
        else:
            batch = session.get(IdeaBatch, batch_id)
        ideas = []
        for rank, p in enumerate(prepared, start=1):
            d = p.draft
            idea = Idea(
                batch_id=batch.id, rank=rank, title=d.title, format=d.format, stream=d.stream, hook=d.hook, angle=d.angle,
                cta=d.cta, label=p.label, cluster_id=d.theme_id, evidence_summary=p.summary, sources=p.sources,
                newest_evidence_on=p.newest, status=PROPOSED, gate_notes="\n".join(d.notes) or None,
                banked_from_id=p.banked_from_id,
            )
            session.add(idea)
            ideas.append(idea)
        for d in dropped:
            session.add(Idea(
                batch_id=batch.id, rank=0, title=d.title, format=d.format, stream=d.stream, hook=d.hook, angle=d.angle,
                cta=d.cta, label="dropped", cluster_id=d.theme_id, evidence_summary="", sources="[]", status=DROPPED,
                gate_notes="\n".join(d.notes),
            ))
        summary = f"{len(ideas)} idea(s) passed the gate, {len(dropped)} dropped."
        if not ideas:
            batch.status, batch.detail = EMPTY, summary
            session.commit()
            notices.notify_once(
                session, services.mailer, key=f"ideas-empty:{today}:{batch.id}", recipients=services.settings.alert_recipients,
                subject="Content engine: no ideas passed the compliance gate",
                text=f"No idea passed the compliance gate for {today} ({kind}), so nothing was emailed. {summary}",
            )
            return f"Nothing sent: {summary}"
        session.commit()
        sent = _email_everyone(services, session, today, batch.id, ideas, reminder=False, suggestion=suggestion)
        batch.status, batch.sent_at, batch.detail = SENT, utcnow(), summary
        session.commit()
    if sent == 0:
        raise RuntimeError(f"The ideas email could not be sent to anyone. {summary}")
    return f"Sent {len(ideas)} idea(s) to {sent} recipient(s). {summary}"


def _email_everyone(services, session, day, batch_id, ideas, reminder: bool, suggestion: str | None = None) -> int:
    """One email per marketing recipient, each with their own links. Returns how many went."""
    base = services.settings.public_base_url
    sent = 0
    for recipient in services.settings.marketing_emails:
        picks = [links.make_link(session, purpose=links.PICK, batch_id=batch_id, recipient=recipient, day=day, idea_id=i.id)
                 for i in ideas]
        suggest = links.make_link(session, purpose=links.SUGGEST, batch_id=batch_id, recipient=recipient, day=day)
        session.commit()
        pick_urls = [f"{base}/pick/{t}" for t in picks]
        suggest_url = f"{base}/suggest/{suggest}"
        rendered = (emails.reminder_email(day, ideas, pick_urls, suggest_url) if reminder
                    else emails.ideas_email(day, ideas, pick_urls, suggest_url, suggestion))
        if _send(services, [recipient], rendered, None):
            sent += 1
    return sent


def _send(services: Services, to: list[str], rendered: emails.Rendered, once_key: str | None) -> bool:
    from ..mailer import Email

    if not to:
        return False
    try:
        services.mailer.send(Email(to=to, subject=rendered.subject, text=rendered.text, html=rendered.html, once_key=once_key))
        return True
    except Exception:
        log.exception("Email not sent: %s", rendered.subject)
        return False
