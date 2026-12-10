"""What the dashboard shows, as plain JSON-ready dicts. Reading only, apart from the pause switch.

Every number comes from the database the engine itself uses, so the dashboard and the emails
can never disagree.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import and_, func, not_, or_, select

from .. import costs, state
from ..models import (
    DROPPED, FAILED, HANDING_OFF, NO_TEMPLATE, NOT_POSTED, POSTED, READING_FEEDBACK, REJECTED, RENDERED, RENDERING,
    SCRIPTED, SCRIPTING, WAITING, WITH_MARKETING, WITH_POSTER, WITHDRAWN, DayPick, EngineState, Idea, IdeaBatch,
    JobRun, Notice, Piece, UsageEntry,
)
from ..content.render import RenderError, _run, command_line
from ..schedule import today as central_today
from ..services import Services
from .withdraw import can_withdraw

STATUS_LABELS = {
    WAITING: "Waiting to start",
    SCRIPTING: "Writing the script",
    SCRIPTED: "Script ready",
    RENDERING: "Rendering",
    RENDERED: "Rendered",
    HANDING_OFF: "Sending to the poster",
    WITH_POSTER: "With the founder",
    POSTED: "Posted",
    REJECTED: "Rejected",
    READING_FEEDBACK: "Reading the feedback",
    WITH_MARKETING: "With marketing",
    NOT_POSTED: "Not posted",
    WITHDRAWN: "Withdrawn",
    NO_TEMPLATE: "No template yet",
    FAILED: "Failed",
}
# Where a piece stands, for grouping and colour: being made, waiting on a person, or finished.
MAKING = {WAITING, SCRIPTING, SCRIPTED, RENDERING, RENDERED, HANDING_OFF, READING_FEEDBACK}
WITH_PEOPLE = {WITH_POSTER, REJECTED, WITH_MARKETING}
STAGES = {**{s: "making" for s in MAKING}, **{s: "with_people" for s in WITH_PEOPLE},
          POSTED: "done", NOT_POSTED: "stopped", WITHDRAWN: "stopped", NO_TEMPLATE: "stopped", FAILED: "stopped"}

# Notices that are news, not alerts: emails to marketing and the weekly summary. The "-detail"
# notices repeat a failure's plain email with technical details, so the plain one is enough.
NEWS_KEYS = ("piece-sent:", "piece-remaking:", "piece-turned-down:", "weekly-summary:")
ALERT_DAYS = 14  # one-off emails are never resolved, so only recent ones are shown

RECENT_PIECES = 20
NEWEST_FIRST = (Piece.run_date.desc(), Piece.id.desc())  # by the day picked, not the row number
RECENT_RUNS = 15
OPEN_ALERTS = 10
MAX_DETAIL = 600


def _when(moment: datetime | date | None) -> str | None:
    if moment is None:
        return None
    if isinstance(moment, datetime) and moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)  # SQLite drops the zone
    return moment.isoformat()


def _money(amount: Decimal | None) -> float | None:
    return None if amount is None else float(round(Decimal(amount), 4))


def _json(value: str | None):
    if not value:
        return None
    try:
        return json.loads(value)
    except ValueError:
        return None


def _short(value: str | None) -> str | None:
    return None if value is None else value[:MAX_DETAIL]


def _piece_row(piece: Piece, idea: Idea) -> dict:
    return {
        "id": piece.id, "title": idea.title, "format": piece.format, "template": piece.template,
        "status": piece.status, "status_label": STATUS_LABELS.get(piece.status, piece.status),
        "stage": STAGES.get(piece.status, "making"), "revision": piece.revision,
        "picked_on": _when(piece.run_date), "updated_at": _when(piece.updated_at),
        "handed_off_at": _when(piece.handed_off_at), "posted_at": _when(piece.posted_at),
        "can_withdraw": can_withdraw(piece.status),
    }


def overview(services: Services, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    settings = services.settings
    day = central_today(now)
    month = costs.month_key(now)
    with services.sessions() as session:
        spent = costs.month_to_date(session, month)
        by_step = session.execute(
            select(UsageEntry.step, func.sum(UsageEntry.cost_usd)).where(UsageEntry.month == month)
            .group_by(UsageEntry.step).order_by(func.sum(UsageEntry.cost_usd).desc())
        ).all()
        by_day: dict[str, Decimal] = {}
        for created, cost in session.execute(
                select(UsageEntry.created_at, UsageEntry.cost_usd).where(UsageEntry.month == month)):
            key = central_today(created if created.tzinfo else created.replace(tzinfo=timezone.utc)).isoformat()
            by_day[key] = by_day.get(key, Decimal(0)) + Decimal(cost)

        pause = session.get(EngineState, state.PAUSED)
        batches = session.scalars(select(IdeaBatch).where(IdeaBatch.run_date == day).order_by(IdeaBatch.slot)).all()
        ideas = session.execute(
            select(Idea, IdeaBatch.slot).join(IdeaBatch).where(IdeaBatch.run_date == day, Idea.status != DROPPED)
            .order_by(IdeaBatch.slot, Idea.rank)
        ).all()
        pick = session.get(DayPick, day)
        picked = session.get(Idea, pick.idea_id) if pick else None
        pieces = session.execute(
            select(Piece, Idea).join(Idea, Piece.idea_id == Idea.id).order_by(*NEWEST_FIRST).limit(RECENT_PIECES)
        ).all()
        alerts = session.scalars(
            select(Notice).where(and_(
                Notice.resolved_at.is_(None), Notice.opened_at >= now - timedelta(days=ALERT_DAYS),
                not_(Notice.key.like("%-detail:%")), *(not_(Notice.key.startswith(k)) for k in NEWS_KEYS),
            )).order_by(Notice.opened_at.desc()).limit(OPEN_ALERTS)
        ).all()
        runs = session.scalars(select(JobRun).order_by(JobRun.started_at.desc()).limit(RECENT_RUNS)).all()
        heartbeat = session.scalar(select(JobRun).where(JobRun.job == "heartbeat").order_by(JobRun.started_at.desc()))

        cap = settings.monthly_spend_cap_usd
        return {
            "now": _when(now),
            "today": day.isoformat(),
            "engine": {
                "paused": pause is not None and pause.value == "1",
                "paused_changed_at": _when(pause.updated_at) if pause else None,
                "paused_changed_by": pause.updated_by if pause else None,
                "jobs_on": settings.run_jobs,
                "research_on": bool(settings.research_options),
                "ideas_on": settings.ideas_enabled,
                "content_on": settings.content_enabled,
                "drive_ready": settings.drive_ready,
                "email_on": settings.mail_backend == "resend",
                "last_heartbeat": _when(heartbeat.started_at) if heartbeat else None,
            },
            "spend": {
                "month": month,
                "spent": _money(spent),
                "cap": _money(cap),
                "share": None if not cap else float(round(spent / cap, 4)),
                "by_step": [{"step": step, "spent": _money(total)} for step, total in by_step],
                "by_day": [{"day": d, "spent": _money(v)} for d, v in sorted(by_day.items())],
            },
            "ideas": {
                "batches": [{"kind": b.kind, "status": b.status, "sent_at": _when(b.sent_at),
                             "suggestion": b.suggestion} for b in batches],
                "list": [{"id": i.id, "title": i.title, "format": i.format, "label": i.label, "rank": i.rank,
                          "status": i.status, "from_suggestion": slot > 0, "hook": i.hook} for i, slot in ideas],
                "pick": None if pick is None else {
                    "idea_id": pick.idea_id, "title": picked.title if picked else None, "by": pick.picked_by,
                    "automatic": pick.automatic, "at": _when(pick.picked_at)},
            },
            "pieces": [_piece_row(p, i) for p, i in pieces],
            "alerts": [{"subject": n.subject, "opened_at": _when(n.opened_at), "times_seen": n.times_seen,
                        "sent": n.sent_at is not None} for n in alerts],
            "runs": [{"job": r.job, "run_date": _when(r.run_date), "status": r.status, "started_at": _when(r.started_at),
                      "finished_at": _when(r.finished_at), "detail": _short(r.detail)} for r in runs],
        }


def posts(services: Services, limit: int = 50, before: int | None = None) -> dict:
    limit = max(1, min(limit, 100))
    with services.sessions() as session:
        query = select(Piece, Idea).join(Idea, Piece.idea_id == Idea.id).order_by(*NEWEST_FIRST).limit(limit + 1)
        pivot = session.get(Piece, before) if before is not None else None
        if pivot is not None:  # the posts after this one in the same order
            query = query.where(or_(Piece.run_date < pivot.run_date,
                                    and_(Piece.run_date == pivot.run_date, Piece.id < pivot.id)))
        rows = session.execute(query).all()
        items = [_piece_row(p, i) for p, i in rows[:limit]]
        return {"items": items, "next_before": items[-1]["id"] if len(rows) > limit else None}


def media_path(services: Services, piece: Piece) -> Path | None:
    """The rendered file, only if it is still on this server and inside the renders folder."""
    if not piece.video_path:
        return None
    root = Path(services.settings.renders_dir).resolve()
    path = Path(piece.video_path).resolve()
    if root not in path.parents or not path.is_file():
        return None
    return path


def post(services: Services, piece_id: int) -> dict | None:
    with services.sessions() as session:
        row = session.execute(select(Piece, Idea).join(Idea, Piece.idea_id == Idea.id).where(Piece.id == piece_id)).first()
        if row is None:
            return None
        piece, idea = row
        return {
            **_piece_row(piece, idea),
            "idea": {"id": idea.id, "title": idea.title, "hook": idea.hook, "angle": idea.angle, "cta": idea.cta,
                     "label": idea.label, "evidence": idea.evidence_summary, "sources": _json(idea.sources) or []},
            "script": _json(piece.script),
            "captions": _json(piece.captions),
            "qa": _json(piece.qa),
            "gate_notes": piece.gate_notes,
            "feedback": piece.feedback,
            "detail": piece.detail,
            "created_at": _when(piece.created_at),
            "rendered_at": _when(piece.rendered_at),
            "media": None if media_path(services, piece) is None else {
                "type": "video/mp4" if piece.format == "reel" else "image/jpeg"},
            "drive_folder_url": (f"https://drive.google.com/drive/folders/{piece.drive_folder_id}"
                                 if piece.drive_folder_id else None),
        }


def media(services: Services, piece_id: int) -> tuple[Path, str] | None:
    with services.sessions() as session:
        piece = session.get(Piece, piece_id)
        if piece is None:
            return None
        path = media_path(services, piece)
        if path is None:
            return None
        return path, ("video/mp4" if path.suffix == ".mp4" else "image/jpeg")


MAX_WEEKS = 26


def weeks(services: Services, count: int = 8, now: datetime | None = None) -> dict:
    """The posts of the last `count` weeks (Monday to Sunday, US Central, by the day they were picked),
    newest week first, with what the founder said about them."""
    count = max(1, min(count, MAX_WEEKS))
    day = central_today(now or datetime.now(timezone.utc))
    this_monday = day - timedelta(days=day.weekday())
    first = this_monday - timedelta(weeks=count - 1)
    with services.sessions() as session:
        rows = session.execute(
            select(Piece, Idea).join(Idea, Piece.idea_id == Idea.id).where(Piece.run_date >= first)
            .order_by(Piece.run_date, Piece.id)
        ).all()
        grouped: dict[date, list[dict]] = {first + timedelta(weeks=n): [] for n in range(count)}
        for piece, idea in rows:
            monday = piece.run_date - timedelta(days=piece.run_date.weekday())
            if monday in grouped:
                grouped[monday].append({**_piece_row(piece, idea), "feedback": piece.feedback,
                                        "has_media": media_path(services, piece) is not None})
    out = []
    for monday in sorted(grouped, reverse=True):
        posts = grouped[monday]
        out.append({
            "start": monday.isoformat(), "end": (monday + timedelta(days=6)).isoformat(),
            "this_week": monday == this_monday, "posts": posts,
            "counts": {stage: sum(1 for p in posts if p["stage"] == stage)
                       for stage in ("making", "with_people", "done", "stopped")},
        })
    return {"weeks": out}


log = logging.getLogger(__name__)
THUMB_AT_S = "3"  # seconds into a reel: past the opening, on its first card
THUMB_WIDTH = 540


def _frame(video: Path, out: Path) -> None:
    """One frame of the reel as a small JPG, written whole or not at all."""
    part = out.with_name(f"{out.stem}.{uuid.uuid4().hex}.part.jpg")
    try:
        made = _run([*command_line("ffmpeg"), "-v", "error", "-y", "-ss", THUMB_AT_S, "-i", str(video), "-frames:v", "1",
                     "-vf", f"scale={THUMB_WIDTH}:-2", "-q:v", "4", str(part)], video.parent, 60)
        if made.returncode == 0 and part.is_file():
            part.replace(out)
    except RenderError:
        log.warning("No thumbnail for %s", video.name)
    finally:
        part.unlink(missing_ok=True)


def thumbnail(services: Services, piece_id: int) -> Path | None:
    """A still of the post: the image itself, or a frame of the reel kept next to it (made again if
    the reel changed). None when the file is not on this server or no frame could be taken."""
    found = media(services, piece_id)
    if found is None:
        return None
    path, media_type = found
    if media_type == "image/jpeg":
        return path
    thumb = path.with_name(f"{path.stem}.thumb.jpg")
    if not (thumb.is_file() and thumb.stat().st_mtime >= path.stat().st_mtime):
        _frame(path, thumb)
    return thumb if thumb.is_file() else None


def set_paused(services: Services, paused: bool, email: str) -> dict:
    with services.sessions() as session:
        state.set_paused(session, paused, by=f"dashboard:{email}")
    return {"paused": paused}
