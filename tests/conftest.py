"""Shared test setup. No network: email goes to a fake, nothing paid is called.

TEST_DATABASE_URL set (CI's Postgres job) runs the database tests on
Postgres; unset, each test gets its own SQLite file.
"""

from __future__ import annotations

import os
from decimal import Decimal

import pytest

from engine.config import DEFAULT_KNOWLEDGE_BASE, Settings, _run_days
from engine.db import Base, make_engine, make_session_factory
from engine.services import Services


class FakeMailer:
    def __init__(self):
        self.sent = []
        self.fail = False

    def send(self, email):
        if self.fail:
            raise RuntimeError("mail down")
        self.sent.append(email)


def make_settings(**overrides) -> Settings:
    values = dict(
        database_url="sqlite://",
        run_jobs=True,
        mail_backend="file",
        mail_from="Brin Content <content@example.test>",
        resend_api_key=None,
        outbox_dir="outbox",
        founder_emails=["founder@example.test"],
        marketing_emails=["marketing@example.test"],
        ops_emails=["ops@example.test"],
        monthly_spend_cap_usd=Decimal("150"),
        run_days=_run_days(None),
        knowledge_base_path=DEFAULT_KNOWLEDGE_BASE,
    )
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def db_url(tmp_path):
    return os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{(tmp_path / 'test.db').as_posix()}"


@pytest.fixture
def services(db_url):
    engine = make_engine(db_url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    svc = Services(make_settings(database_url=db_url), engine, make_session_factory(engine), FakeMailer())
    yield svc
    Base.metadata.drop_all(engine)
    engine.dispose()


class RealCallAttempted(BaseException):
    """Not an Exception, so no `except Exception` in the engine can swallow it."""


@pytest.fixture(autouse=True)
def default_clock():
    """Every test starts and ends on the default schedule zone (a test may set another with use_zone)."""
    from engine.config import DEFAULT_TIMEZONE, use_zone

    use_zone(DEFAULT_TIMEZONE)
    yield
    use_zone(DEFAULT_TIMEZONE)


@pytest.fixture(autouse=True)
def no_real_claude(monkeypatch):
    """A test never makes a paid call: building a real Anthropic client fails the test, loudly."""
    import anthropic

    real = anthropic.Anthropic

    def guarded(*args, **kwargs):
        # The SDK tests bring their own local transport (no network); the engine never passes one.
        if kwargs.get("http_client") is not None:
            return real(*args, **kwargs)
        raise RealCallAttempted("A test tried to build a real Anthropic client. Pass a FakeClient.")

    monkeypatch.setattr(anthropic, "Anthropic", guarded)


@pytest.fixture
def session(services):
    with services.sessions() as s:
        yield s
