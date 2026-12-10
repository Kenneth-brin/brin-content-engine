"""Withdrawing a post from the dashboard, before the founder has decided on it.

The poster's own way to withdraw a post is to delete its folder (docs/MARKETING_GUIDE.md in the
poster): while it waits for approval, the poster cancels it and emails everyone. So:

- Not with the poster yet (waiting, script ready, rendered): the piece is claimed as withdrawn first,
  so no worker can pick it up after; a half-built folder from an interrupted hand-off goes in the bin.
- With the poster: only while its folder is in Inbox or Waiting for approval. The folder goes in the
  bin, then the piece is withdrawn. Approved, posted, rejected and the rest are the founder's decisions,
  and are refused.
- Being worked on (script, render, hand-off, reading feedback): refused for now; ask again in a minute.

Drive not answering changes nothing. The undo is the dashboard's: it only calls this when the
fuse has burned out.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import update

from ..content.handoff import GONE, UNSURE, Drive, GoogleDrive, place
from ..models import (
    HANDING_OFF, READING_FEEDBACK, RENDERED, RENDERING, SCRIPTED, SCRIPTING, WAITING, WITH_POSTER, WITHDRAWN, Piece,
    utcnow,
)
from ..services import Services

log = logging.getLogger(__name__)

NOT_SENT_YET = {WAITING, SCRIPTED, RENDERED}
BUSY = {SCRIPTING, RENDERING, HANDING_OFF, READING_FEEDBACK}
UNDECIDED = ("Inbox", "Waiting for approval")  # the poster's folders the founder has not decided in yet


@dataclass(frozen=True)
class Result:
    ok: bool
    message: str


def can_withdraw(status: str) -> bool:
    return status in NOT_SENT_YET or status == WITH_POSTER


def _drive(services: Services, drive: Drive | None) -> Drive | None:
    if drive is not None:
        return drive
    settings = services.settings
    return GoogleDrive(settings.google_service_account_json) if settings.drive_ready else None


def withdraw(services: Services, piece_id: int, email: str, drive: Drive | None = None,
             now: datetime | None = None) -> Result | None:
    """None when there is no such post."""
    now = now or utcnow()
    note = f"Withdrawn from the dashboard by {email}."
    with services.sessions() as session:
        piece = session.get(Piece, piece_id)
        if piece is None:
            return None
        was, folder = piece.status, piece.drive_folder_id
    if was in BUSY:
        return Result(False, "The engine is working on this post right now. Try again in a minute.")
    if not can_withdraw(was):
        return Result(False, "This post is past the point of withdrawing it.")

    def claim() -> bool:
        with services.sessions() as session:
            done = session.execute(update(Piece).where(Piece.id == piece_id, Piece.status == was)
                                   .values(status=WITHDRAWN, detail=note, updated_at=now)).rowcount
            session.commit()
            return done == 1

    if was in NOT_SENT_YET:
        if not claim():  # a worker took it a moment ago
            return Result(False, "The engine started working on this post just now. Try again in a minute.")
        if folder:  # a half-built folder from an interrupted hand-off: best effort, nobody is waiting on it
            try:
                found = _drive(services, drive)
                if found is not None and place(found, services.settings.drive_root_folder_id, folder) not in (GONE, UNSURE):
                    found.trash(folder)
            except Exception:
                log.warning("Piece %s withdrawn; its half-built folder could not be put in the bin", piece_id)
        return Result(True, "Withdrawn. It will not be sent to the founder.")

    # With the poster: the folder goes in the bin first, and only while the founder has not decided.
    found = _drive(services, drive)
    if found is None or not folder:
        return Result(False, "The poster's Drive is not set up, so the post cannot be withdrawn from here.")
    where = place(found, services.settings.drive_root_folder_id, folder)
    if where == UNSURE:
        return Result(False, "The poster's Drive did not answer. Nothing was changed. Try again in a minute.")
    if where != GONE and where not in UNDECIDED:
        return Result(False, "The founder has already decided on this post, so it cannot be withdrawn here.")
    if where != GONE:
        try:
            found.trash(folder)
        except Exception:
            log.warning("Piece %s: its folder could not be put in the bin", piece_id, exc_info=True)
            return Result(False, "The poster's Drive did not answer. Nothing was changed. Try again in a minute.")
    if not claim():  # tracking saw it move on in the same moment; the bin is still where the poster looks
        return Result(True, "Its folder is in the bin; the poster cancels it and tells everyone.")
    return Result(True, "Withdrawn. The poster cancels it and emails everyone that it was withdrawn.")
