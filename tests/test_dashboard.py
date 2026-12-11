"""The dashboard's sign-in and private API. No network: email goes to the fake mailer."""

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from engine import state
from engine.config import Settings, SettingsError
from engine.dashboard import auth, views
from engine.models import (
    AUTO_PICKED, DROPPED, FRESH, SENT, WITH_POSTER, DashboardLogin, DayPick, EngineState, Idea, IdeaBatch, JobRun,
    Notice, Piece, UsageEntry,
)
from engine.web import create_app

SECRET = "s" * 40
NOW = datetime(2026, 12, 15, 16, 0, tzinfo=timezone.utc)  # 10:00 Central, a Tuesday
TODAY = date(2026, 12, 15)


@pytest.fixture
def api(services, tmp_path):
    services.settings.internal_api_token = SECRET
    services.settings.renders_dir = tmp_path / "renders"
    services.settings.renders_dir.mkdir()
    client = TestClient(create_app(services))
    client.headers["X-Internal-Token"] = SECRET
    return client


def _link_token(services) -> str:
    return re.search(r"/sign-in/([A-Za-z0-9_-]+)", services.mailer.sent[-1].text).group(1)


def _signed_in(api, services, email="ops@example.test") -> dict:
    assert api.post("/api/dash/sign-in", json={"email": email}).status_code == 200
    session = api.post("/api/dash/sign-in/complete", json={"token": _link_token(services)}).json()["session"]
    return {"Authorization": f"Bearer {session}"}


# ---------------------------------------------------------------- the private connection


def test_the_api_is_off_without_the_internal_token(services):
    client = TestClient(create_app(services))  # INTERNAL_API_TOKEN unset
    assert client.post("/api/dash/sign-in", json={"email": "ops@example.test"}).status_code == 503
    assert services.mailer.sent == []


def test_a_wrong_or_missing_internal_token_is_refused(api, services):
    for headers in ({"X-Internal-Token": "x" * 40}, {"X-Internal-Token": ""}):
        assert api.post("/api/dash/sign-in", json={"email": "ops@example.test"}, headers=headers).status_code == 403
    del api.headers["X-Internal-Token"]
    assert api.get("/api/dash/overview").status_code == 403
    assert services.mailer.sent == []


def test_a_short_internal_token_is_refused_by_the_settings():
    with pytest.raises(SettingsError, match="INTERNAL_API_TOKEN"):
        Settings.from_env({"INTERNAL_API_TOKEN": "too-short"})
    assert Settings.from_env({"INTERNAL_API_TOKEN": SECRET}).internal_api_token == SECRET


def test_the_marketing_pages_still_work_beside_the_api(api):
    assert api.get("/health").status_code == 200
    assert api.get("/pick/not-a-real-token").status_code == 404


# ---------------------------------------------------------------- signing in


def test_only_kenneth_and_the_founder_get_a_sign_in_link(api, services):
    answers = [api.post("/api/dash/sign-in", json={"email": e}).json()
               for e in ("marketing@example.test", "stranger@example.test", " Founder@Example.test ")]
    assert answers == [{"ok": True}] * 3  # the same answer whatever the address
    assert [m.to for m in services.mailer.sent] == [["founder@example.test"]]
    assert "/sign-in/" in services.mailer.sent[0].text and "15 minutes" in services.mailer.sent[0].text


def test_a_sign_in_link_works_once(api, services):
    api.post("/api/dash/sign-in", json={"email": "ops@example.test"})
    token = _link_token(services)
    first = api.post("/api/dash/sign-in/complete", json={"token": token})
    assert first.status_code == 200 and first.json()["email"] == "ops@example.test"
    again = api.post("/api/dash/sign-in/complete", json={"token": token})
    assert again.status_code == 400 and "session" not in again.json()


def test_only_a_digest_of_the_link_is_stored(api, services, session):
    api.post("/api/dash/sign-in", json={"email": "ops@example.test"})
    token = _link_token(services)
    row = session.scalar(select(DashboardLogin))
    assert row.digest == auth.digest(token) and token not in (row.digest, row.email)


