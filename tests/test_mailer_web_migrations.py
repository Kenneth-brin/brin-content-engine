"""Mailer, health check, migrations and the worker wiring."""

import io
from email import message_from_bytes

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from engine.config import ROOT, SettingsError
from engine.db import include_in_migrations, make_engine, make_session_factory
from engine.mailer import Email, FileMailer, MailError, ResendMailer
from engine.services import Services
from engine.web import create_app
from tests.conftest import FakeMailer, make_settings

EMAIL = Email(to=["a@x.test"], subject="Hello there", text="plain", html="<p>html</p>", once_key="k1")


def test_file_mailer_writes_and_sends_nothing(tmp_path):
    FileMailer(str(tmp_path), "Brin <c@x.test>").send(EMAIL)
    [path] = list(tmp_path.glob("*.eml"))
    message = message_from_bytes(path.read_bytes())
    assert message["Subject"] == "Hello there" and message["To"] == "a@x.test"


class FakeResponse:
    def __init__(self, status, text=""):
        self.status_code, self.text = status, text


class FakeSession:
    def __init__(self, status=200):
        self.status, self.calls = status, []

    def post(self, url, json, timeout, headers):
        self.calls.append((url, json, headers))
        return FakeResponse(self.status, "refused")


def test_resend_payload_and_idempotency():
    session = FakeSession()
    mailer = ResendMailer("re_secret", "Brin <c@x.test>", session=session)
    mailer.send(EMAIL)
    mailer.send(EMAIL)
    (url, body, headers), (_, _, headers2) = session.calls
    assert url == "https://api.resend.com/emails"
    assert body["to"] == ["a@x.test"] and body["subject"] == "Hello there"
    assert headers["Authorization"] == "Bearer re_secret"
    assert headers["Idempotency-Key"] == headers2["Idempotency-Key"]  # same once_key, same email
    assert "re_secret" not in repr(mailer)


def test_resend_409_means_not_sent():
    """Reviewer finding 7: a 409 used to be taken as 'already sent' and the email dropped."""
    with pytest.raises(MailError, match="409"):
        ResendMailer("re_x", "c@x.test", session=FakeSession(409)).send(EMAIL)


def test_resend_refusal_raises_without_the_key():
    try:
        ResendMailer("re_secret", "c@x.test", session=FakeSession(422)).send(EMAIL)
    except Exception as exc:
        assert "422" in str(exc) and "re_secret" not in str(exc)
    else:
        raise AssertionError("expected a refusal")


def test_health_ok(services):
    response = TestClient(create_app(services)).get("/health")
    assert response.status_code == 200 and response.json() == {"ok": True}


def test_health_reports_an_unreachable_database():
    engine = make_engine("sqlite:////no-such-folder/anywhere/engine.db")  # fails at once
    broken = Services(make_settings(), engine, make_session_factory(engine), FakeMailer())
    response = TestClient(create_app(broken)).get("/health")
    assert response.status_code == 503 and response.json()["ok"] is False


def test_health_reports_a_settings_problem_as_such(monkeypatch):
    """Reviewer finding 12: a settings error used to show as 'database unreachable'."""
    from engine import web

    def bad_settings():
        raise SettingsError("RUN_JOBS=1 needs these settings: OPS_EMAIL")

    monkeypatch.setattr(web, "get_services", bad_settings)
    response = TestClient(create_app()).get("/health")
    assert response.status_code == 503 and response.json() == {"ok": False, "settings": "invalid"}


def test_migration_checks_leave_procrastinate_tables_alone():
    """Reviewer finding 8: alembic check used to propose dropping the whole queue."""
    assert include_in_migrations("procrastinate_jobs", "table", {}) is False
    assert include_in_migrations("job_runs", "table", {}) is True
    assert include_in_migrations(None, "schema", {}) is True


def test_offline_migration_writes_the_sql():
    """Reviewer finding 11: alembic upgrade head --sql used to crash."""
    buffer = io.StringIO()
    config = Config(str(ROOT / "alembic.ini"), output_buffer=buffer)
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.attributes["database_url"] = "postgresql+psycopg://u:p@localhost/none"  # never connected to
    command.upgrade(config, "head", sql=True)
    sql = buffer.getvalue()
    assert "CREATE TABLE job_runs" in sql and "procrastinate_jobs" in sql and "::" in sql
    assert "%%" not in sql  # percent signs left as written, or Procrastinate's functions break


def test_migrations_up_and_down_on_sqlite(tmp_path):
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    tables = set(inspect(create_engine(url)).get_table_names())
    assert {"job_runs", "usage_entries", "notices", "engine_state", "research_plans", "research_runs", "evidence",
            "evidence_clusters", "idea_batches", "ideas", "day_picks", "idea_links", "pieces"} <= tables
    command.downgrade(config, "base")
    assert set(inspect(create_engine(url)).get_table_names()) <= {"alembic_version"}


def test_worker_registers_the_five_minute_tick():
    from engine import worker

    assert "tick" in worker.app.tasks
    crons = [p.cron for p in worker.app.periodic_registry.periodic_tasks.values()]
    assert crons == ["*/5 * * * *"]
