"""From the day's pick to a rendered piece (PLAN.md, Topic 4).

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

Then process_renders() renders each scripted piece (render.py: template fill,
check, render, probe), free of charge. scripted -> rendering -> rendered. A
crash or timeout gets one more try (MAX_RENDER_ATTEMPTS); anything the
automatic QA finds fails the piece, as the same text would fail again.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from .. import costs, notices, state
from ..costs import SpendCapReached
from ..knowledge import load_knowledge_base
from ..llm import OPUS, Claude
from ..models import (
    FAILED, HANDING_OFF, NO_TEMPLATE, RENDERED, RENDERING, SCRIPTED, SCRIPTING, WAITING, WITH_MARKETING, DayPick,
    Idea, Piece, utcnow,
)
from ..schedule import today as central_today
from ..services import Services
from . import brag_agent
from . import captions as cap
from .components import STORYBOARD, compose, scenes_from_json
from .render import HyperframesRenderer, RenderError
from .script import ReelScript, links_for, write_script
from .storyboard_writer import links_for as storyboard_links
from .storyboard_writer import write_storyboard
from .templates import BRAG, BRAG_STILL, IMAGE_TEMPLATES, REEL_TEMPLATES, TEMPLATES, extension_for
from .variety import recent_posts

log = logging.getLogger(__name__)

# Longer than the worst single call: the SDK's 10 minute timeout, tried 4 times.
STUCK_AFTER = timedelta(minutes=60)
MAX_WAIT = timedelta(days=3)  # a post this late is no longer the day's post
MAX_ATTEMPTS = 3  # tries through passing outages at Anthropic
# Longer than one render's own limits (check 10 min, render 25 min, probe 1 min).
RENDER_STUCK_AFTER = timedelta(minutes=45)
MAX_RENDER_ATTEMPTS = 2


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
        # Decided before anything below rewrites piece.template: a brag reel's new version stays a brag reel.
        brag_again = bool(piece.revision) and piece.template in (BRAG, BRAG_STILL)
        if idea.format in ("reel", "image") and (services.settings.brag_enabled or brag_again):
            def brag_alive() -> None:
                with services.sessions() as s:
                    s.execute(update(Piece).where(Piece.id == piece_id, Piece.status == SCRIPTING)
                              .values(updated_at=utcnow()))
                    s.commit()
            return _make_with_brag(services, session, piece, idea, client, brag_alive, still=idea.format == "image")
        storyboard_again = bool(piece.revision) and piece.template == STORYBOARD  # a new version keeps its form
        choices = list({"reel": REEL_TEMPLATES, "image": IMAGE_TEMPLATES}.get(idea.format) or [])
        if piece.revision and piece.template in TEMPLATES:  # a new version keeps the template the founder saw
            choices = [TEMPLATES[piece.template]]
        if not choices and not storyboard_again:
            reason = f"There is no {idea.format} template yet."
            _no_template(services, session, piece, idea, reason)
            return f"Piece {piece.id}: {reason}"
        if not storyboard_again:
            piece.template = choices[0].id if len(choices) == 1 else None  # with several, the writer chooses
            session.commit()

        def alive() -> None:  # before each paid call, so a long run is not taken for a stuck one
            with services.sessions() as s:
                s.execute(update(Piece).where(Piece.id == piece_id, Piece.status == SCRIPTING).values(updated_at=utcnow()))
                s.commit()


        outcome, story = None, None
        try:
            kb = load_knowledge_base(services.settings.knowledge_base_path)
            claude = Claude(services, client)
            if not storyboard_again:
                rejected = ReelScript.from_answer(json.loads(piece.script)) if piece.revision and piece.script else None
                outcome = write_script(claude, kb, idea, choices,
                                       lambda chosen: links_for(piece.run_date, idea.stream, chosen, piece.id), alive,
                                       feedback=piece.feedback if piece.revision else None, rejected=rejected)
            if storyboard_again or (outcome.status == "no_fit" and not piece.revision and idea.format == "reel"
                                    and services.settings.storyboards_enabled):
                story = write_storyboard(claude, kb, idea, storyboard_links(piece.run_date, idea.stream, piece.id), alive,
                                         feedback=piece.feedback if storyboard_again else None,
                                         rejected=json.loads(piece.script) if storyboard_again and piece.script else None,
                                         today=central_today(utcnow()))
        except SpendCapReached:
            _back_to_waiting(session, piece, "Waiting: the monthly spend cap is reached.", count_attempt=False)
            raise
        except Exception as exc:
            if _passing(exc) and piece.attempts < MAX_ATTEMPTS:
                log.warning("Piece %s: a passing error, tried again on a later tick: %s", piece.id, exc)
                _back_to_waiting(session, piece, f"Will try again: {type(exc).__name__}: {exc}")
                return f"Piece {piece.id} will be tried again: {exc}"
            log.exception("Piece %s failed", piece.id)
            _failed(services, session, piece, idea, "Something broke in the engine while writing the script.",
                    f"{type(exc).__name__}: {exc}")
            return f"Piece {piece.id} failed: {exc}"
        if story is not None:
            return _settle_storyboard(services, session, piece, idea, outcome, story)
        values = {"gate_notes": "\n".join(outcome.notes), "updated_at": utcnow()}
        if outcome.template is not None:
            values["template"] = outcome.template.id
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
            names = ", ".join(t.id for t in choices)
            plural = "s" if len(choices) > 1 else ""
            _no_template(services, session, piece, idea,
                         f"It does not fit the {idea.format} template{plural} ({names}): {outcome.reason}")
            return f"Piece {piece.id}: does not fit {names}."
        _failed(services, session, piece, idea, outcome.reason)
        return f"Piece {piece.id}: {outcome.reason}"


def brag_links(run_date, stream: str, piece_id: int, template_id: str = BRAG) -> dict[str, str]:
    return {p: cap.utm_link(p, run_date, stream, template_id, piece_id) for p in cap.LINKED_PLATFORMS}


def brag_workspace(services: Services, piece: Piece) -> Path:
    """Where the agent works and its reel stays until the render: on the renders disk, one folder per version."""
    return (Path(services.settings.renders_dir) / "brag" / f"piece-{piece.id}-r{piece.revision}").resolve()


def _make_with_brag(services: Services, session, piece: Piece, idea: Idea, client, alive, runner=None,
                    still: bool = False) -> str:
    """A reel made by the brag agent (Kenneth, 17 Dec 2026: every reel): the same gate as every post, its cost in the
    month's ledger, never started with less than one reel's ceiling left this month."""
    settings = services.settings
    kind, made_as = ("image", BRAG_STILL) if still else ("reel", BRAG)
    limit = settings.brag_image_max_usd if still else settings.brag_reel_max_usd
    ceiling = float(limit)
    budget = costs.ensure_budget(session, settings, services.mailer)  # raises at the cap
    if budget.cap is not None and budget.cap - budget.spent < limit:
        _back_to_waiting(session, piece, f"Waiting: less than one {kind}'s ceiling is left this month.",
                         count_attempt=False)
        raise SpendCapReached(f"Less than ${ceiling:.2f} (one {kind}) is left of the {costs.usd(budget.cap)} cap.")
    last = [0.0]

    def heartbeat(_line: str) -> None:  # the session runs for minutes: tell the stuck check it is alive
        if time.monotonic() - last[0] > 60:
            last[0] = time.monotonic()
            alive()

    env = brag_agent.agent_env(os.environ.get("ANTHROPIC_API_KEY", ""))
    try:
        kb = load_knowledge_base(settings.knowledge_base_path)
        made = brag_agent.make_reel(
            Claude(services, client), kb, idea, brag_workspace(services, piece), central_today(utcnow()),
            brag_links(piece.run_date, idea.stream, piece.id, made_as), ceiling, env,
            feedback=piece.feedback if piece.revision else None, on_log=heartbeat, runner=runner,
            cli=settings.hyperframes_cmd, still=still, recent=recent_posts(session, but_piece=piece.id),
            voice=settings.brag_voice)
    except SpendCapReached:
        _back_to_waiting(session, piece, "Waiting: the monthly spend cap is reached.", count_attempt=False)
        raise
    except Exception as exc:
        log.exception("Piece %s: the video agent broke", piece.id)
        _failed(services, session, piece, idea, "Something broke in the engine while the video agent made the reel.",
                f"{type(exc).__name__}: {exc}")
        return f"Piece {piece.id} failed: {exc}"
    if made.cost_usd:
        costs.record_external(session, step="content.brag-still" if still else "content.brag", provider="anthropic",
                              model=OPUS,
                              cost_usd=Decimal(str(round(made.cost_usd, 4))))
    values = {"gate_notes": "\n".join(made.notes), "updated_at": utcnow(), "template": made_as}
    if made.status == "passed":
        values.update(status=SCRIPTED, detail=None, variables="{}",
                      script=json.dumps({"folder": str(made.folder), "cost_usd": round(made.cost_usd, 2),
                                         "shown": brag_agent.shown_texts(made.folder), **brag_agent.heard(made)},
                                        ensure_ascii=False),
                      captions=json.dumps(made.captions, ensure_ascii=False))
    written = session.execute(  # only if nobody failed it meanwhile as stuck
        update(Piece).where(Piece.id == piece.id, Piece.status == SCRIPTING).values(**values)
    ).rowcount
    session.commit()
    session.refresh(piece)
    if written != 1:
        log.warning("Piece %s finished after it was failed as stuck; left failed", piece.id)
        return f"Piece {piece.id} finished too late: it had already been reported as failed."
    if made.status == "passed":
        return f"Piece {piece.id}: the agent made the {kind} \"{idea.title}\" (${made.cost_usd:.2f}); it passed the gate."
    _failed(services, session, piece, idea, made.reason)
    return f"Piece {piece.id}: {made.reason}"


def _settle_storyboard(services: Services, session, piece: Piece, idea: Idea, outcome, story) -> str:
    """Write what the storyboard writer made (PLAN.md Topic 9): passed -> scripted, as a storyboard; no fit -> no_template
    (saying why neither a template nor the components could tell it); failed -> failed."""
    notes = (outcome.notes if outcome is not None else []) + story.notes
    values = {"gate_notes": "\n".join(notes), "updated_at": utcnow()}
    if story.scenes:
        values["script"] = json.dumps(story.script, ensure_ascii=False)
    if story.status == "passed":
        values.update(template=STORYBOARD, status=SCRIPTED, detail=None,
                      variables=json.dumps(story.values, ensure_ascii=False),
                      captions=json.dumps(story.final, ensure_ascii=False))
    written = session.execute(  # only if nobody failed it meanwhile as stuck
        update(Piece).where(Piece.id == piece.id, Piece.status == SCRIPTING).values(**values)
    ).rowcount
    session.commit()
    session.refresh(piece)
    if written != 1:
        log.warning("Piece %s finished after it was failed as stuck; left failed", piece.id)
        return f"Piece {piece.id} finished too late: it had already been reported as failed."
    if story.status == "passed":
        return f"Piece {piece.id}: storyboard for \"{idea.title}\" passed the compliance gate."
    if story.status == "no_fit":
        before = f"No template fits it ({outcome.reason}). " if outcome is not None else ""
        _no_template(services, session, piece, idea, f"{before}Nor do the components: {story.reason}")
        return f"Piece {piece.id}: fits neither a template nor the components."
    _failed(services, session, piece, idea, story.reason)
    return f"Piece {piece.id}: {story.reason}"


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
    if piece.revision > 0:  # the founder's feedback cannot be met with this template: over to marketing
        _failed(services, session, piece, idea, reason)
        return
    piece.status, piece.detail, piece.updated_at = NO_TEMPLATE, reason[:2000], utcnow()
    session.commit()
    notices.notify_once(
        session, services.mailer, key=f"piece-no-template:{piece.id}", recipients=_recipients(services),
        subject=f"No post made: \"{idea.title}\" needs a template we do not have yet",
        text=(f"The idea picked on {piece.run_date:%a %d %b}, \"{idea.title}\" ({idea.format}), was not made. {reason}\n\n"
              "Nothing goes to the founder for approval for it unless someone makes this post by hand."),
    )


def age(piece: Piece, today) -> timedelta:
    """How long its current round has run: from its pick, or from the rejection a remade version answers."""
    return today - (piece.cycle_on or piece.run_date)


def tell_left_for_marketing(services: Services, session, piece: Piece, idea: Idea, why: str,
                            technical: str | None = None) -> None:
    link = f"https://drive.google.com/drive/folders/{piece.drive_folder_id}" if piece.drive_folder_id else "(no folder)"
    notices.notify_once(
        session, services.mailer, key=f"piece-left:{piece.id}:{piece.revision}",
        recipients=list(dict.fromkeys(services.settings.marketing_emails + services.settings.ops_emails)),
        subject=f"Over to you: \"{idea.title}\" was not approved",
        text=(f"\"{idea.title}\" was not approved by the founder, and the engine has left it with you. {why}\n\n"
              f"The folder: {link}\n\nThe founder's feedback:\n{piece.feedback or '(none was saved)'}\n\n"
              "To send it again, change it in the folder and drag the whole folder back into Inbox."),
    )
    if technical and services.settings.ops_emails:
        notices.notify_once(
            session, services.mailer, key=f"piece-left-detail:{piece.id}:{piece.revision}",
            recipients=services.settings.ops_emails,
            subject=f"Technical details: piece {piece.id} left for marketing", text=f"{why}\n\n{technical[:6000]}",
        )


def _failed(services: Services, session, piece: Piece, idea: Idea, reason: str, technical: str | None = None) -> None:
    """reason is in plain words, for everyone; technical (error output, check codes) goes to Kenneth only.

    A remade version that cannot be finished is not a lost post: the founder's rejected version is still in its
    folder in Rejected, so it is left there for marketing instead."""
    if piece.revision > 0:
        piece.status, piece.updated_at = WITH_MARKETING, utcnow()
        piece.detail = (f"{reason} {technical}" if technical else reason)[:2000]
        session.commit()
        tell_left_for_marketing(services, session, piece, idea, f"The new version could not be made: {reason}", technical)
        return
    detail = f"{reason} {technical}" if technical else reason
    piece.status, piece.detail, piece.updated_at = FAILED, detail[:2000], utcnow()
    session.commit()
    notes = f"\n\nWhat the compliance gate said:\n{piece.gate_notes}" if piece.gate_notes else ""
    notices.notify_once(
        session, services.mailer, key=f"piece-failed:{piece.id}", recipients=_recipients(services),
        subject=f"No post made: \"{idea.title}\" could not be made",
        text=(f"The idea picked on {piece.run_date:%a %d %b}, \"{idea.title}\", was not made. {reason}{notes}\n\n"
              "Nothing goes to the founder for approval for it unless someone makes this post by hand."),
    )
    if technical and services.settings.ops_emails:
        notices.notify_once(
            session, services.mailer, key=f"piece-failed-detail:{piece.id}", recipients=services.settings.ops_emails,
            subject=f"Technical details: piece {piece.id}, \"{idea.title}\", could not be made",
            text=f"{reason}\n\n{technical[:6000]}",
        )


def _aware(moment: datetime, like: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=like.tzinfo)  # SQLite drops the time zone


def _fail_stuck(services: Services, session, now: datetime) -> None:
    for piece in session.scalars(select(Piece).where(Piece.status == SCRIPTING)).all():
        if now - _aware(piece.updated_at, now) >= STUCK_AFTER:
            idea = session.get(Idea, piece.idea_id)
            _failed(services, session, piece, idea, "Interrupted: the worker stopped while writing the script.")


DRIVE_OFF = ("The engine's Drive settings (GOOGLE_SERVICE_ACCOUNT_JSON, DRIVE_ROOT_FOLDER_ID) are not set, so it "
             "could not be sent to the social poster.")


def _fail_overdue(services: Services, session, today) -> None:
    """A piece not with the poster MAX_WAIT after its day is no longer the day's post: it is failed.

    A piece that may have a Drive folder is left to the hand-off, which first asks Drive whether that folder
    already reached the poster; only when the Drive settings are off is it failed here, with a note to look."""
    drive_ready = services.settings.drive_ready
    overdue = select(Piece).where(Piece.status.in_((WAITING, SCRIPTED, RENDERED, HANDING_OFF)))
    for piece in session.scalars(overdue).all():
        if age(piece, today) < MAX_WAIT:
            continue
        in_drive = piece.status == HANDING_OFF or (piece.status == RENDERED and piece.drive_folder_id)
        if in_drive and drive_ready:
            continue  # the hand-off decides, after asking Drive
        idea = session.get(Idea, piece.idea_id)
        if piece.status == WAITING:
            _failed(services, session, piece, idea, f"It waited {MAX_WAIT.days} days and was not made.",
                    piece.detail or "The engine was paused.")
        elif piece.status == SCRIPTED:
            _failed(services, session, piece, idea,
                    f"Its script was ready but the video was not made within {MAX_WAIT.days} days.", piece.detail)
        else:
            if piece.video_path:  # never left where a later step could pick it up
                Path(piece.video_path).unlink(missing_ok=True)
            technical = piece.detail if drive_ready else DRIVE_OFF
            if piece.drive_folder_id and not drive_ready:
                technical += (f" Its Drive folder {piece.drive_folder_id} may already be with the poster: "
                              "look before making it by hand.")
            _failed(services, session, piece, idea,
                    f"Its video was ready but did not reach the social poster within {MAX_WAIT.days} days.",
                    technical)


# ---------------------------------------------------------------- rendering

QA_PLAIN = "The finished video did not pass the automatic checks (for example, text that does not fit the screen)."


def process_renders(services: Services, renderer=None, now: datetime | None = None) -> list[str]:
    settings = services.settings
    if not (settings.run_jobs and settings.ideas_enabled and settings.content_enabled):
        return []
    moment = now or utcnow()
    with services.sessions() as session:
        if state.is_paused(session):
            return []
        _retry_stuck_renders(services, session, moment)
        _fail_overdue(services, session, central_today(moment))
        ready = session.scalars(select(Piece.id).where(Piece.status == SCRIPTED).order_by(Piece.id)).all()
    if not ready:
        return []
    renderer = renderer or HyperframesRenderer(settings.hyperframes_cmd, settings.render_workers)
    return [line for piece_id in ready if (line := _render(services, renderer, piece_id, now))]


def video_file(services: Services, piece_id: int, attempt: int, revision: int = 0, extension: str = ".mp4") -> Path:
    """Each attempt writes its own file (a reel's MP4 or an image's JPG), so a late attempt can never overwrite or
    delete another's."""
    version = f"-r{revision}" if revision else ""
    return (Path(services.settings.renders_dir) / f"piece-{piece_id}{version}-{attempt}{extension}").resolve()


