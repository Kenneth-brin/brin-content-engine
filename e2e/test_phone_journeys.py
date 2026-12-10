"""The dashboard on a phone: every page fits the screen, the five sections fit the bar, and everything
tappable is big enough to tap (WCAG 2.2's 24 px minimum; links inside a sentence, and chart bars whose
numbers are also in a table beside the chart, are exempt)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from engine.models import UsageEntry

from .test_dashboard_journeys import _post, _today

PHONES = {"390": {"width": 390, "height": 844}, "360": {"width": 360, "height": 740}}
SHOTS = os.environ.get("E2E_SHOTS")  # a folder: when set, each page is saved as a full-page screenshot

SMALL_TARGETS = """() => {
    const out = [];
    for (const el of document.querySelectorAll('a[href], button, [role="radio"], [role="button"], input, summary, [tabindex="0"]')) {
        const r = el.getBoundingClientRect();
        if (!r.width || !r.height || getComputedStyle(el).visibility === 'hidden') continue;
        if (el.closest('p, li > span') && el.tagName === 'A') continue;  // a link inside a sentence
        if (el.matches('.sr-only, [class*="sr-only"]') || el.closest('.sr-only')) continue;
        // A chart's bars are exempt where the same numbers are a tap away in its table (WCAG 2.5.8, equivalent).
        let box = el.parentElement, tabled = false;
        for (let i = 0; i < 6 && box && !tabled; i++, box = box.parentElement)
            tabled = [...box.querySelectorAll(':scope summary')].some(s => s.textContent.includes('Show as a table'));
        if (tabled && el.tagName === 'BUTTON' && el.closest('svg, [aria-label], [role="img"]')) continue;
        if (r.width >= 24 && r.height >= 24) continue;
        const name = (el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 40);
        out.push(`${el.tagName.toLowerCase()} "${name}" ${r.width.toFixed(0)}x${r.height.toFixed(0)}`);
    }
    return out;
}"""


def _seed(dash) -> int:
    now = datetime.now(timezone.utc)
    today = _today()
    for n in range(6):
        _post(dash, "posted", day=today - timedelta(days=n), title=f"A posted reel, number {n + 1}", posted=now)
    _post(dash, "posted", fmt="image", template="chat-card", title="A posted image card", posted=now)
    _post(dash, "not_posted", day=today - timedelta(days=8), feedback="Too salesy for us, try a gentler opening.")
    _post(dash, "failed", day=today - timedelta(days=2), title="A post that could not be made")
    piece = _post(dash, "with_poster", title="Waiting for the founder with a fairly long title to wrap")
    with dash.services.sessions() as session:
        for n in range(5):
            session.add(UsageEntry(step="content.script", provider="anthropic", model="m", cost_usd=Decimal("2.4"),
                                   month=f"{now:%Y-%m}", created_at=now - timedelta(days=n)))
        session.commit()
    return piece


@pytest.mark.parametrize("phone", PHONES, ids=list(PHONES))
def test_every_page_fits_a_phone(page: Page, dash, phone):
    piece = _seed(dash)
    size = PHONES[phone]
    page.set_viewport_size(size)
    dash.sign_in(page)
    problems = []
    for path in ("/", "/posts", "/weekly", "/insights", "/spend", f"/posts/{piece}"):
        page.goto(f"{dash.url}{path}")
        expect(page.get_by_role("navigation", name="Sections")).to_be_visible()
        page.mouse.move(1, 1)
        dash.settle(page)
        wide = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        if wide > 0:
            problems.append(f"{path}: scrolls sideways by {wide}px")
        bar = page.get_by_role("navigation", name="Sections").get_by_role("list").bounding_box()
        for link in page.get_by_role("navigation", name="Sections").get_by_role("link").all():
            box = link.bounding_box()
            if box["x"] < max(0, bar["x"]) or box["x"] + box["width"] > min(size["width"], bar["x"] + bar["width"]):
                problems.append(f"{path}: the {link.inner_text()!r} section is cut off")
        problems += [f"{path}: too small to tap: {t}" for t in page.evaluate(SMALL_TARGETS)]
        if SHOTS:  # scroll through first, as a person would, so what animates in on scroll has
            for _ in range(0, page.evaluate("document.body.scrollHeight"), 300):
                page.mouse.wheel(0, 300)
                page.wait_for_timeout(120)
            page.evaluate("window.scrollTo(0, 0)")  # the header is sticky: capture from the top
            dash.settle(page)
            name = (path.strip("/").replace("/", "-") or "overview")
            page.screenshot(path=str(Path(SHOTS) / f"{phone}-{name}.png"), full_page=True)
    assert not problems, "\n" + "\n".join(problems)
