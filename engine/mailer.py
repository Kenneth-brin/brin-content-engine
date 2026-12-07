"""Sending email. Same design as brin-social-poster's mailer.

MAIL_BACKEND=file (the default) writes each email to OUTBOX_DIR as a .eml
file and sends nothing. MAIL_BACKEND=resend sends through Resend's HTTPS API
(Railway blocks outgoing SMTP). Bodies can hold links, so only subjects are
ever logged.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr
from pathlib import Path
from typing import Protocol

import requests

from .config import Settings

log = logging.getLogger(__name__)

RESEND_API_URL = "https://api.resend.com/emails"
RESEND_TIMEOUT = (10, 30)  # connect, read (seconds)


@dataclass
class InlineImage:
    content_id: str  # referenced from the HTML as cid:<content_id>
    filename: str
    data: bytes
    mime_type: str


@dataclass
class Email:
    to: list[str]
    subject: str
    text: str
    html: str
    images: list[InlineImage] = field(default_factory=list)
    # For an email that must go out once however often sending is retried:
    # the same key means the same email. None: every send is a new email.
    once_key: str | None = None


class Mailer(Protocol):
    def send(self, email: Email) -> None: ...


def build_message(email: Email, mail_from: str) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = email.subject
    message["From"] = mail_from
    message["To"] = ", ".join(email.to)
    address = parseaddr(mail_from)[1]
    message["Message-ID"] = make_msgid(domain=address.rpartition("@")[2] or None)
    message.set_content(email.text)
    message.add_alternative(email.html, subtype="html")
    if email.images:
        html_part = message.get_payload()[1]
        for image in email.images:
            maintype, _, subtype = image.mime_type.partition("/")
            html_part.add_related(
                image.data, maintype=maintype, subtype=subtype, cid=f"<{image.content_id}>",
                filename=image.filename, disposition="inline",
            )
    return message


class FileMailer:
    def __init__(self, outbox_dir: str, mail_from: str):
        self.outbox = Path(outbox_dir)
        self.mail_from = mail_from or "content@localhost"

    def send(self, email: Email) -> None:
        if not email.to:
            raise ValueError("email has no recipients")
        self.outbox.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        slug = re.sub(r"[^A-Za-z0-9]+", "-", email.subject).strip("-")[:60]
        (self.outbox / f"{stamp}-{slug}.eml").write_bytes(build_message(email, self.mail_from).as_bytes())
        log.info("Email written to the outbox folder, not sent: %s", email.subject)


class MailError(RuntimeError):
    """Resend did not take the email. The message never holds the key or the body."""


class ResendMailer:
    def __init__(self, api_key: str, mail_from: str, session: requests.Session | None = None):
        self._api_key = api_key
        self.mail_from = mail_from
        self.session = session or requests.Session()

    def __repr__(self) -> str:  # never show the key
        return f"ResendMailer(mail_from={self.mail_from!r})"

    def payload(self, email: Email) -> dict:
        body = {"from": self.mail_from, "to": list(email.to), "subject": email.subject, "html": email.html, "text": email.text}
        if email.images:
            body["attachments"] = [
                {
                    "filename": image.filename,
                    "content": base64.b64encode(image.data).decode("ascii"),
                    "content_type": image.mime_type,
                    "content_id": image.content_id,
                }
                for image in email.images
            ]
        return body

    def send(self, email: Email) -> None:
        if not email.to:
            raise ValueError("email has no recipients")
        key = hashlib.sha256(email.once_key.encode("utf-8")).hexdigest() if email.once_key else uuid.uuid4().hex
        try:
            response = self.session.post(
                RESEND_API_URL,
                json=self.payload(email),
                timeout=RESEND_TIMEOUT,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "User-Agent": "brin-content-engine/0.1",
                    "Idempotency-Key": key,
                },
            )
        except requests.RequestException as exc:
            raise MailError(f"Could not reach Resend ({type(exc).__name__}).") from None
        # A repeat of an email Resend already took comes back 200 with the original
        # answer. A 409 means it was NOT sent (same key with different content, or
        # the same key still in flight), so it is an error and the caller retries.
        if response.status_code != 200:
            raise MailError(f"Resend refused the email (HTTP {response.status_code}): {response.text[:300]}")
        log.info("Email sent: %s", email.subject)


def make_mailer(settings: Settings) -> Mailer:
    if settings.mail_backend == "resend":
        return ResendMailer(settings.resend_api_key or "", settings.mail_from)
    return FileMailer(settings.outbox_dir, settings.mail_from)
