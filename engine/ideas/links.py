"""Links in the ideas emails.

Each link carries a random token; only its SHA-256 digest is stored, so the
database never holds a usable link. Links are per recipient (so a pick says
who made it) and expire at the day's 3 PM cutoff (SCHEDULE_TIMEZONE). Opening a link only
shows a page: picking and suggesting are POSTs from that page, because email
security scanners open every link in an email.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import date, datetime, time, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import zone
from ..models import IdeaLink

PICK = "pick"
SUGGEST = "suggest"
CUTOFF = time(15, 0)  # in the schedule's zone


def digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def cutoff_at(day: date) -> datetime:
    """The day's 3 PM in the schedule's zone, in UTC."""
    return datetime.combine(day, CUTOFF, tzinfo=zone()).astimezone(timezone.utc)


def make_link(session: Session, *, purpose: str, batch_id: int, recipient: str, day: date, idea_id: int | None = None) -> str:
    token = secrets.token_urlsafe(32)
    session.add(IdeaLink(
        digest=digest(token), purpose=purpose, batch_id=batch_id, idea_id=idea_id, recipient=recipient,
        expires_at=cutoff_at(day),
    ))
    return token


def find(session: Session, token: str, purpose: str) -> IdeaLink | None:
    if not token or len(token) > 200:
        return None
    link = session.scalar(select(IdeaLink).where(IdeaLink.digest == digest(token)))
    return link if link is not None and link.purpose == purpose else None


def expired(link: IdeaLink, now: datetime) -> bool:
    expires = link.expires_at if link.expires_at.tzinfo else link.expires_at.replace(tzinfo=timezone.utc)
    return now >= expires
