"""Withdrawing a post from the dashboard, and the weekly review. Drive is the hand-off tests' in-memory stand-in."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from engine.content.handoff import process_handoffs
from engine.dashboard import views
from engine.dashboard.withdraw import withdraw
from engine.models import POSTED, RENDERED, RENDERING, SCRIPTED, WITH_POSTER, WITHDRAWN, Idea, IdeaBatch, Piece
from engine.web import create_app
from tests.test_content import NOW, TODAY, content_services, piece  # noqa: F401
from tests.test_handoff import FakeDrive, inbox_posts, rendered  # noqa: F401

WHO = "ops@example.test"


def _with_poster(services, session, drive):
    process_handoffs(services, drive=drive, now=NOW)
    p = piece(session)
    assert p.status == WITH_POSTER and inbox_posts(drive) == [p.drive_folder_id]
    return p


def _status(session):
    session.expire_all()
    return piece(session).status


def test_a_post_not_sent_yet_is_withdrawn_and_never_sent(rendered, session):  # noqa: F811
    drive = FakeDrive()
    result = withdraw(rendered, piece(session).id, WHO, drive=drive, now=NOW)
    assert result.ok and _status(session) == WITHDRAWN
    assert piece(session).detail == f"Withdrawn from the dashboard by {WHO}."
    process_handoffs(rendered, drive=drive, now=NOW)
    assert inbox_posts(drive) == [] and _status(session) == WITHDRAWN


@pytest.mark.parametrize("folder", ["Inbox", "Waiting for approval"])
def test_a_post_the_founder_has_not_decided_on_goes_in_the_bin(rendered, session, folder):  # noqa: F811
    drive = FakeDrive()
    p = _with_poster(rendered, session, drive)
    drive.items[p.drive_folder_id]["parent"] = drive.named("root", folder)
    result = withdraw(rendered, p.id, WHO, drive=drive, now=NOW)
    assert result.ok and "poster cancels it" in result.message
    assert drive.items[p.drive_folder_id]["trashed"] and _status(session) == WITHDRAWN


@pytest.mark.parametrize("folder", ["Approved", "Posted", "Rejected", "Needs fixing", "Failed"])
def test_a_post_the_founder_has_decided_on_is_left_alone(rendered, session, folder):  # noqa: F811
    drive = FakeDrive()
    p = _with_poster(rendered, session, drive)
    drive.items[p.drive_folder_id]["parent"] = drive.named("root", folder)
    result = withdraw(rendered, p.id, WHO, drive=drive, now=NOW)
    assert not result.ok and not drive.items[p.drive_folder_id]["trashed"] and _status(session) == WITH_POSTER


def test_drive_not_answering_changes_nothing(rendered, session):  # noqa: F811
    drive = FakeDrive()
    p = _with_poster(rendered, session, drive)
    drive.fail["parents"] = 1
    unsure = withdraw(rendered, p.id, WHO, drive=drive, now=NOW)
    assert not unsure.ok and "did not answer" in unsure.message
    drive.fail["trash"] = 1
    failed = withdraw(rendered, p.id, WHO, drive=drive, now=NOW)
    assert not failed.ok and "did not answer" in failed.message
    assert not drive.items[p.drive_folder_id]["trashed"] and _status(session) == WITH_POSTER
    assert withdraw(rendered, p.id, WHO, drive=drive, now=NOW).ok  # and works once Drive answers


def test_a_decision_landing_at_the_same_moment_is_never_overwritten(rendered, session):  # noqa: F811
    """The founder's decision is recorded while the folder goes in the bin: the piece keeps it."""
    drive = FakeDrive()
    p = _with_poster(rendered, session, drive)
    real_trash = drive.trash

    def trash_while_tracking_records_a_post(item_id):
        real_trash(item_id)
        with rendered.sessions() as other:
            other.get(Piece, p.id).status = POSTED
            other.commit()

    drive.trash = trash_while_tracking_records_a_post
    result = withdraw(rendered, p.id, WHO, drive=drive, now=NOW)
    assert result.ok and "in the bin" in result.message and _status(session) == POSTED


def test_a_folder_already_deleted_is_simply_withdrawn(rendered, session):  # noqa: F811
    drive = FakeDrive()
    p = _with_poster(rendered, session, drive)
    drive.items[p.drive_folder_id]["trashed"] = True
    drive.calls.clear()
    assert withdraw(rendered, p.id, WHO, drive=drive, now=NOW).ok and _status(session) == WITHDRAWN
    assert "trash" not in drive.calls


