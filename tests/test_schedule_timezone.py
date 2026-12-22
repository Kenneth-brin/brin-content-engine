"""The schedule's time zone (SCHEDULE_TIMEZONE, 22 Dec 2026): the team works Manila hours, so the ideas email must
arrive at 8 AM Manila, not 8 AM US Central (10 PM in Manila)."""

from datetime import date, datetime, timezone

import pytest

from engine import config, costs, schedule
from engine.config import Settings, SettingsError, use_zone, zone_words
from engine.ideas import emails
from engine.ideas.links import cutoff_at
from engine.jobs import SLOTS
from engine.services import build_services
from tests.conftest import make_settings

MON_WED_FRI = frozenset({0, 2, 4})


def utc(*parts) -> datetime:
    return datetime(*parts, tzinfo=timezone.utc)


def test_the_setting_is_read_checked_and_defaults_to_central():
    assert Settings.from_env({}).schedule_timezone == "America/Chicago"
    assert Settings.from_env({"SCHEDULE_TIMEZONE": " Asia/Manila "}).schedule_timezone == "Asia/Manila"
    with pytest.raises(SettingsError, match="SCHEDULE_TIMEZONE"):
        Settings.from_env({"SCHEDULE_TIMEZONE": "Manila"})


def test_services_set_the_clock_from_their_settings(tmp_path):
    build_services(make_settings(database_url=f"sqlite:///{tmp_path / 'a.db'}", schedule_timezone="Asia/Manila"))
    assert config.zone().key == "Asia/Manila" and zone_words() == "Manila time"
    build_services(make_settings(database_url=f"sqlite:///{tmp_path / 'b.db'}"))
    assert config.zone().key == "America/Chicago" and zone_words() == "Central"


def test_on_manila_time_the_ideas_email_is_due_at_8_am_manila():
    use_zone("Asia/Manila")
    ideas = next(s for s in SLOTS if s.job == "ideas")
    wed_8am_manila = utc(2026, 12, 23, 0, 5)  # Wednesday 08:05 in Manila (Tuesday 18:05 in Chicago)
    assert (ideas, True) in schedule.due_slots(wed_8am_manila, MON_WED_FRI, SLOTS, set())
    assert schedule.today(wed_8am_manila) == date(2026, 12, 23)
    wed_8am_central = utc(2026, 12, 23, 14, 5)  # 22:05 in Manila: the window has closed, so it is skipped, not sent late
    assert (ideas, False) in schedule.due_slots(wed_8am_central, MON_WED_FRI, SLOTS, set())
    tue_in_manila = utc(2026, 12, 22, 0, 5)  # Tuesday morning in Manila is not a run day
    assert schedule.due_slots(tue_in_manila, MON_WED_FRI, SLOTS, set()) == []


def test_on_central_time_nothing_changes():
    ideas = next(s for s in SLOTS if s.job == "ideas")
    wed_8am_central = utc(2026, 12, 23, 14, 5)
    assert (ideas, True) in schedule.due_slots(wed_8am_central, MON_WED_FRI, SLOTS, set())
    assert cutoff_at(date(2026, 12, 23)) == utc(2026, 12, 23, 21, 0)


def test_the_cutoff_the_spend_month_and_the_words_follow_the_zone():
    use_zone("Asia/Manila")
    assert cutoff_at(date(2026, 12, 23)) == utc(2026, 12, 23, 7, 0)  # 3 PM Manila
    assert costs.month_key(utc(2026, 12, 31, 17, 0)) == "2027-01"  # already 1 January in Manila
    text = emails.ideas_email(date(2026, 12, 23), [], [], None).text
    assert "Pick by 3 PM Manila time." in text and "Central" not in text
    assert "Pick by 3 PM Manila time," in emails.reminder_email(date(2026, 12, 23), [], [], None).text
