"""What Kenneth and the founder do on the dashboard, clicked through in a real browser."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from playwright.sync_api import Page, expect
from sqlalchemy import select

from engine import state
from engine.models import FRESH, SENT, Idea, IdeaBatch, Piece, UsageEntry
from engine.schedule import today as central_today

from .conftest import FOUNDER, OPS

DARK = re.compile(r"(^|\s)dark(\s|$)")


def _today() -> date:
    return central_today(datetime.now(timezone.utc))


def _post(dash, status: str, day: date | None = None, fmt: str = "reel", template: str = "three-things",
          title: str | None = None, feedback: str | None = None, posted: datetime | None = None) -> int:
    day = day or _today()
    with dash.services.sessions() as session:
        slot = len(session.scalars(select(IdeaBatch).where(IdeaBatch.run_date == day)).all())
        batch = IdeaBatch(run_date=day, slot=slot, kind="morning" if slot == 0 else "suggestion", status=SENT)
        session.add(batch)
        session.flush()
        idea = Idea(batch_id=batch.id, rank=1, title=title or f"{status} post", format=fmt, stream="PP-01", hook="h",
                    angle="a", cta="c", label=FRESH, evidence_summary="", sources="[]", status="picked")
        session.add(idea)
        session.flush()
        piece = Piece(idea_id=idea.id, run_date=day, format=fmt, template=template, status=status,
                      feedback=feedback, posted_at=posted)
        session.add(piece)
        session.commit()
        return piece.id


def _status(dash, piece_id: int) -> str:
    with dash.services.sessions() as session:
        return session.get(Piece, piece_id).status


def _paused(dash) -> bool:
    with dash.services.sessions() as session:
        return state.is_paused(session)


# ---------------------------------------------------------------- signing in and out


def test_only_the_two_of_them_get_in_and_a_link_works_once(page: Page, dash):
    page.goto(f"{dash.url}/")
    expect(page).to_have_url(f"{dash.url}/sign-in")

    # A stranger sees the same answer, and no email is sent.
    page.get_by_label("Your email").fill("stranger@example.test")
    page.get_by_role("button", name="Email me a sign-in link").click()
    expect(page.get_by_role("status")).to_contain_text("If that address may sign in")
    assert dash.mailer.sent == []

    # The founder signs in from the emailed link.
    page.goto(f"{dash.url}/sign-in")
    page.get_by_label("Your email").fill(FOUNDER)
    page.get_by_role("button", name="Email me a sign-in link").click()
    expect(page.get_by_role("status")).to_contain_text("If that address may sign in")
    assert [m.to for m in dash.mailer.sent] == [[FOUNDER]]
    link = dash.link_in_last_email()
    page.goto(link)
    page.get_by_role("button", name="Sign in").click()
    expect(page).to_have_url(f"{dash.url}/")
    expect(page.get_by_role("navigation", name="Sections")).to_be_visible()

    # The session cookie is out of reach of page scripts.
    cookies = {c["name"]: c for c in page.context.cookies()}
    assert cookies["engine_session"]["httpOnly"] is True

    # The same link a second time does nothing.
    other = page.context.browser.new_page()
    other.goto(link)
    other.get_by_role("button", name="Sign in").click()
    expect(other.get_by_role("alert").filter(has_text="already used")).to_be_visible()
    expect(other.get_by_role("link", name="Get a new link")).to_be_visible()
    other.close()

    # Signing out ends it.
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(f"{dash.url}/sign-in")
    page.goto(f"{dash.url}/posts")
    expect(page).to_have_url(f"{dash.url}/sign-in")


def test_the_sign_in_form_explains_problems_in_its_own_words(page: Page, dash, engine_socket):
    page.goto(f"{dash.url}/sign-in")
    field = page.get_by_label("Your email")
    button = page.get_by_role("button", name="Email me a sign-in link")
    assert page.locator("form").first.get_attribute("novalidate") is not None  # the browser's own popup never shows

    button.click()  # empty
    expect(page.get_by_role("alert").filter(has_text="Enter your email address.")).to_be_visible()
    expect(field).to_have_attribute("aria-invalid", "true")
    expect(field).to_be_focused()
    field.fill("maria@")  # typing clears the message
    expect(page.get_by_role("alert").filter(has_text="Enter your email")).to_have_count(0)
    expect(field).not_to_have_attribute("aria-invalid", "true")
    button.click()  # not an address
    expect(page.get_by_role("alert").filter(has_text="doesn't look like an email address")).to_be_visible()
    assert dash.mailer.sent == []

    # The engine unreachable: its message shows, and what was typed stays.
    plug, _ = engine_socket
    app, plug.app = plug.app, None
    field.fill(OPS)
    button.click()
    expect(page.get_by_role("alert").filter(has_text="could not be reached")).to_be_visible()
    expect(field).to_have_value(OPS)
    plug.app = app
    button.click()
    expect(page.get_by_role("status")).to_contain_text("If that address may sign in")
    assert [m.to for m in dash.mailer.sent] == [[OPS]]


def test_a_signed_out_visitor_never_sees_the_dashboard(page: Page, dash):
    # No session: sent to sign in before anything is drawn, for every dashboard address and its media.
    for path in ("/", "/posts", "/weekly", "/insights", "/spend", "/posts/1", "/posts/1/media", "/posts/1/thumb"):
        response = page.request.get(f"{dash.url}{path}", max_redirects=0)
        assert response.status == 307 and response.headers["location"].endswith("/sign-in"), path
    # A cookie that looks right but the engine never issued: still sent to sign in, the frame never drawn.
    page.context.add_cookies([{"name": "engine_session", "value": "x" * 40, "url": dash.url}])
    body = page.request.get(f"{dash.url}/", max_redirects=0).text()
    assert "Sign out" not in body and 'aria-label="Sections"' not in body
    page.goto(f"{dash.url}/posts")
    expect(page).to_have_url(f"{dash.url}/sign-in")
    expect(page.get_by_role("navigation", name="Sections")).to_have_count(0)
    # The public addresses stay open: signing in, the health check, and marketing's links.
    page.context.clear_cookies()
    assert page.request.get(f"{dash.url}/sign-in", max_redirects=0).status == 200
    assert page.request.get(f"{dash.url}/health", max_redirects=0).status == 200
    assert page.request.get(f"{dash.url}/pick/not-a-real-link", max_redirects=0).status == 404


# ---------------------------------------------------------------- pausing


def test_pause_and_resume_and_the_button_stays_put(page: Page, dash):
    dash.sign_in(page)
    button = page.get_by_role("button", name="Pause")
    expect(button).to_be_visible()
    page.mouse.move(5, 5)
    dash.settle(page)  # past the tiles' entrance
    where = button.bounding_box()

    # Quick clicks, one after another: the confirmations overlap as they come and go. The button is sampled
    # every 50 ms through each change, not just once things settle: that is when it used to jump.
    seen = set()
    for want_paused in (True, False, True, False):
        label = "Pause" if want_paused else "Resume"
        page.get_by_role("button", name=label, exact=True).click()
        expect(page.get_by_role("button", name="Resume" if want_paused else "Pause", exact=True)).to_be_enabled()
        # The note shows for 1.8 s by design: check it before sampling, which can take longer on a busy machine.
        expect(page.get_by_role("status").filter(has_text="Paused" if want_paused else "Resumed")).to_be_visible()
        assert _paused(dash) is want_paused
        for _ in range(12):
            box = page.locator("button", has_text=re.compile(r"^(Pause|Resume)$")).bounding_box()
            seen.add((round(box["x"]), round(box["y"])))
            page.wait_for_timeout(50)
    page.mouse.move(5, 5)
    dash.settle(page)
    assert seen == {(round(where["x"]), round(where["y"]))}, f"the button moved: {sorted(seen)}"


# ---------------------------------------------------------------- withdrawing


def test_withdraw_does_nothing_until_the_fuse_burns_out_and_undo_stops_it(page: Page, dash):
    piece_id = _post(dash, "rendered", title="A post to pull back")
    dash.sign_in(page)
    page.goto(f"{dash.url}/posts/{piece_id}")
    expect(page.get_by_text("A post to pull back").first).to_be_visible()

    page.get_by_role("button", name="Withdraw").click()
    expect(page.get_by_text("Withdrawing in 6s")).to_be_visible()
    page.get_by_role("button", name="Undo").click()
    page.wait_for_timeout(7000)  # longer than the fuse
    assert _status(dash, piece_id) == "rendered"

    page.get_by_role("button", name="Withdraw").click()
    expect(page.get_by_text("Withdrawn").first).to_be_visible(timeout=12000)
    assert _status(dash, piece_id) == "withdrawn"


def test_the_review_link_can_be_sent_to_the_founder_again(page: Page, dash, monkeypatch):
    from types import SimpleNamespace

    from engine.dashboard import review_again

    asked = []  # the social poster, standing in: sent the first time, "too soon" after

    def poster(url, **kwargs):
        asked.append(kwargs["json"])
        return SimpleNamespace(status_code=200 if len(asked) == 1 else 429)

    monkeypatch.setattr(review_again.requests, "post", poster)
    dash.services.settings.poster_url = "https://poster.example.test"
    dash.services.settings.poster_api_token = "p" * 40
    waiting = _post(dash, "with_poster", title="Waiting for the founder")
    posted = _post(dash, "posted", day=_today() - timedelta(days=1), title="Already out", posted=datetime.now(timezone.utc))
    with dash.services.sessions() as session:
        session.get(Piece, waiting).drive_folder_id = "folder-9"
        session.commit()
    dash.sign_in(page, FOUNDER)

    page.goto(f"{dash.url}/posts/{posted}")
    expect(page.get_by_text("Already out").first).to_be_visible()
    expect(page.get_by_role("button", name="Send the review link again")).to_have_count(0)

    page.goto(f"{dash.url}/posts/{waiting}")
    page.get_by_role("button", name="Send the review link again").click()
    expect(page.get_by_text("on its way to the founder's email")).to_be_visible()
    expect(page.get_by_role("button", name="Review link sent")).to_be_visible()
    assert asked == [{"folder_id": "folder-9"}]
    page.get_by_role("button", name="Review link sent").click()
    expect(page.get_by_text("Already sent in the last 30 minutes")).to_be_visible()


# ---------------------------------------------------------------- posts


def test_the_posts_filter_regroups_and_a_reload_keeps_the_view(page: Page, dash):
    _post(dash, "posted", fmt="reel", title="A posted reel", posted=datetime.now(timezone.utc))
    _post(dash, "posted", fmt="image", template="chat-card", title="A posted image", posted=datetime.now(timezone.utc))
    _post(dash, "failed", title="A failed post")
    dash.sign_in(page)
    page.goto(f"{dash.url}/posts")
    expect(page.get_by_role("heading", name="Posted")).to_be_visible()

    page.get_by_role("button", name="Filter").click()
    page.get_by_role("radiogroup", name="Group by").get_by_role("radio", name="Type").click()
    expect(page).to_have_url(f"{dash.url}/posts?group=type")
    expect(page.get_by_role("heading", name="Reels")).to_be_visible()
    expect(page.get_by_role("heading", name="Images")).to_be_visible()

    page.reload()  # or a bookmark: the view is in the address
    expect(page.get_by_role("heading", name="Images")).to_be_visible()

    page.go_back()  # the filter replaced the address, so Back leaves the page rather than undoing each chip
    expect(page).to_have_url(f"{dash.url}/")


# ---------------------------------------------------------------- insights


def test_insights_shows_the_founders_decisions_with_a_tooltip_and_a_table(page: Page, dash):
    now = datetime.now(timezone.utc)
    _post(dash, "posted", posted=now)
    _post(dash, "not_posted", day=_today() - timedelta(days=1), feedback="Too salesy for us.")
    with dash.services.sessions() as session:
        session.add(UsageEntry(step="content.script", provider="anthropic", model="m", cost_usd=Decimal("3"),
                               month=f"{now:%Y-%m}", created_at=now))
        session.commit()
    dash.sign_in(page)
    page.goto(f"{dash.url}/insights")
    expect(page.get_by_text("Too salesy for us.")).to_be_visible()

    dash.settle(page)
    week = page.locator("[aria-label^='Week of']").last
    week.hover()
    tooltip = page.locator(".bg-popover").filter(has_text="Posted")
    expect(tooltip).to_be_visible()
    expect(tooltip).to_contain_text("1")

    toggle = page.get_by_role("button", name="Show as a table").last
    toggle.click()
    weekly = page.get_by_role("table").filter(has_text="Week of")
    expect(weekly).to_be_visible()
    expect(weekly).to_contain_text("This week")
    page.get_by_role("button", name="Hide the table").click()
    expect(weekly).to_have_count(0)


# ---------------------------------------------------------------- theme


def test_dark_mode_is_remembered_and_the_tiles_are_dark(page: Page, dash):
    dash.sign_in(page)
    expect(page.locator("html")).not_to_have_class(DARK)  # light by default
    page.get_by_role("button", name="Switch to dark mode").click()
    expect(page.locator("html")).to_have_class(DARK)
    page.reload()
    expect(page.locator("html")).to_have_class(DARK)
    page.wait_for_timeout(500)  # past hydration, where light tiles used to stick
    tiles = page.evaluate("""() => {
        const lum = c => { const [r, g, b] = c.match(/\\d+/g).map(Number); return (r * 299 + g * 587 + b * 114) / 1000; };
        return [...document.querySelectorAll('.magic-bento__card')].map(el => {
            const s = getComputedStyle(el);
            const surface = s.backgroundImage.match(/rgba?\\([^)]*\\)/) || [s.backgroundColor];
            return {surface: Math.round(lum(surface[0])), text: Math.round(lum(s.color))};
        });
    }""")
    assert tiles, "no tiles on the overview"
    # The bug this guards: dark tiles kept the light theme's colours after loading (dark text, light surface).
    assert all(t["surface"] < 80 and t["text"] > 180 for t in tiles), f"tiles drawn in the light theme: {tiles}"


# ---------------------------------------------------------------- the engine being down


def test_when_the_engine_is_down_the_page_says_so_and_try_again_recovers(page: Page, dash, engine_socket):
    dash.sign_in(page)
    plug, _ = engine_socket
    app, plug.app = plug.app, None
    page.goto(f"{dash.url}/posts")
    expect(page.get_by_role("button", name="Try again")).to_be_visible()
    plug.app = app
    page.get_by_role("button", name="Try again").click()
    expect(page.get_by_role("button", name="Try again")).to_have_count(0, timeout=10000)
    expect(page.get_by_role("navigation", name="Sections")).to_be_visible()


def test_help_is_one_click_from_every_page(page: Page, dash):
    dash.sign_in(page)
    page.get_by_role("link", name="Help").click()
    expect(page).to_have_url(f"{dash.url}/help")
    menu = page.get_by_role("navigation", name="Help topics")
    expect(menu).to_be_visible()
    expect(page.get_by_role("heading", name="What it does")).to_be_visible()  # the first topic to start with

    menu.get_by_role("button", name="Post statuses", exact=True).click()
    expect(page).to_have_url(f"{dash.url}/help#statuses")
    expect(page.get_by_role("heading", name="Post statuses")).to_be_visible()
    expect(page.get_by_text("With the founder", exact=True)).to_be_visible()

    # Fold a group, then reach one of its topics with Next: the group opens and the menu follows.
    group = menu.get_by_role("button", name="Emails and money")
    group.click()
    expect(group).to_have_attribute("aria-expanded", "false")
    page.get_by_role("button", name="Next: Pause and Withdraw").click()
    page.get_by_role("button", name="Next: Emails you may get").click()
    expect(page.get_by_role("heading", name="Emails you may get")).to_be_visible()
    expect(group).to_have_attribute("aria-expanded", "true")
    expect(menu.get_by_role("button", name="Emails you may get", exact=True)).to_have_attribute("aria-current", "true")

    page.go_back()  # Back steps through the topics read
    expect(page.get_by_role("heading", name="Pause and Withdraw")).to_be_visible()
    page.goto(f"{dash.url}/help#contact")  # a topic can be linked to
    expect(page.get_by_role("heading", name="Who to ask")).to_be_visible()

    # Help is none of the sections, so none is highlighted; the Overview is again once back there.
    expect(page.get_by_role("navigation", name="Sections").locator("[aria-current=page]")).to_have_count(0)
    page.get_by_role("link", name="Overview").click()
    expect(page.get_by_role("link", name="Overview")).to_have_attribute("aria-current", "page")


def test_the_help_and_theme_buttons_have_their_own_tooltips(page: Page, dash):
    dash.sign_in(page)
    help_link = page.get_by_role("link", name="Help")
    theme = page.get_by_role("button", name="Switch to dark mode")
    assert help_link.get_attribute("title") is None and theme.get_attribute("title") is None  # no browser tooltips
    tips = page.locator("[data-hover-tip]")

    def tip(text):  # one label can still be fading out while the next appears
        return tips.filter(has_text=text)

    help_link.hover()  # after a short pause
    expect(tip("Help")).to_be_visible()
    page.keyboard.press("Escape")
    expect(tips).to_have_count(0)
    theme.hover()
    expect(tip("Switch to dark mode")).to_be_visible()
    page.mouse.move(5, 300)  # leaving hides it
    expect(tips).to_have_count(0)

    page.get_by_role("link", name="Spend").focus()  # the theme switch follows the last section in the header
    page.keyboard.press("Tab")  # keyboard focus shows it at once
    expect(theme).to_be_focused()
    expect(tip("Switch to dark mode")).to_be_visible()


def test_the_session_survives_a_second_tab(page: Page, dash):
    dash.sign_in(page)
    second = page.context.new_page()
    second.goto(f"{dash.url}/spend")
    expect(second).to_have_url(f"{dash.url}/spend")  # not sent back to sign in
    expect(second.get_by_role("region", name="This month")).to_be_visible()
