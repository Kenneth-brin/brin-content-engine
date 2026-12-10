"""Hand-off to the social poster (PLAN.md, Topic 6): the engine acts like a marketing teammate.

Every worker tick, process_handoffs() takes each rendered piece and:
  1. checks the video is still on this server and unchanged (a deploy clears
     the disk: a missing video goes back to be rendered again, free, and the
     same text gives the same video);
  2. writes post.txt (platforms and one caption per platform, no time: an
     approved post goes out the next weekday at 9:00 AM Central) and reads
     it back with the poster's own rules, so it lands exactly as written and
     never in Needs fixing;
  3. builds the post folder in the engine's own workspace folder, beside the
     poster's state folders (the poster never reads it), then moves the
     finished folder into Inbox in one step: the poster never sees half a
     folder;
  4. tells marketing what went to the founder, with the Drive link (they can
     still withdraw it by deleting the folder).

The folder's id is saved the moment it exists, so a retry after a crash
knows whether that folder already reached Inbox (done: never sent twice) or
is half built (thrown away and built again). Drive trouble gets
MAX_HANDOFF_ATTEMPTS tries; a post the poster's rules would refuse is an
engine bug and fails the piece at once.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Protocol

from sqlalchemy import select, update

from .. import notices, state
from ..models import (
    FAILED, HANDING_OFF, RENDERED, SCRIPTED, WITH_MARKETING, WITH_POSTER, WITHDRAWN, Idea, Piece, utcnow,
)
from ..schedule import today as central_today
from ..services import Services
from . import captions as cap
from .flow import MAX_WAIT, _aware, _failed, age, tell_left_for_marketing
from .render import MAX_IMAGE_BYTES, MAX_SECONDS, MIN_SECONDS, sha256
from .script import shown_in_order
from .templates import TEMPLATES

log = logging.getLogger(__name__)

INBOX_FOLDER = "Inbox"
REJECTED_FOLDER = "Rejected"
# The poster's state folders (poster/drive.py STATE_FOLDERS). A post folder in any of them is with the poster.
POSTER_FOLDERS = ("Inbox", "Waiting for approval", "Approved", "Posted", "Rejected", "Needs fixing", "Failed")
WORKSPACE_FOLDER = "Content engine workspace"
POST_FILE = "post.txt"
MAX_POST_FILE_BYTES = 100_000  # the poster's
MAX_HANDOFF_ATTEMPTS = 3
HANDOFF_STUCK_AFTER = timedelta(minutes=30)
FOLDER_MIME = "application/vnd.google-apps.folder"


class GaveUp(Exception):
    """Every attempt was interrupted and the folder never reached Inbox: no more tries."""


# Where a post folder is, as far as Drive says.
ARRIVED = "arrived"  # in one of the poster's state folders: the founder has it
NOT_ARRIVED = "not_arrived"  # anywhere else, or gone: the poster does not have it
UNSURE = "unsure"  # Drive did not answer: look again later, never decide on a guess


# ---------------------------------------------------------------- the post folder's contents

_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def folder_name(run_date: date, title: str) -> str:
    """Like "2026-12-08 The 9 PM call": the day, then the idea, on one clean line."""
    cleaned = " ".join(_CONTROL.sub(" ", title).split())[:120].strip() or "Untitled post"
    return f"{run_date.isoformat()} {cleaned}"


def video_name(run_date: date, template_id: str, revision: int = 0, extension: str = ".mp4") -> str:
    """The post's media file name (a reel's MP4 or an image's JPG). A remade version carries its number, so the
    engine can tell its own new version from an old one."""
    version = f"-v{revision + 1}" if revision else ""
    return f"{run_date.isoformat()}-{template_id}{version}{extension}"


MEDIA_TYPES = {".mp4": "video/mp4", ".jpg": "image/jpeg"}
INSTAGRAM_MIN_RATIO, INSTAGRAM_MAX_RATIO = 0.8, 1.91  # the poster's: width / height, 4:5 portrait to 1.91:1


def media_name(piece: Piece) -> str:
    template = TEMPLATES.get(piece.template or "")
    return video_name(piece.run_date, piece.template or "reel", piece.revision, template.extension if template else ".mp4")


def post_text(captions: dict[str, str]) -> str:
    lines = ["platforms: " + ", ".join(cap.PLATFORMS)]
    lines += [f"caption_{platform}: {captions[platform].strip()}" for platform in cap.PLATFORMS]
    return "\n".join(lines) + "\n"


# The poster's post.txt reader (poster/postfile.py parse_post_text), copied so the engine can read its
# own file the way the poster will. tests/test_handoff.py compares the two when the poster repo is present.
_KEY_LINE = re.compile(r"^\s*([A-Za-z_]+)\s*:(.*)$")
_KNOWN_KEYS = cap.POSTER_KEYS


def read_post_text(text: str) -> tuple[dict[str, str], list[str]]:
    import difflib

    values: dict[str, list[str]] = {}
    problems: list[str] = []
    current: str | None = None
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        match = _KEY_LINE.match(line)
        if match and match.group(1).lower() in _KNOWN_KEYS:
            key = match.group(1).lower()
            if key in values:
                problems.append(f"'{key}:' appears more than once. Keep just one.")
                current = None
                continue
            first = match.group(2)
            values[key] = [first[1:] if first.startswith(" ") else first]
            current = key
            continue
        if match:
            close = difflib.get_close_matches(match.group(1).lower(), _KNOWN_KEYS, n=1, cutoff=0.75)
            if close:
                problems.append(f"'{match.group(1)}:' is not a setting we know. Did you mean '{close[0]}:'?")
                current = None
                continue
        if current is None:
            if line.strip() and not problems:
                problems.append("The first line of post.txt should start with a setting, such as 'caption:'.")
            continue
        values[current].append(line)
    settings = {key: "\n".join(line.rstrip() for line in lines).strip() for key, lines in values.items()}
    return settings, problems


def post_problems(text: str, captions: dict[str, str], video: str, size: int, seconds: float | None,
                  width: int | None = None, height: int | None = None) -> list[str]:
    """What the poster would refuse, or change: post.txt must read back exactly as written, and the media must meet
    its limits (a reel: an MP4 of 3 s to 15 min; an image: a JPG up to 8 MB, between 4:5 and 1.91:1)."""
    settings, problems = read_post_text(text)
    problems = [f"post.txt: {p}" for p in problems]
    if len(text.encode("utf-8")) > MAX_POST_FILE_BYTES:
        problems.append(f"post.txt is over {MAX_POST_FILE_BYTES} bytes.")
    platforms = [p for p in re.split(r"[,&+\s]+", settings.get("platforms", "").lower()) if p and p != "and"]
    if platforms != list(cap.PLATFORMS):
        problems.append(f"post.txt reads back as platforms {platforms}, not {list(cap.PLATFORMS)}.")
    for platform in cap.PLATFORMS:
        caption = settings.get(f"caption_{platform}", "")
        if caption != captions[platform].strip():
            problems.append(f"The {platform} caption does not read back as written.")
        if len(caption) > cap.CAPTION_LIMITS[platform]:
            problems.append(f"The {platform} caption is over the poster's {cap.CAPTION_LIMITS[platform]} characters.")
    if len(re.findall(r"#\w+", settings.get("caption_instagram", ""))) > cap.INSTAGRAM_HASHTAG_LIMIT:
        problems.append("The Instagram caption has more hashtags than Instagram allows.")
    if video.lower().endswith((".jpg", ".jpeg")):
        if size > MAX_IMAGE_BYTES:
            problems.append(f"The image is over Instagram's {MAX_IMAGE_BYTES // 1048576} MB.")
        if not (width and height and INSTAGRAM_MIN_RATIO <= width / height <= INSTAGRAM_MAX_RATIO):
            problems.append(f"The image is {width} x {height}; Instagram takes 4:5 portrait to 1.91:1 landscape.")
    elif not video.lower().endswith(".mp4"):
        problems.append(f"The file {video} is neither an MP4 video nor a JPG image.")
    elif not MIN_SECONDS <= (seconds or 0) <= MAX_SECONDS:
        problems.append(f"The video lasts {seconds or 0:.1f} s; the poster takes {MIN_SECONDS} s to {MAX_SECONDS // 60} min.")
    if size <= 0:
        problems.append("The media file is empty.")
    return problems


# ---------------------------------------------------------------- Drive


class Drive(Protocol):
    def child_folders(self, parent_id: str) -> dict[str, str]: ...  # name -> id, the first of each name
    def child_files(self, folder_id: str) -> dict[str, str]: ...  # name -> id, files only
    def read_text(self, file_id: str) -> str: ...
    def create_folder(self, parent_id: str, name: str) -> str: ...
    def upload(self, folder_id: str, name: str, mime: str, path: Path | None = None, data: bytes | None = None) -> str: ...
    def parents(self, item_id: str) -> list[str] | None: ...  # None: gone or in the bin
    def move(self, item_id: str, to_folder_id: str) -> None: ...
    def trash(self, item_id: str) -> None: ...


class GoogleDrive:
    """Drive v3 with the engine's own service account (a Content manager on the poster's shared drive, which holds only its workflow)."""

    def __init__(self, service_account_json: str):
        from google.oauth2 import service_account

        self._credentials = service_account.Credentials.from_service_account_info(
            json.loads(service_account_json), scopes=["https://www.googleapis.com/auth/drive"]
        )
        self._local = threading.local()

    @property
    def _files(self):
        service = getattr(self._local, "service", None)
        if service is None:  # the client library is not thread safe: one per thread
            from googleapiclient.discovery import build

            service = build("drive", "v3", credentials=self._credentials, cache_discovery=False)
            self._local.service = service
        return service.files()

    def child_folders(self, parent_id: str) -> dict[str, str]:
        folders: dict[str, str] = {}
        page_token = None
        while True:
            response = self._files.list(
                q=f"'{parent_id}' in parents and mimeType = '{FOLDER_MIME}' and trashed = false",
                fields="nextPageToken, files(id,name)", orderBy="createdTime", pageSize=200, pageToken=page_token,
                supportsAllDrives=True, includeItemsFromAllDrives=True,
            ).execute()
            for item in response.get("files", []):
                folders.setdefault(item["name"], item["id"])  # the oldest of a name, the same every time
            page_token = response.get("nextPageToken")
            if not page_token:
                return folders

    def child_files(self, folder_id: str) -> dict[str, str]:
        files: dict[str, str] = {}
        page_token = None
        while True:
            response = self._files.list(
                q=f"'{folder_id}' in parents and mimeType != '{FOLDER_MIME}' and trashed = false",
                fields="nextPageToken, files(id,name)", orderBy="createdTime", pageSize=200, pageToken=page_token,
                supportsAllDrives=True, includeItemsFromAllDrives=True,
            ).execute()
            for item in response.get("files", []):
                files.setdefault(item["name"], item["id"])
            page_token = response.get("nextPageToken")
            if not page_token:
                return files

    def read_text(self, file_id: str) -> str:
        raw = self._files.get_media(fileId=file_id, supportsAllDrives=True).execute()
        return raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)

    def create_folder(self, parent_id: str, name: str) -> str:
        return self._files.create(body={"name": name, "mimeType": FOLDER_MIME, "parents": [parent_id]},
                                  fields="id", supportsAllDrives=True).execute()["id"]

    def upload(self, folder_id: str, name: str, mime: str, path: Path | None = None, data: bytes | None = None) -> str:
        from googleapiclient.http import MediaFileUpload, MediaInMemoryUpload

        media = (MediaFileUpload(str(path), mimetype=mime, resumable=True) if path is not None
                 else MediaInMemoryUpload(data or b"", mimetype=mime))
        return self._files.create(body={"name": name, "parents": [folder_id]}, media_body=media, fields="id",
                                  supportsAllDrives=True).execute()["id"]

    def parents(self, item_id: str) -> list[str] | None:
        try:
            raw = self._files.get(fileId=item_id, fields="parents,trashed", supportsAllDrives=True).execute()
        except Exception as exc:  # googleapiclient's HttpError carries the status in resp
            if getattr(getattr(exc, "resp", None), "status", None) == 404:
                return None
            raise
        return None if raw.get("trashed") else list(raw.get("parents", []))

    def move(self, item_id: str, to_folder_id: str) -> None:
        current = [p for p in (self.parents(item_id) or []) if p != to_folder_id]
        self._files.update(fileId=item_id, addParents=to_folder_id, removeParents=",".join(current), fields="id",
                           supportsAllDrives=True).execute()

    def trash(self, item_id: str) -> None:
        self._files.update(fileId=item_id, body={"trashed": True}, fields="id", supportsAllDrives=True).execute()


def drive_link(folder_id: str) -> str:
    return f"https://drive.google.com/drive/folders/{folder_id}"


GONE = "gone"  # deleted or in the bin


def place(drive: Drive, root: str, folder_id: str) -> str:
    """The name of the poster's state folder holding the folder; GONE; UNSURE when Drive did not answer;
    "" when it sits anywhere else (the engine's workspace, or moved by hand)."""
    try:
        parents = drive.parents(folder_id)
        folders = drive.child_folders(root)
    except Exception:
        return UNSURE
    if INBOX_FOLDER not in folders:  # the poster's own folders out of sight: lost access, not a deleted post
        return UNSURE
    if parents is None:
        return GONE
    return next((name for name in POSTER_FOLDERS if folders.get(name) in parents), "")


def locate(drive: Drive, root: str, folder_id: str) -> str:
    """ARRIVED when the folder sits in one of the poster's state folders, NOT_ARRIVED when it sits anywhere else
    or is gone, UNSURE when Drive did not answer. Never "not in my workspace": a workspace can be renamed."""
    where = place(drive, root, folder_id)
    if where == UNSURE:
        return UNSURE
    return ARRIVED if where in POSTER_FOLDERS else NOT_ARRIVED


# ---------------------------------------------------------------- the worker step


def process_handoffs(services: Services, drive: Drive | None = None, now: datetime | None = None) -> list[str]:
    settings = services.settings
    if not (settings.run_jobs and settings.ideas_enabled and settings.content_enabled and settings.drive_ready):
        return []
    moment = now or utcnow()
    with services.sessions() as session:
        if state.is_paused(session):
            return []
        _retry_stuck_handoffs(services, session, moment)
        ready = session.scalars(select(Piece.id).where(Piece.status == RENDERED).order_by(Piece.id)).all()
    if not ready:
        return []
    drive = drive or GoogleDrive(settings.google_service_account_json)
    return [line for piece_id in ready if (line := _hand_off(services, drive, piece_id, now))]


def _hand_off(services: Services, drive: Drive, piece_id: int, now: datetime | None) -> str | None:
    moment = now or utcnow()
    root = services.settings.drive_root_folder_id
    with services.sessions() as session:
        claimed = session.execute(  # rendered to handing off, only if still rendered: never twice
            update(Piece).where(Piece.id == piece_id, Piece.status == RENDERED)
            .values(status=HANDING_OFF, updated_at=moment, handoff_attempts=Piece.handoff_attempts + 1)
        ).rowcount
        session.commit()
        if claimed != 1:
            return None
        piece = session.get(Piece, piece_id)
        attempt = piece.handoff_attempts
        idea = session.get(Idea, piece.idea_id)
        replaced = f"Piece {piece_id}: hand-off attempt {attempt} ended after it was replaced; nothing changed."

        def settle(**values) -> bool:
            """Write only while the piece is still this attempt's."""
            done = session.execute(
                update(Piece).where(Piece.id == piece_id, Piece.status == HANDING_OFF, Piece.handoff_attempts == attempt)
                .values(updated_at=utcnow(), **values)
            ).rowcount
            session.commit()
            session.refresh(piece)
            return done == 1

        def look_again(why: str) -> str:
            # Not a try used up: nothing was decided. The next tick asks Drive again.
            ok = settle(status=RENDERED, handoff_attempts=attempt - 1, detail=why[:2000])
            return f"Piece {piece_id}: {why}" if ok else replaced

        def fail(reason: str, technical: str) -> str:
            if not settle(status=FAILED):
                return replaced
            if piece.video_path:
                Path(piece.video_path).unlink(missing_ok=True)
            _failed(services, session, piece, idea, reason, technical)
            return f"Piece {piece_id}: {reason}"

        if age(piece, central_today(moment)) >= MAX_WAIT and piece.revision > 0:  # a remade version, too late
            where = place(drive, root, piece.drive_folder_id)
            if where == UNSURE:
                return look_again("Drive did not answer where the post's folder is; looking again.")
            if where == GONE:
                if not settle(status=WITHDRAWN, detail="Its folder was deleted from the poster's Drive."):
                    return replaced
                return f"Piece {piece.id}: its folder was deleted; withdrawn."
            this_version = media_name(piece)
            if where in POSTER_FOLDERS and where != REJECTED_FOLDER:
                held = _holds(drive, piece.drive_folder_id, this_version)
                if held is None:  # no answer is not "never arrived"
                    return look_again("Drive did not answer what the post's folder holds; looking again.")
                if held:
                    return _sent(services, session, piece, idea, settle, replaced,
                                 "the new version had already reached the poster")
            if piece.video_path:
                Path(piece.video_path).unlink(missing_ok=True)
            return _leave_for_marketing(services, session, piece, idea, settle, replaced,
                                        f"The new version was not finished within {MAX_WAIT.days} days.")
        if age(piece, central_today(moment)) >= MAX_WAIT:  # no longer the day's post: never sent late
            where = locate(drive, root, piece.drive_folder_id) if piece.drive_folder_id else NOT_ARRIVED
            if where == ARRIVED:
                return _sent(services, session, piece, idea, settle, replaced, "it had already reached the poster")
            if where == UNSURE:  # past its day and still no answer: Kenneth is told once, the engine keeps asking
                notices.notify_once(
                    session, services.mailer, key=f"piece-unsure:{piece.id}", recipients=services.settings.ops_emails
                    or services.settings.alert_recipients,
                    subject=f"Content engine: cannot tell whether piece {piece.id} reached the social poster",
                    text=(f"\"{idea.title}\" (piece {piece.id}) has a folder in the poster's Drive "
                          f"({drive_link(piece.drive_folder_id)}), but Drive is not answering whether it reached the "
                          "poster. The engine keeps asking every few minutes. Check the folder and the engine's "
                          "Google service account."),
                )
                return look_again("Drive did not answer whether its folder reached the poster; looking again.")
            _trash_quietly(drive, piece.drive_folder_id)
            return fail(f"Its video was ready but did not reach the social poster within {MAX_WAIT.days} days.",
                        piece.detail or "The hand-off did not finish in time.")

        video = Path(piece.video_path) if piece.video_path else None
        if video is None or not video.is_file() or sha256(video) != piece.video_sha256:
            ok = settle(status=SCRIPTED, render_attempts=0, video_path=None, video_sha256=None,
                        handoff_attempts=attempt - 1,  # a deploy does not use up a try
                        detail="The video was not on this server any more (a deploy clears it); rendering it again.")
            return f"Piece {piece_id}: video missing, rendered again first." if ok else replaced

        captions = json.loads(piece.captions)
        text = post_text(captions)
        probe = json.loads(piece.qa or "{}").get("probe") or {}
        seconds = float((probe.get("format") or {}).get("duration") or 0) if name_is_video(piece) else None
        picture = next((s for s in probe.get("streams") or [] if s.get("codec_type") == "video"), {})
        name = media_name(piece)
        if problems := post_problems(text, captions, name, video.stat().st_size, seconds,
                                     picture.get("width"), picture.get("height")):
            if not settle(status=FAILED):
                return replaced
            _failed(services, session, piece, idea, "The post could not be prepared for the social poster.",
                    "; ".join(problems))
            return f"Piece {piece_id}: the poster's rules would refuse it."

        if piece.revision > 0:
            return _hand_off_revision(services, session, drive, piece, idea, settle, replaced, look_again, fail,
                                      video, name, text)

        try:
            folders = drive.child_folders(root)
            inbox = folders.get(INBOX_FOLDER)
            if inbox is None:
                raise LookupError(f"The poster's {INBOX_FOLDER} folder is not in the Drive folder {root}.")
            if piece.drive_folder_id:  # an earlier attempt made a folder: where is it now?
                where = locate(drive, root, piece.drive_folder_id)
                if where == ARRIVED:  # never send twice
                    return _sent(services, session, piece, idea, settle, replaced, "it had already reached the poster")
                if where == UNSURE:
                    return look_again("Drive did not answer whether its folder reached the poster; looking again.")
                _trash_quietly(drive, piece.drive_folder_id)  # half built: thrown away
            if attempt > MAX_HANDOFF_ATTEMPTS:  # only came back to see whether its folder had arrived
                raise GaveUp("Interrupted during the hand-off on every attempt.")
            workspace = folders.get(WORKSPACE_FOLDER) or drive.create_folder(root, WORKSPACE_FOLDER)
            folder = drive.create_folder(workspace, folder_name(piece.run_date, idea.title))
            if not settle(drive_folder_id=folder):  # saved before anything goes in, so a crash can be told apart
                _trash_quietly(drive, folder)
                return replaced
            drive.upload(folder, name, MEDIA_TYPES[Path(name).suffix], path=video)
            drive.upload(folder, POST_FILE, "text/plain", data=text.encode("utf-8"))
            if not settle():  # last look before the one step the poster sees
                _trash_quietly(drive, folder)
                return replaced
            drive.move(folder, inbox)
        except Exception as exc:
            log.warning("Piece %s: hand-off attempt %s failed: %s", piece_id, attempt, exc)
            where = locate(drive, root, piece.drive_folder_id) if piece.drive_folder_id else NOT_ARRIVED
            if where == ARRIVED:  # the move went through; only its answer was lost
                return _sent(services, session, piece, idea, settle, replaced, "sent to the founder for approval")
            if where == UNSURE:  # never fail a post the founder may already have
                return look_again(f"Drive did not answer ({type(exc).__name__}: {exc}); looking again.")
            if attempt < MAX_HANDOFF_ATTEMPTS and not isinstance(exc, GaveUp):
                ok = settle(status=RENDERED, detail=f"Hand-off tried again: {type(exc).__name__}: {exc}"[:2000])
                return f"Piece {piece_id} will be handed off again: {exc}" if ok else replaced
            _trash_quietly(drive, piece.drive_folder_id)
            if not settle(status=FAILED):
                return replaced
            _failed(services, session, piece, idea, "The post could not be put in the social poster's Drive folder.",
                    f"{type(exc).__name__}: {exc}")
            return f"Piece {piece_id}: the hand-off failed {MAX_HANDOFF_ATTEMPTS} times."
        return _sent(services, session, piece, idea, settle, replaced, "sent to the founder for approval")


def _hand_off_revision(services, session, drive: Drive, piece: Piece, idea: Idea, settle, replaced: str, look_again,
                       fail, video: Path, name: str, text: str) -> str:
    """A remade version goes back in the same folder: its files replaced while it sits in Rejected, then the folder
    moved to Inbox, which the poster takes as a new version for the founder. Arrived means: in a poster folder
    other than Rejected, holding this version's video (named with its number)."""
    root = services.settings.drive_root_folder_id
    folder = piece.drive_folder_id
    try:
        where = place(drive, root, folder)
        if where == UNSURE:
            return look_again("Drive did not answer where the post's folder is; looking again.")
        if where == GONE:
            if not settle(status=WITHDRAWN, detail="Its folder was deleted from the poster's Drive."):
                return replaced
            return f"Piece {piece.id}: its folder was deleted; withdrawn."
        files = drive.child_files(folder)
        if where in POSTER_FOLDERS and where != REJECTED_FOLDER:
            if name in files:  # this version reached the poster before an interruption
                return _sent(services, session, piece, idea, settle, replaced, "the new version had already reached the poster")
            if where == "Posted":  # an earlier version was sent again by hand and went out: following marks it
                ok = settle(status=WITH_MARKETING, detail="An earlier version was sent again by hand and posted.")
                return f"Piece {piece.id}: an earlier version was posted by hand." if ok else replaced
            return _leave_for_marketing(services, session, piece, idea, settle, replaced,
                                        "Its folder was moved out of Rejected by hand before the new version went in, so "
                                        "the new version was not sent.")
        if where != REJECTED_FOLDER:
            return _leave_for_marketing(services, session, piece, idea, settle, replaced,
                                        "Its folder is no longer in the poster's folders, so the new version was not sent.")
        # The old version out, and the poster's notes from that round too (feedback.txt, needs-fixing.txt): the
        # poster writes fresh ones, so a later rejection can never be read with an earlier round's words.
        for file_name, file_id in files.items():
            if not file_name.startswith("."):
                drive.trash(file_id)
        drive.upload(folder, name, MEDIA_TYPES[Path(name).suffix], path=video)
        drive.upload(folder, POST_FILE, "text/plain", data=text.encode("utf-8"))
        if not settle():  # last look before the one step the poster sees
            return replaced
        inbox = drive.child_folders(root).get(INBOX_FOLDER)
        if inbox is None:
            raise LookupError(f"The poster's {INBOX_FOLDER} folder is not in the Drive folder {root}.")
        drive.move(folder, inbox)
    except Exception as exc:
        log.warning("Piece %s: hand-off of version %s failed: %s", piece.id, piece.revision + 1, exc)
        where = place(drive, root, folder)
        if where in POSTER_FOLDERS and where != REJECTED_FOLDER:
            try:
                arrived = name in drive.child_files(folder)
            except Exception:
                arrived = None
            if arrived:
                return _sent(services, session, piece, idea, settle, replaced, "sent to the founder for approval")
        if where == UNSURE or (where in POSTER_FOLDERS and where != REJECTED_FOLDER):
            return look_again(f"Drive did not answer clearly ({type(exc).__name__}: {exc}); looking again.")
        if piece.handoff_attempts < MAX_HANDOFF_ATTEMPTS:
            ok = settle(status=RENDERED, detail=f"Hand-off tried again: {type(exc).__name__}: {exc}"[:2000])
            return f"Piece {piece.id} will be handed off again: {exc}" if ok else replaced
        return _leave_for_marketing(services, session, piece, idea, settle, replaced,
                                    "The new version could not be put in the poster's Drive folder.",
                                    f"{type(exc).__name__}: {exc}")
    return _sent(services, session, piece, idea, settle, replaced, "sent to the founder for approval")


def _leave_for_marketing(services, session, piece: Piece, idea: Idea, settle, replaced: str, why: str,
                         technical: str | None = None) -> str:
    if not settle(status=WITH_MARKETING, detail=f"{why} {technical or ''}".strip()[:2000]):
        return replaced
    tell_left_for_marketing(services, session, piece, idea, why, technical)
    return f"Piece {piece.id}: left for marketing. {why}"


def name_is_video(piece: Piece) -> bool:
    return media_name(piece).endswith(".mp4")


def _holds(drive: Drive, folder_id: str, file_name: str) -> bool | None:
    """Whether the folder holds the file; None when Drive did not answer."""
    try:
        return file_name in drive.child_files(folder_id)
    except Exception:
        return None


def _trash_quietly(drive: Drive, folder_id: str | None) -> None:
    """Throw a half-built folder away; one left behind is harmless (the poster never reads the workspace)."""
    if not folder_id:
        return
    try:
        drive.trash(folder_id)
    except Exception:
        log.warning("Could not throw away the half-built Drive folder %s", folder_id)


def _sent(services: Services, session, piece: Piece, idea: Idea, settle, replaced: str, how: str) -> str:
    if not settle(status=WITH_POSTER, detail=None, handed_off_at=utcnow()):
        return replaced
    _tell_marketing(services, session, piece, idea)
    return f"Piece {piece.id}: {how}."


def _tell_marketing(services: Services, session, piece: Piece, idea: Idea) -> None:
    template = TEMPLATES.get(piece.template or "")
    variables = json.loads(piece.variables or "{}")
    shown = shown_in_order(variables, template) if template else list(variables.values())
    captions = json.loads(piece.captions)
    version = (f"A new version (version {piece.revision + 1}) of \"{idea.title}\", made from the founder's feedback, "
               if piece.revision else f"\"{idea.title}\" ")
    answered = [f"The feedback it answers:\n{piece.feedback}"] if piece.revision and piece.feedback else []
    text = "\n\n".join([
        f"{version}went to the founder for approval in the social poster. Once approved, it goes out the "
        "next weekday at 9:00 AM Central on Facebook, Instagram and LinkedIn.",
        *answered,
        f"The post folder: {drive_link(piece.drive_folder_id)}\nTo withdraw it, delete that folder before it is approved.",
        "On screen, in order:\n" + "\n".join(f"- {line}" for line in shown),
        *[f"{name} caption:\n{captions[key]}" for key, name in (("facebook", "Facebook"), ("instagram", "Instagram"),
                                                                ("linkedin", "LinkedIn"))],
    ])
    notices.notify_once(
        session, services.mailer, key=f"piece-sent:{piece.id}:{piece.revision}",
        recipients=services.settings.marketing_emails, text=text,
        subject=(f"New version sent to the founder: \"{idea.title}\"" if piece.revision
                 else f"Sent to the founder for approval: \"{idea.title}\""),
    )


def _retry_stuck_handoffs(services: Services, session, now: datetime) -> None:
    """Always back to rendered, even after the last attempt: the next one first looks where its folder is (sent if
    it reached the poster), checks the day is not past, and only fails when Drive clearly says it never arrived."""
    for piece in session.scalars(select(Piece).where(Piece.status == HANDING_OFF)).all():
        if now - _aware(piece.updated_at, now) >= HANDOFF_STUCK_AFTER:
            piece.status, piece.detail, piece.updated_at = RENDERED, "Hand-off interrupted; looked at again.", now
            session.commit()