def _render(services: Services, renderer, piece_id: int, now: datetime | None) -> str | None:
    moment = now or utcnow()
    with services.sessions() as session:
        claimed = session.execute(  # scripted to rendering, only if still scripted: never twice
            update(Piece).where(Piece.id == piece_id, Piece.status == SCRIPTED)
            .values(status=RENDERING, updated_at=moment, render_attempts=Piece.render_attempts + 1)
        ).rowcount
        session.commit()
        if claimed != 1:
            return None
        piece = session.get(Piece, piece_id)
        attempt = piece.render_attempts
        idea = session.get(Idea, piece.idea_id)
        out = video_file(services, piece_id, attempt, piece.revision, extension_for(piece.template))

        def settle(**values) -> bool:
            """Write the outcome only if the piece is still this attempt's: a stale run changes nothing."""
            done = session.execute(
                update(Piece).where(Piece.id == piece_id, Piece.status == RENDERING, Piece.render_attempts == attempt)
                .values(updated_at=utcnow(), **values)
            ).rowcount
            session.commit()
            session.refresh(piece)
            return done == 1

        def fail(reason: str, technical: str | None = None, **values) -> str:
            out.unlink(missing_ok=True)  # never left where a later step could pick it up
            if not settle(status=FAILED, **values):
                return f"Piece {piece_id}: render attempt {attempt} ended after it was replaced; nothing changed."
            _failed(services, session, piece, idea, reason, technical)
            return f"Piece {piece_id}: {reason}"

        template = TEMPLATES.get(piece.template or "")
        if template is None and piece.template in (BRAG, BRAG_STILL):
            folder = Path(json.loads(piece.script or "{}").get("folder") or "")
            if not (folder / "index.html").is_file():
                return fail("The reel's page is no longer on the server (a redeploy may have cleared it).",
                            f"Missing: {folder / 'index.html'}")
            template = brag_agent.template_for(folder, f"piece-{piece_id}", still=piece.template == BRAG_STILL)
        if template is None and piece.template != STORYBOARD:
            return fail("Its video template is no longer in the engine.", f"Template {piece.template!r} is unknown.")
        try:
            with tempfile.TemporaryDirectory(prefix=f"piece-{piece_id}-", ignore_cleanup_errors=True) as work:
                if piece.template == STORYBOARD:  # composed again from its scenes: the same page the gate checked
                    scenes = scenes_from_json(json.loads(piece.script).get("storyboard"))
                    template = compose(scenes, Path(work) / "composed", piece_id=f"piece-{piece_id}").template
                result = renderer(template, json.loads(piece.variables), out, Path(work) / "render")
        except RenderError as exc:
            out.unlink(missing_ok=True)  # a crash can leave half a file
            if attempt >= MAX_RENDER_ATTEMPTS:
                return fail("The video could not be made: the renderer broke twice.", str(exc))
            if not settle(status=SCRIPTED, detail=f"Render tried again: {exc}"[:2000]):
                return f"Piece {piece_id}: render attempt {attempt} ended after it was replaced; nothing changed."
            log.warning("Piece %s: the render broke, tried again on a later tick: %s", piece_id, exc)
            return f"Piece {piece_id} will be rendered again: {exc}"
        except Exception as exc:
            log.exception("Piece %s: render failed", piece_id)
            return fail("Something broke in the engine while making the video.", f"{type(exc).__name__}: {exc}")
        qa = json.dumps({"problems": result.problems, "notes": result.notes, "probe": result.probe}, ensure_ascii=False)
        if result.problems:
            return fail(QA_PLAIN, "; ".join(result.problems), qa=qa)
        if not settle(status=RENDERED, detail=None, video_path=str(out), video_sha256=result.sha256, qa=qa,
                      rendered_at=utcnow()):
            out.unlink(missing_ok=True)
            log.warning("Piece %s: render attempt %s finished after it was replaced", piece_id, attempt)
            return f"Piece {piece_id}: render attempt {attempt} ended after it was replaced; nothing changed."
        return f"Piece {piece_id}: rendered and through the automatic QA."


def _retry_stuck_renders(services: Services, session, now: datetime) -> None:
    for piece in session.scalars(select(Piece).where(Piece.status == RENDERING)).all():
        if now - _aware(piece.updated_at, now) < RENDER_STUCK_AFTER:
            continue
        video_file(services, piece.id, piece.render_attempts, piece.revision,
                   extension_for(piece.template)).unlink(missing_ok=True)  # what it left
        if piece.render_attempts < MAX_RENDER_ATTEMPTS:
            piece.status, piece.detail, piece.updated_at = SCRIPTED, "Render interrupted; tried again.", now
            session.commit()
        else:
            _failed(services, session, piece, session.get(Idea, piece.idea_id),
                    "The video could not be made: the renderer stopped part way, twice.",
                    "Interrupted: the worker stopped while rendering, twice.")
