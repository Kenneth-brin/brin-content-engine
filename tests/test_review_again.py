"""The dashboard asks the social poster to email the founder a post's review link again
(engine/dashboard/review_again.py). The poster is a stand-in here: no network."""

from datetime import timedelta
from types import SimpleNamespace as NS

import pytest
import requests
from sqlalchemy import select

from engine.config import Settings, SettingsError
from engine.dashboard import review_again, views
from engine.models import Piece
from tests.test_dashboard import SECRET, TODAY, _post, _signed_in

POSTER = "https://poster.example.test"
TOKEN = "p" * 40


class FakePoster:
    """Stands in for requests.post: records each call and answers with a status code."""

    def __init__(self, status=200, error=None):
        self.status, self.error, self.calls = status, error, []

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise self.error
        return NS(status_code=self.status)


@pytest.fixture
def linked(services):
    services.settings.poster_url = POSTER
    services.settings.poster_api_token = TOKEN
    return services


def _waiting(session, folder="folder-1", status="with_poster") -> int:
    days = len(session.scalars(select(Piece)).all())  # one post per day: one ideas email per day
    piece = _post(session, TODAY - timedelta(days=days), status)
    piece.drive_folder_id = folder
    session.commit()
    return piece.id


# ---------------------------------------------------------------- settings


def test_the_poster_settings_go_together_and_are_checked():
    on = Settings.from_env({"POSTER_URL": POSTER + "/", "POSTER_API_TOKEN": TOKEN})
    assert on.poster_url == POSTER and on.poster_link_ready  # the trailing slash is dropped
    assert not Settings.from_env({}).poster_link_ready
    for env in ({"POSTER_URL": POSTER}, {"POSTER_API_TOKEN": TOKEN},
                {"POSTER_URL": POSTER, "POSTER_API_TOKEN": "too-short"},
                {"POSTER_URL": "http://poster.example.test", "POSTER_API_TOKEN": TOKEN}):
        with pytest.raises(SettingsError):
            Settings.from_env(env)
    assert Settings.from_env({"POSTER_URL": "http://127.0.0.1:5000", "POSTER_API_TOKEN": TOKEN}).poster_link_ready


# ---------------------------------------------------------------- asking


def test_it_asks_the_poster_with_the_folder_and_the_secret(linked, session):
    piece_id = _waiting(session)
    poster = FakePoster(200)
    result = review_again.ask_again(linked, piece_id, "founder@example.test", post=poster)
    assert result.ok and "founder's email" in result.message
    [(url, kwargs)] = poster.calls
    assert url == f"{POSTER}/internal/review-again"
    assert kwargs["json"] == {"folder_id": "folder-1"} and kwargs["headers"] == {"X-Engine-Token": TOKEN}
    assert kwargs["timeout"]


@pytest.mark.parametrize("status, words", [
    (429, "last 30 minutes"), (409, "already decided"), (404, "no record"), (500, "Try again in a few minutes"),
])
def test_the_posters_answers_in_plain_words(linked, session, status, words):
    result = review_again.ask_again(linked, _waiting(session), "ops@example.test", post=FakePoster(status))
    assert not result.ok and words in result.message


def test_an_unreachable_poster_sends_nothing(linked, session):
    result = review_again.ask_again(linked, _waiting(session), "ops@example.test",
                                    post=FakePoster(error=requests.ConnectionError("down")))
    assert not result.ok and "could not be reached" in result.message


def test_only_posts_waiting_for_the_founder_and_only_when_switched_on(linked, services, session):
    poster = FakePoster(200)
    posted = _waiting(session, folder="folder-2", status="posted")
    result = review_again.ask_again(linked, posted, "ops@example.test", post=poster)
    assert not result.ok and "waiting for the founder" in result.message
    assert review_again.ask_again(linked, 999, "ops@example.test", post=poster) is None
    services.settings.poster_url = services.settings.poster_api_token = None
    off = review_again.ask_again(services, _waiting(session, folder="folder-3"), "ops@example.test", post=poster)
    assert not off.ok and "not switched on" in off.message
    assert poster.calls == []  # none of these reached the poster


def test_the_post_page_offers_it_only_when_it_can_work(linked, services, session):
    waiting = _waiting(session)
    posted = _waiting(session, folder="folder-2", status="posted")
    assert views.post(linked, waiting)["can_review_again"] is True
    assert views.post(linked, posted)["can_review_again"] is False
    services.settings.poster_url = services.settings.poster_api_token = None
    assert views.post(services, waiting)["can_review_again"] is False


# ---------------------------------------------------------------- the private API


@pytest.fixture
def api(linked, tmp_path):
    from fastapi.testclient import TestClient

    from engine.web import create_app

    linked.settings.internal_api_token = SECRET
    linked.settings.renders_dir = tmp_path / "renders"
    linked.settings.renders_dir.mkdir()
    client = TestClient(create_app(linked))
    client.headers["X-Internal-Token"] = SECRET
    return client


def test_the_dashboard_route_needs_a_session_and_answers(api, linked, session, monkeypatch):
    piece_id = _waiting(session)
    poster = FakePoster(200)
    monkeypatch.setattr(review_again.requests, "post", poster)
    assert api.post(f"/api/dash/posts/{piece_id}/review-again").status_code == 401
    headers = _signed_in(api, linked, "founder@example.test")
    answer = api.post(f"/api/dash/posts/{piece_id}/review-again", headers=headers)
    assert answer.status_code == 200 and answer.json()["ok"] is True
    assert len(poster.calls) == 1
    poster.status = 429
    again = api.post(f"/api/dash/posts/{piece_id}/review-again", headers=headers)
    assert again.status_code == 409 and "30 minutes" in again.json()["message"]
    assert api.post("/api/dash/posts/999/review-again", headers=headers).status_code == 404
    with linked.sessions() as s:
        assert s.get(Piece, piece_id).status == "with_poster"  # asking changes nothing in the engine
