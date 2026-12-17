"""Asking the social poster to email the founder a post's review link again, from the dashboard.

The poster alone emails review links, and only to the founder: the engine sends the post's Drive folder and the
shared secret (POSTER_API_TOKEN, the poster's ENGINE_API_TOKEN) and gets back a status, never a link, so the engine
still cannot approve or publish anything. The poster also decides which posts qualify (still waiting for approval)
and how often (at most once per post every 30 minutes); the engine only words its answer. Off unless POSTER_URL and
POSTER_API_TOKEN are both set.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import requests

from ..config import Settings
from ..models import WITH_POSTER, Piece
from ..services import Services

log = logging.getLogger(__name__)

TIMEOUT = (5, 30)  # connect, read: the poster sends the email before it answers

# The poster's answer, in plain words for the dashboard.
ANSWERS = {
    200: (True, "Sent: the review link is on its way to the founder's email."),
    429: (False, "Already sent in the last 30 minutes. It should be in the founder's inbox."),
    409: (False, "The founder has already decided on this post."),
    404: (False, "The social poster has no record of this post's folder."),
}
UNREACHABLE = "The social poster could not be reached. Nothing was sent."
NOT_SENT = "The social poster could not send it just now. Try again in a few minutes."


@dataclass(frozen=True)
class Result:
    ok: bool
    message: str


def can_ask(settings: Settings, status: str) -> bool:
    """Whether the dashboard offers the button for a post in this status."""
    return settings.poster_link_ready and status == WITH_POSTER


def ask_again(services: Services, piece_id: int, email: str, post=None) -> Result | None:
    """None when there is no such post. `post` defaults to requests.post (tests pass a stand-in)."""
    post = post or requests.post
    settings = services.settings
    with services.sessions() as session:
        piece = session.get(Piece, piece_id)
        if piece is None:
            return None
        status, folder = piece.status, piece.drive_folder_id
    if not settings.poster_link_ready:
        return Result(False, "This is not switched on yet: the engine is not connected to the social poster.")
    if status != WITH_POSTER or not folder:
        return Result(False, "Only a post waiting for the founder can have its review link sent again.")
    try:
        answer = post(
            f"{settings.poster_url}/internal/review-again",
            json={"folder_id": folder},
            headers={"X-Engine-Token": settings.poster_api_token},
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        log.warning("Piece %s: the poster could not be reached for its review link (%s)", piece_id, type(exc).__name__)
        return Result(False, UNREACHABLE)
    ok, message = ANSWERS.get(answer.status_code, (False, NOT_SENT))
    if answer.status_code not in ANSWERS:
        log.warning("Piece %s: the poster answered %s to the review link request", piece_id, answer.status_code)
    log.info("Piece %s: review link asked for again by %s: %s", piece_id, email, "sent" if ok else answer.status_code)
    return Result(ok, message)
