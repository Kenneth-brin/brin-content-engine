"""Browser journeys: the dashboard's real pages in a real browser (Chromium through Playwright), with the
real Next.js production build in front and the real engine API behind it. Email goes to a stand-in that
the tests read the sign-in link from; there is no Drive, no Claude and no network.

The engine is served once for the whole session behind a socket; each test plugs its own fresh engine
(its own empty database) in behind it. Next.js starts once too, so tests take seconds, not minutes, and
still share no data.

Needs a production build first: cd web && npm ci && npm run build. Without one the journeys are skipped
locally; CI always builds, and there a missing build fails.

Run: pytest e2e   (locally add  --browser-channel msedge  to drive the installed Edge instead of
downloading Playwright's Chromium, as in the poster.)
"""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import pytest
import uvicorn

from engine.db import Base, make_engine, make_session_factory
from engine.services import Services
from engine.web import create_app
from tests.conftest import FakeMailer, make_settings

WEB = Path(__file__).resolve().parents[1] / "web"
SECRET = "e2e-" + "s" * 40  # the private connection's token, shared by the engine and Next.js
OPS = "ops@example.test"
FOUNDER = "founder@example.test"


class Socket:
    """One engine address for the whole session; each test plugs its own engine in behind it."""

    def __init__(self):
        self.app = None

    async def __call__(self, scope, receive, send):
        if self.app is None:
            await send({"type": "http.response.start", "status": 503, "headers": [(b"content-type", b"text/plain")]})
            await send({"type": "http.response.body", "body": b"no engine plugged in"})
            return
        await self.app(scope, receive, send)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def engine_socket():
    plug = Socket()
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(plug, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, name="e2e-engine", daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline:
            pytest.fail("The engine did not start.")
        time.sleep(0.05)
    yield plug, f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture(scope="session")
def next_url(engine_socket):
    """The Next.js production build, started once, talking to the engine socket."""
    give_up = pytest.fail if os.environ.get("CI") else pytest.skip
    if not (WEB / ".next" / "BUILD_ID").exists():
        give_up("No Next.js build: run  cd web && npm ci && npm run build  first.")
    node = shutil.which("node")
    if node is None:
        give_up("Node.js is not installed.")
    port = _free_port()
    env = {**os.environ, "ENGINE_URL": engine_socket[1], "INTERNAL_API_TOKEN": SECRET,
           "NEXT_TELEMETRY_DISABLED": "1", "PORT": str(port)}
    process = subprocess.Popen(
        [node, str(WEB / "node_modules" / "next" / "dist" / "bin" / "next"), "start", "-p", str(port), "-H", "127.0.0.1"],
        cwd=WEB, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 60
    while True:
        try:
            urllib.request.urlopen(f"{url}/sign-in", timeout=2)
            break
        except OSError:
            if process.poll() is not None or time.monotonic() > deadline:
                process.kill()
                pytest.fail("The Next.js server did not start.")
            time.sleep(0.2)
    yield url
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


class Dash:
    """A running dashboard with this test's own engine behind it, and helpers to drive it."""

    def __init__(self, services: Services, url: str):
        self.services, self.url = services, url

    @property
    def mailer(self) -> FakeMailer:
        return self.services.mailer

    def link_in_last_email(self) -> str:
        return re.search(r"https?://\S+/sign-in/[A-Za-z0-9_-]+", self.mailer.sent[-1].text).group(0)

    @staticmethod
    def settle(page) -> None:
        """Wait until every finite animation and transition on the page has finished (entrances included)."""
        page.wait_for_function("""() => document.getAnimations().every(a =>
            a.playState !== 'running' || !Number.isFinite(a.effect.getComputedTiming().endTime))""")

    def sign_in(self, page, email: str = OPS) -> None:
        """The real sign-in: ask for a link, open the emailed link, press Sign in."""
        page.goto(f"{self.url}/sign-in")
        page.get_by_label("Your email").fill(email)
        page.get_by_role("button", name="Email me a sign-in link").click()
        page.get_by_role("status").wait_for()
        page.goto(self.link_in_last_email())
        page.get_by_role("button", name="Sign in").click()
        page.wait_for_url(f"{self.url}/")


@pytest.fixture
def dash(tmp_path, engine_socket, next_url):
    db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{(tmp_path / 'e2e.db').as_posix()}"
    engine = make_engine(db_url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    settings = make_settings(database_url=db_url, internal_api_token=SECRET, public_base_url=next_url,
                             renders_dir=tmp_path / "renders", founder_emails=[FOUNDER], ops_emails=[OPS])
    settings.renders_dir.mkdir()
    services = Services(settings, engine, make_session_factory(engine), FakeMailer())
    engine_socket[0].app = create_app(services)
    yield Dash(services, next_url)
    engine_socket[0].app = None
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1280, "height": 900}}