def test_an_expired_link_does_not_sign_in(services):
    auth.request_link(services, "ops@example.test", now=NOW)
    token = _link_token(services)
    assert auth.complete(services, token, now=NOW + timedelta(minutes=auth.LINK_MINUTES)) is None
    assert auth.complete(services, token, now=NOW + timedelta(minutes=auth.LINK_MINUTES - 1)) is not None


def test_a_link_for_an_address_taken_out_of_the_settings_does_not_sign_in(services):
    auth.request_link(services, "founder@example.test", now=NOW)
    token = _link_token(services)
    services.settings.founder_emails = []
    assert auth.complete(services, token, now=NOW) is None


def test_sign_in_links_are_limited_per_hour(services):
    for n in range(auth.LINKS_PER_HOUR + 2):
        auth.request_link(services, "ops@example.test", now=NOW + timedelta(minutes=n))
    assert len(services.mailer.sent) == auth.LINKS_PER_HOUR
    auth.request_link(services, "ops@example.test", now=NOW + timedelta(minutes=61))
    assert len(services.mailer.sent) == auth.LINKS_PER_HOUR + 1  # the hour moved on


def test_a_session_ends_on_sign_out_on_expiry_and_when_its_address_is_removed(api, services):
    headers = _signed_in(api, services)
    assert api.get("/api/dash/me", headers=headers).json() == {"email": "ops@example.test"}
    assert api.get("/api/dash/me").status_code == 401
    assert api.get("/api/dash/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401

    session_token = headers["Authorization"][7:]
    later = datetime.now(timezone.utc) + timedelta(days=auth.SESSION_DAYS, minutes=1)
    assert auth.who(services, session_token, now=later) is None

    services.settings.ops_emails = []
    assert api.get("/api/dash/me", headers=headers).status_code == 401
    services.settings.ops_emails = ["ops@example.test"]
    assert api.get("/api/dash/me", headers=headers).status_code == 200

    api.post("/api/dash/sign-out", headers=headers)
    assert api.get("/api/dash/me", headers=headers).status_code == 401


# ---------------------------------------------------------------- what it shows


def _seed(session, renders_dir):
    batch = IdeaBatch(run_date=TODAY, slot=0, kind="morning", status=SENT, sent_at=NOW)
    session.add(batch)
    session.flush()
    top = Idea(batch_id=batch.id, rank=1, title="Missed calls at night", format="reel", stream="PP-01", hook="h",
               angle="a", cta="c", label=FRESH, evidence_summary="", sources="[]", status=AUTO_PICKED)
    dropped = Idea(batch_id=batch.id, rank=0, title="Dropped one", format="image", stream="PP-01", hook="h", angle="a",
                   cta="c", label="dropped", evidence_summary="", sources="[]", status=DROPPED)
    session.add_all([top, dropped])
    session.flush()
    session.add(DayPick(run_date=TODAY, idea_id=top.id, picked_by="the 3 PM cutoff", automatic=True, picked_at=NOW))
    video = renders_dir / "piece-1.mp4"
    video.write_bytes(b"fake mp4")
    piece = Piece(idea_id=top.id, run_date=TODAY, format="reel", template="three-things", status=WITH_POSTER,
                  script='{"time": "9:12 PM"}', captions='{"facebook": "F"}', qa='{"ok": true}', video_path=str(video),
                  drive_folder_id="folder123")
    session.add(piece)
    for step, cost, when in (("research.gather.A", "1.25", NOW), ("ideas.generate", "0.50", NOW),
                             ("ideas.review", "0.25", NOW - timedelta(days=1))):
        session.add(UsageEntry(step=step, provider="anthropic", model="claude-opus-5-5", cost_usd=Decimal(cost),
                               month="2026-12", created_at=when))
    session.add(Notice(key="piece-needs-fixing:1:0", subject="Content engine: the poster refused piece 1", body="b",
                       recipients="ops@example.test", opened_at=NOW))
    session.add(Notice(key="k2", subject="Old and fixed", body="b", recipients="ops@example.test", resolved_at=NOW))
    for key, subject, opened in (("piece-sent:1:0", "Sent to the founder for approval", NOW),
                                 ("piece-failed-detail:1", "Technical details: piece 1", NOW),
                                 ("weekly-summary:2026-12-11", "Weekly summary", NOW),
                                 ("job-failed:research:2026-11-20", "Long ago", NOW - timedelta(days=20))):
        session.add(Notice(key=key, subject=subject, body="b", recipients="ops@example.test", opened_at=opened))
    session.add(JobRun(job="heartbeat", run_date=TODAY, status="done", started_at=NOW, detail="Knowledge base OK"))
    session.commit()
    return piece


def test_the_overview(api, services, session):
    piece = _seed(session, services.settings.renders_dir)
    headers = _signed_in(api, services)
    data = views.overview(services, now=NOW)
    assert data["today"] == "2026-12-15"
    assert data["spend"]["spent"] == 2.0 and data["spend"]["cap"] == 150.0 and data["spend"]["share"] == round(2 / 150, 4)
    assert data["spend"]["by_step"][0] == {"step": "research.gather.A", "spent": 1.25}
    assert [d["day"] for d in data["spend"]["by_day"]] == ["2026-12-14", "2026-12-15"]
    assert [i["title"] for i in data["ideas"]["list"]] == ["Missed calls at night"]  # dropped ideas are left out
    assert data["ideas"]["pick"]["automatic"] is True and data["ideas"]["pick"]["title"] == "Missed calls at night"
    assert data["pieces"][0]["id"] == piece.id
    assert data["pieces"][0]["status_label"] == "With the founder" and data["pieces"][0]["stage"] == "with_people"
    # open, recent alerts only: no news to marketing, no technical duplicates, nothing older than two weeks
    assert [a["subject"] for a in data["alerts"]] == ["Content engine: the poster refused piece 1"]
    assert data["engine"]["last_heartbeat"] is not None and data["engine"]["paused"] is False
    assert api.get("/api/dash/overview", headers=headers).status_code == 200


def test_a_post_its_media_and_the_list(api, services, session):
    piece = _seed(session, services.settings.renders_dir)
    headers = _signed_in(api, services)
    detail = api.get(f"/api/dash/posts/{piece.id}", headers=headers).json()
    assert detail["script"] == {"time": "9:12 PM"} and detail["captions"] == {"facebook": "F"}
    assert detail["media"] == {"type": "video/mp4"}
    assert detail["drive_folder_url"] == "https://drive.google.com/drive/folders/folder123"
    got = api.get(f"/api/dash/posts/{piece.id}/media", headers=headers)
    assert got.status_code == 200 and got.content == b"fake mp4" and got.headers["content-type"] == "video/mp4"
    assert api.get("/api/dash/posts/999", headers=headers).status_code == 404
    listing = api.get("/api/dash/posts?limit=10", headers=headers).json()
    assert [p["id"] for p in listing["items"]] == [piece.id] and listing["next_before"] is None
    assert api.get(f"/api/dash/posts/{piece.id}/media").status_code == 401  # signed in only


def test_a_file_outside_the_renders_folder_is_never_served(api, services, session, tmp_path):
    piece = _seed(session, services.settings.renders_dir)
    outside = tmp_path / "secret.mp4"
    outside.write_bytes(b"not for the dashboard")
    piece.video_path = str(outside)
    session.commit()
    headers = _signed_in(api, services)
    assert api.get(f"/api/dash/posts/{piece.id}/media", headers=headers).status_code == 404
    assert api.get(f"/api/dash/posts/{piece.id}", headers=headers).json()["media"] is None


def test_pause_and_resume_from_the_dashboard(api, services, session):
    headers = _signed_in(api, services, email="founder@example.test")
    assert api.post("/api/dash/pause").status_code == 401
    assert api.post("/api/dash/pause", headers=headers).json() == {"paused": True}
    session.expire_all()
    assert state.is_paused(session) and session.get(EngineState, state.PAUSED).updated_by == "dashboard:founder@example.test"
    api.post("/api/dash/resume", headers=headers)
    session.expire_all()
    assert not state.is_paused(session)


def test_a_reel_thumbnail_is_made_once_and_remade_when_the_reel_changes(api, services, session, monkeypatch):
    piece = _seed(session, services.settings.renders_dir)
    made = []

    def fake_frame(video, out):
        made.append(video.name)
        out.write_bytes(b"jpg of " + video.read_bytes())

    monkeypatch.setattr(views, "_frame", fake_frame)
    headers = _signed_in(api, services)
    first = api.get(f"/api/dash/posts/{piece.id}/thumb", headers=headers)
    assert first.status_code == 200 and first.content == b"jpg of fake mp4" and first.headers["content-type"] == "image/jpeg"
    api.get(f"/api/dash/posts/{piece.id}/thumb", headers=headers)
    assert made == ["piece-1.mp4"]  # kept, not made again
    video = services.settings.renders_dir / "piece-1.mp4"
    import os
    later = video.stat().st_mtime + 10
    video.write_bytes(b"new mp4")
    os.utime(video, (later, later))
    assert api.get(f"/api/dash/posts/{piece.id}/thumb", headers=headers).content == b"jpg of new mp4"
    assert api.get(f"/api/dash/posts/{piece.id}/thumb").status_code == 401


def test_an_image_post_is_its_own_thumbnail_and_no_frame_means_404(api, services, session, monkeypatch):
    piece = _seed(session, services.settings.renders_dir)
    monkeypatch.setattr(views, "_frame", lambda video, out: None)  # ffmpeg could not take a frame
    headers = _signed_in(api, services)
    assert api.get(f"/api/dash/posts/{piece.id}/thumb", headers=headers).status_code == 404
    image = services.settings.renders_dir / "piece-1.jpg"
    image.write_bytes(b"an image post")
    piece.video_path, piece.format = str(image), "image"
    session.commit()
    got = api.get(f"/api/dash/posts/{piece.id}/thumb", headers=headers)
    assert got.status_code == 200 and got.content == b"an image post"


def test_posts_come_newest_first_by_the_day_picked_and_page_in_that_order(api, services, session):
    _seed(session, services.settings.renders_dir)
    idea = session.scalars(select(Idea)).first()
    days = [TODAY - timedelta(days=9), TODAY - timedelta(days=2), TODAY - timedelta(days=5)]  # made out of order
    for n, day_ in enumerate(days):
        other = Idea(batch_id=idea.batch_id, rank=n + 2, title=f"Older {n}", format="image", stream="PP-01", hook="h",
                     angle="a", cta="c", label=FRESH, evidence_summary="", sources="[]", status="picked")
        session.add(other)
        session.flush()
        session.add(Piece(idea_id=other.id, run_date=day_, format="image", status="posted"))
    session.commit()
    headers = _signed_in(api, services)
    first = api.get("/api/dash/posts?limit=2", headers=headers).json()
    assert [p["title"] for p in first["items"]] == ["Missed calls at night", "Older 1"]
    rest = api.get(f"/api/dash/posts?limit=2&before={first['next_before']}", headers=headers).json()
    assert [p["title"] for p in rest["items"]] == ["Older 2", "Older 0"] and rest["next_before"] is None
    assert [p["title"] for p in views.overview(services, now=NOW)["pieces"]][:2] == ["Missed calls at night", "Older 1"]


# ---------------------------------------------------------------- insights


def _post(session, day_, status, template="three-things", stream="PP-01", revision=0, feedback=None,
          made=None, sent=None, posted=None, automatic=None, fmt="reel"):
    batch = IdeaBatch(run_date=day_, slot=0, kind="morning", status=SENT)
    session.add(batch)
    session.flush()
    idea = Idea(batch_id=batch.id, rank=1, title=f"{status} {day_}", format=fmt, stream=stream, hook="h", angle="a",
                cta="c", label=FRESH, evidence_summary="", sources="[]", status="picked")
    session.add(idea)
    session.flush()
    if automatic is not None:
        session.add(DayPick(run_date=day_, idea_id=idea.id, picked_by="x", automatic=automatic))
    piece = Piece(idea_id=idea.id, run_date=day_, format=fmt, template=template, status=status, revision=revision,
                  feedback=feedback, created_at=made, handed_off_at=sent, posted_at=posted)
    session.add(piece)
    session.flush()
    return piece


def test_insights_count_what_the_founder_decided(services, session):
    monday = TODAY - timedelta(days=TODAY.weekday())
    t0 = NOW - timedelta(days=1)
    _post(session, TODAY, "posted", made=t0, sent=t0 + timedelta(hours=1), posted=t0 + timedelta(hours=10), automatic=False)
    _post(session, TODAY - timedelta(days=1), "posted", template="chat-card", revision=1, fmt="image",
          made=t0, sent=t0 + timedelta(hours=3), posted=t0 + timedelta(hours=30), automatic=True)
    _post(session, monday - timedelta(days=7), "not_posted", stream="PP-02", feedback="Not this one.", automatic=False)
    _post(session, monday - timedelta(days=6), "with_marketing", stream="evergreen", feedback="Too salesy.")
    _post(session, monday - timedelta(days=5), "with_poster")  # not decided yet
    _post(session, monday - timedelta(days=4), "withdrawn")
    _post(session, monday - timedelta(days=3), "failed")
    _post(session, monday - timedelta(weeks=13), "posted")  # older than the 12 weeks counted
    session.add(UsageEntry(step="content.script", provider="anthropic", model="m", cost_usd=Decimal("9"),
                           month="2026-12", created_at=NOW))
    session.commit()

    data = views.insights(services, now=NOW)
    assert (data["made"], data["decided"], data["posted"]) == (7, 4, 2)
    assert data["approval"] == 0.5 and data["first_try"] == 1
    assert data["pick_to_post_hours"] == 20.0  # the median of 10 and 30
    assert data["pick_to_founder_hours"] == 2.0
    assert (data["failed"], data["withdrawn"]) == (1, 1)
    assert data["cost"] == {"month": "2026-12", "spent": 9.0, "posted": 2, "per_post": 4.5}
    assert data["picks"] == {"marketing": 2, "automatic": 1}
    assert data["weeks"][-1] == {"start": monday.isoformat(), "posted": 2, "turned_down": 0, "open": 0}
    assert data["weeks"][-2]["turned_down"] == 2 and data["weeks"][-2]["open"] == 1
    templates = {g["key"]: g for g in data["by_template"]}
    assert templates["three-things"]["decided"] == 3 and templates["three-things"]["posted"] == 1
    assert templates["chat-card"]["rate"] == 1.0
    pain = {g["id"]: g for g in data["by_pain_point"] if g["id"]}
    assert pain["PP-01"]["key"].startswith("The phone rings") and pain["PP-01"]["posted"] == 2
    assert pain["PP-02"]["rate"] == 0.0
    assert any(g["key"] == "Evergreen" for g in data["by_pain_point"])
    assert [r["said"] for r in data["reasons"]] == ["Too salesy.", "Not this one."]  # newest first


def test_insights_with_nothing_decided_yet(api, services):
    headers = _signed_in(api, services)
    data = api.get("/api/dash/insights", headers=headers).json()
    assert data["decided"] == 0 and data["approval"] is None and data["cost"]["per_post"] is None
    assert len(data["weeks"]) == 12 and api.get("/api/dash/insights").status_code == 401


def test_cost_per_post_counts_only_this_months_posts(services, session):
    _post(session, TODAY, "posted", posted=NOW)
    _post(session, TODAY - timedelta(days=30), "posted", posted=NOW - timedelta(days=30))  # went out in November
    session.add(UsageEntry(step="content.script", provider="anthropic", model="m", cost_usd=Decimal("6"),
                           month="2026-12", created_at=NOW))
    session.commit()
    assert views.insights(services, now=NOW)["cost"] == {"month": "2026-12", "spent": 6.0, "posted": 1, "per_post": 6.0}


def test_the_help_page_explains_every_status_the_dashboard_shows():
    """The dashboard's Help page lists what each status means: a status added later must be explained there too."""
    from pathlib import Path

    help_page = Path(__file__).resolve().parents[1] / "web" / "src" / "app" / "(dash)" / "help" / "page.tsx"
    text = help_page.read_text(encoding="utf-8")
    missing = [label for label in views.STATUS_LABELS.values() if f'["{label}",' not in text]
    assert missing == []
