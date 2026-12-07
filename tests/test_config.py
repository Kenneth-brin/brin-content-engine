from decimal import Decimal

import pytest

from engine.config import Settings, SettingsError, normalise_database_url, procrastinate_conninfo


def test_defaults_touch_nothing_real():
    s = Settings.from_env({})
    assert s.run_jobs is False
    assert s.mail_backend == "file"
    assert s.monthly_spend_cap_usd is None  # no cap means no paid work
    assert s.database_url.startswith("sqlite")
    assert s.run_days == frozenset({0, 1, 2, 3, 4})


def test_run_jobs_needs_its_settings_and_names_only_the_missing_ones():
    with pytest.raises(SettingsError) as err:
        Settings.from_env({"RUN_JOBS": "1", "FOUNDER_EMAIL": "secret-founder@example.test"})
    message = str(err.value)
    for name in ("DATABASE_URL", "MAIL_FROM", "OPS_EMAIL", "MONTHLY_SPEND_CAP_USD"):
        assert name in message
    assert "secret-founder" not in message


def test_only_exactly_one_switches_jobs_on():
    assert Settings.from_env({"RUN_JOBS": "true"}).run_jobs is False
    assert Settings.from_env({"RUN_JOBS": "0"}).run_jobs is False


def test_resend_needs_a_key_and_a_sender():
    with pytest.raises(SettingsError, match="RESEND_API_KEY"):
        Settings.from_env({"MAIL_BACKEND": "resend", "MAIL_FROM": "a@b.test"})
    with pytest.raises(SettingsError, match="MAIL_FROM"):
        Settings.from_env({"MAIL_BACKEND": "resend", "RESEND_API_KEY": "re_x"})
    with pytest.raises(SettingsError, match="MAIL_BACKEND"):
        Settings.from_env({"MAIL_BACKEND": "smtp"})


@pytest.mark.parametrize("raw,expected", [("150", Decimal("150")), ("$150", Decimal("150")), (" 99.50 ", Decimal("99.50"))])
def test_spend_cap_parsing(raw, expected):
    assert Settings.from_env({"MONTHLY_SPEND_CAP_USD": raw}).monthly_spend_cap_usd == expected


@pytest.mark.parametrize("raw", ["abc", "0", "-5", "Infinity", "inf", "1e400", "NaN", "sNaN"])
def test_bad_spend_cap_is_refused(raw):
    with pytest.raises(SettingsError, match="MONTHLY_SPEND_CAP_USD"):
        Settings.from_env({"MONTHLY_SPEND_CAP_USD": raw})


def test_run_days():
    assert Settings.from_env({"RUN_DAYS": "Mon, Wednesday,sat"}).run_days == frozenset({0, 2, 5})
    with pytest.raises(SettingsError, match="RUN_DAYS"):
        Settings.from_env({"RUN_DAYS": "mon,funday"})


def test_alerts_go_to_ops_and_founder_once_each():
    s = Settings.from_env({"OPS_EMAIL": "k@x.test, f@x.test", "FOUNDER_EMAIL": "f@x.test", "MARKETING_EMAIL": "m@x.test"})
    assert s.alert_recipients == ["k@x.test", "f@x.test"]


def test_database_urls():
    assert normalise_database_url("postgres://u:p@h:5432/d") == "postgresql+psycopg://u:p@h:5432/d"
    assert normalise_database_url("postgresql://u:p@h/d") == "postgresql+psycopg://u:p@h/d"
    assert procrastinate_conninfo("postgresql+psycopg://u:p@h/d") == "postgresql://u:p@h/d"
    assert procrastinate_conninfo("sqlite:///engine.db") is None


def test_check_settings_command_stops_on_bad_settings(monkeypatch, capsys):
    """start.sh runs this first, so a misconfigured service stops at once with a plain message."""
    from engine.__main__ import main

    for name in ("RUN_JOBS", "RESEARCH_OPTIONS", "ANTHROPIC_API_KEY", "MAIL_BACKEND"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RUN_JOBS", "1")
    assert main(["check-settings"]) == 1
    assert "RUN_JOBS=1 needs these settings" in capsys.readouterr().err
    monkeypatch.delenv("RUN_JOBS")
    assert main(["check-settings"]) == 0
    assert "Settings OK" in capsys.readouterr().out
