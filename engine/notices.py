"""Alert emails, one per incident, never lost.

notify_once() stores the alert, then tries to email it. Later sightings of
the same open incident are only counted. If the email fails (Resend down, a
timeout), the alert stays stored as unsent and send_pending(), which every
scheduler tick calls, tries again. A failed email never raises into the
caller, so a mail outage cannot stop a job or block paid work.

resolve() closes an incident; the same key seen again later is a new
incident and emails again.
"""

from __future__ import annotations

import logging
from html import escape

from sqlalchemy import select
from sqlalchemy.orm import Session

from .mailer import Email, Mailer
from .models import Notice, utcnow

log = logging.getLogger(__name__)


def notify_once(session: Session, mailer: Mailer, *, key: str, subject: str, text: str, recipients: list[str]) -> bool:
    """Record an incident and email it unless it is already open. True when an email went out now."""
    notice = session.scalar(select(Notice).where(Notice.key == key))
    now = utcnow()
    if notice is not None and notice.resolved_at is None:
        notice.last_seen_at = now
        notice.times_seen += 1
        session.commit()
        return _try_send(session, mailer, notice) if notice.sent_at is None else False
    if notice is None:
        notice = Notice(key=key)
        session.add(notice)
    notice.subject = subject
    notice.body = text
    notice.recipients = ",".join(recipients)
    notice.opened_at = now
    notice.last_seen_at = now
    notice.sent_at = None
    notice.times_seen = 1
    notice.resolved_at = None
    session.commit()
    return _try_send(session, mailer, notice)


def send_pending(session: Session, mailer: Mailer) -> int:
    """Retry every open alert whose email has not gone out. Returns how many went now."""
    pending = session.scalars(select(Notice).where(Notice.sent_at.is_(None), Notice.resolved_at.is_(None))).all()
    return sum(_try_send(session, mailer, notice) for notice in pending)


def resolve(session: Session, key: str) -> None:
    notice = session.scalar(select(Notice).where(Notice.key == key))
    if notice is not None and notice.resolved_at is None:
        notice.resolved_at = utcnow()
        session.commit()


def _try_send(session: Session, mailer: Mailer, notice: Notice) -> bool:
    html = "".join(f"<p>{escape(part).replace(chr(10), '<br>')}</p>" for part in notice.body.split("\n\n"))
    # Stable for the life of the incident, so a retry after a timeout that Resend
    # did receive is not sent twice. strftime ignores the time zone, which SQLite drops.
    once_key = f"notice:{notice.key}:{notice.opened_at:%Y%m%d%H%M%S%f}"
    email = Email(to=notice.recipients.split(","), subject=notice.subject, text=notice.body, html=html, once_key=once_key)
    try:
        mailer.send(email)
    except Exception:
        log.exception("Alert email not sent, will retry on the next tick: %s", notice.subject)
        return False
    notice.sent_at = utcnow()
    session.commit()
    return True
