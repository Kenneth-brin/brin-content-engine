"""Signing in to the dashboard: an emailed link, no passwords.

Only the addresses in OPS_EMAIL and FOUNDER_EMAIL may sign in. Asking for a link always gets
the same answer, so the page never tells anyone which addresses are allowed. A link works once,
within LINK_MINUTES; it is used by pressing the page's button (a POST), because email scanners
open every link. A session lasts SESSION_DAYS, and ends at once if its address is taken out of
the settings. Only digests of links and sessions are stored, never the tokens.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import escape

from sqlalchemy import func, select, update

from ..mailer import Email
from ..models import DashboardLogin, DashboardSession, utcnow
from ..services import Services

log = logging.getLogger(__name__)

LINK_MINUTES = 15
SESSION_DAYS = 14
LINKS_PER_HOUR = 5  # per address
MAX_EMAIL_LENGTH = 320
MAX_TOKEN_LENGTH = 200


def digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)  # SQLite drops the zone


def allowed(services: Services, email: str) -> bool:
    return email in {a.lower() for a in services.settings.alert_recipients}


def normalise(email: str) -> str:
    return (email or "").strip().lower()[:MAX_EMAIL_LENGTH]


def request_link(services: Services, email: str, now: datetime | None = None) -> None:
    """Email a sign-in link if the address may sign in. Says nothing either way."""
    now = now or utcnow()
    email = normalise(email)
    if not email or not allowed(services, email):
        log.info("Dashboard sign-in asked for an address that may not sign in")
        return
    with services.sessions() as session:
        recent = session.scalar(select(func.count(DashboardLogin.id)).where(
            DashboardLogin.email == email, DashboardLogin.created_at >= now - timedelta(hours=1)))
        if recent >= LINKS_PER_HOUR:
            log.info("Dashboard sign-in links: hourly limit reached for one address")
            return
        token = secrets.token_urlsafe(32)
        session.add(DashboardLogin(digest=digest(token), email=email, created_at=now,
                                   expires_at=now + timedelta(minutes=LINK_MINUTES)))
        session.commit()
    url = f"{services.settings.public_base_url}/sign-in/{token}"
    text = (f"Open this link within {LINK_MINUTES} minutes to sign in to the content engine dashboard:\n\n{url}\n\n"
            "It works once. If you did not ask for it, ignore this email: nobody can sign in without it.")
    html = (f'<p>Open this link within {LINK_MINUTES} minutes to sign in to the content engine dashboard:</p>'
            f'<p><a href="{escape(url, quote=True)}">Sign in</a></p>'
            "<p>It works once. If you did not ask for it, ignore this email: nobody can sign in without it.</p>")
    services.mailer.send(Email(to=[email], subject="Your sign-in link for the content engine", text=text, html=html))


@dataclass(frozen=True)
class SignedIn:
    token: str
    email: str
    expires_at: datetime


def complete(services: Services, token: str, now: datetime | None = None) -> SignedIn | None:
    """Use a sign-in link: a new session, or None when the link is unknown, used, expired or
    its address may no longer sign in."""
    now = now or utcnow()
    if not token or len(token) > MAX_TOKEN_LENGTH:
        return None
    with services.sessions() as session:
        login = session.scalar(select(DashboardLogin).where(DashboardLogin.digest == digest(token)))
        if login is None or login.used_at is not None or now >= _aware(login.expires_at):
            return None
        if not allowed(services, login.email):
            return None
        # The claim: only one request can mark it used, however many arrive at once.
        claimed = session.execute(update(DashboardLogin).where(
            DashboardLogin.id == login.id, DashboardLogin.used_at.is_(None)).values(used_at=now))
        if claimed.rowcount != 1:
            session.rollback()
            return None
        session_token = secrets.token_urlsafe(32)
        expires = now + timedelta(days=SESSION_DAYS)
        session.add(DashboardSession(digest=digest(session_token), email=login.email, created_at=now, expires_at=expires))
        session.commit()
        return SignedIn(session_token, login.email, expires)


def who(services: Services, token: str, now: datetime | None = None) -> str | None:
    """The address a session token belongs to, or None."""
    now = now or utcnow()
    if not token or len(token) > MAX_TOKEN_LENGTH:
        return None
    with services.sessions() as session:
        row = session.scalar(select(DashboardSession).where(DashboardSession.digest == digest(token)))
        if row is None or row.revoked_at is not None or now >= _aware(row.expires_at):
            return None
        return row.email if allowed(services, row.email) else None


def sign_out(services: Services, token: str, now: datetime | None = None) -> None:
    if not token or len(token) > MAX_TOKEN_LENGTH:
        return
    with services.sessions() as session:
        session.execute(update(DashboardSession).where(
            DashboardSession.digest == digest(token), DashboardSession.revoked_at.is_(None)).values(revoked_at=now or utcnow()))
        session.commit()