def test_a_half_built_folder_goes_in_the_bin_with_the_post(rendered, session):  # noqa: F811
    drive = FakeDrive()
    workspace = drive.create_folder("root", "Content engine workspace")
    half = drive.create_folder(workspace, "half built")
    p = piece(session)
    p.drive_folder_id = half
    session.commit()
    assert withdraw(rendered, p.id, WHO, drive=drive, now=NOW).ok
    assert drive.items[half]["trashed"] and _status(session) == WITHDRAWN


@pytest.mark.parametrize("status", [RENDERING, "scripting", "handing_off", "reading_feedback"])
def test_a_post_being_worked_on_is_not_withdrawn(rendered, session, status):  # noqa: F811
    p = piece(session)
    p.status = status
    session.commit()
    result = withdraw(rendered, p.id, WHO, drive=FakeDrive(), now=NOW)
    assert not result.ok and "Try again in a minute" in result.message and _status(session) == status


@pytest.mark.parametrize("status", [POSTED, WITHDRAWN, "not_posted", "failed", "with_marketing", "rejected"])
def test_a_finished_post_is_not_withdrawn(rendered, session, status):  # noqa: F811
    p = piece(session)
    p.status = status
    session.commit()
    assert not withdraw(rendered, p.id, WHO, drive=FakeDrive(), now=NOW).ok and _status(session) == status


def test_no_such_post(rendered):  # noqa: F811
    assert withdraw(rendered, 999, WHO, drive=FakeDrive(), now=NOW) is None


def test_withdraw_through_the_api(rendered, session):  # noqa: F811
    rendered.settings.internal_api_token = "s" * 40
    api = TestClient(create_app(rendered))
    api.headers["X-Internal-Token"] = "s" * 40
    p = piece(session)
    assert api.post(f"/api/dash/posts/{p.id}/withdraw").status_code == 401  # signed in only
    api.post("/api/dash/sign-in", json={"email": WHO})
    token = rendered.mailer.sent[-1].text.split("/sign-in/")[1].split()[0]
    session_token = api.post("/api/dash/sign-in/complete", json={"token": token}).json()["session"]
    headers = {"Authorization": f"Bearer {session_token}"}
    assert api.get(f"/api/dash/posts/{p.id}", headers=headers).json()["can_withdraw"] is True
    done = api.post(f"/api/dash/posts/{p.id}/withdraw", headers=headers)
    assert done.status_code == 200 and done.json()["ok"] is True and _status(session) == WITHDRAWN
    again = api.post(f"/api/dash/posts/{p.id}/withdraw", headers=headers)
    assert again.status_code == 409 and api.get(f"/api/dash/posts/{p.id}", headers=headers).json()["can_withdraw"] is False


# ---------------------------------------------------------------- the weekly review


def test_weeks_group_posts_monday_to_sunday_newest_first(rendered, session):  # noqa: F811
    first = piece(session)  # picked on TODAY, a Tuesday
    first.status, first.feedback = "not_posted", "Not this one."
    idea = session.get(Idea, first.idea_id)
    batch = IdeaBatch(run_date=TODAY - timedelta(days=7), slot=0, kind="morning", status="sent")
    session.add(batch)
    session.flush()
    older = Idea(batch_id=batch.id, rank=1, title="Last week's", format="image", stream="PP-01", hook="h", angle="a",
                 cta="c", label=idea.label, evidence_summary="", sources="[]", status="published")
    session.add(older)
    session.flush()
    session.add(Piece(idea_id=older.id, run_date=TODAY - timedelta(days=7), format="image", status=POSTED))
    session.commit()

    out = views.weeks(rendered, count=3, now=NOW)["weeks"]
    monday = TODAY - timedelta(days=TODAY.weekday())
    assert [w["start"] for w in out] == [monday.isoformat(), (monday - timedelta(weeks=1)).isoformat(),
                                         (monday - timedelta(weeks=2)).isoformat()]
    assert out[0]["this_week"] and out[0]["end"] == (monday + timedelta(days=6)).isoformat()
    assert [p["feedback"] for p in out[0]["posts"]] == ["Not this one."]
    assert out[0]["counts"]["stopped"] == 1 and out[1]["counts"]["done"] == 1
    assert [p["title"] for p in out[1]["posts"]] == ["Last week's"] and out[2]["posts"] == []
    assert TODAY.weekday() == 1 and isinstance(monday, date)  # the fixture's day is a Tuesday


def test_scripted_and_rendered_posts_can_be_withdrawn():
    from engine.dashboard.withdraw import can_withdraw

    assert all(can_withdraw(s) for s in ("waiting", SCRIPTED, RENDERED, WITH_POSTER))
    assert not any(can_withdraw(s) for s in (RENDERING, POSTED, WITHDRAWN, "rejected"))
