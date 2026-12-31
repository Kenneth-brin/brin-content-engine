"""clash.js in a real browser: what it measures on small pages whose answer is known. No engine or dashboard needed.
The page's timeline is a stand-in that only knows how to put things where they are at a second."""

import json
from pathlib import Path

import pytest

from engine.content import clash

ROOT = Path(__file__).resolve().parent.parent

PAGE = """<!doctype html><html><head><style>
body{{margin:0}} #root{{position:relative;width:1080px;height:1920px;background:#fff;overflow:hidden}}
.box{{position:absolute;width:200px;height:200px}} p{{position:absolute;margin:0;font:60px/70px sans-serif;white-space:nowrap}} {css}
</style></head><body><div id="root" data-composition-id="main" data-duration="4" data-width="1080" data-height="1920">{body}</div>
<script>{{ // a block of its own: the same window is used for the next page
const moves = {moves}; let now = 0; // id: (t) => css
const place = (t) => {{ now = t; for (const id in moves) Object.assign(document.getElementById(id).style, moves[id](t)); }};
const tweens = Object.keys(moves).map((id) => ({{ vars: {{ x: 1 }}, targets: () => [document.getElementById(id)] }}));
window.__timelines = {{ main: {{ time: () => now, seek: place, getChildren: () => tweens }} }};
window.__player = {{ renderSeek: place }}; place(0);
}}</script></body></html>"""


@pytest.fixture
def measure(page):
    def run(body: str, moves: str = "{}", css: str = "") -> clash.Clashes:
        said = []
        page.set_viewport_size({"width": 1080, "height": 1920})
        page.on("console", lambda m: said.append(m.text))
        page.set_content(clash.measuring(PAGE.format(body=body, moves=moves, css=css)))
        page.wait_for_function("() => true")
        for _ in range(100):
            if (answer := clash.measured("\n".join(said))) is not None:
                return clash.judged(answer)
            page.wait_for_timeout(100)
        raise AssertionError(f"no answer: {json.dumps(said)[:500]}")

    return run


RED, BLUE = "background:#c00", "background:#00c"
PASSING = "{a: (t) => ({transform: `translateX(${t * 200}px)`}), b: (t) => ({transform: `translateX(${800 - t * 200}px)`})}"


def two(one: int, other: int) -> str:
    return (f'<div id="a" class="box" style="top:{one}px;{RED}"></div>'
            f'<div id="b" class="box" style="top:{other}px;{BLUE}"></div>')


def test_two_things_passing_through_each_other_are_asked_about(measure):
    found = measure(two(500, 560), PASSING)
    (touch,) = found.touches
    assert "#b is over #a" in touch.what and 1.7 <= touch.at <= 2.3 and not found.faults
    left, top, right, bottom = touch.where
    assert (top, bottom) == (560, 700) and 300 <= left < right <= 700


def test_two_things_that_pass_with_room_between_them_are_not(measure):
    assert measure(two(500, 740), PASSING) == clash.Clashes()


def test_shapes_are_measured_not_their_boxes(measure):
    # Two quarter shapes in opposite corners: the boxes cross, nothing drawn does.
    drawn = ('<svg id="{0}" class="box" style="top:500px" viewBox="0 0 200 200"><path d="{1}" fill="#c00"/></svg>')
    body = drawn.format("a", "M0 0H60V60H0Z") + drawn.format("b", "M140 140H200V200H140Z")
    assert measure(body, PASSING) == clash.Clashes()


def test_an_arm_across_a_label_is_a_fault_whatever_the_page_says(measure):
    body = ('<div data-layout-ignore data-layout-allow-overlap><p id="w" style="left:200px;top:600px" data-label>Provider only</p>'
            f'<div id="a" class="box" style="top:560px;left:300px;{RED}"></div></div>')
    found = measure(body, "{a: (t) => ({transform: `translateY(${t < 1 ? 400 : 0}px)`})}")
    (fault,) = found.faults
    assert 'the words #w "Provider only" are covered by #a' in fault and found.touches == []


def test_words_on_their_card_and_a_line_behind_the_card_are_fine(measure):
    line = ('<svg style="position:absolute;left:0;top:0" width="1080" height="1920">'
            '<path d="M0 640H1080" stroke="#000" stroke-width="12" fill="none"/></svg>')
    card = ('<div id="card" style="position:absolute;left:100px;top:500px;width:800px;height:300px;background:#fff">'
            '<p id="w" style="left:60px;top:100px" data-text>Passed on</p></div>')
    assert measure(line + card, "{card: (t) => ({transform: `translateX(${t * 5}px)`})}") == clash.Clashes()
    found = measure(card + line, "{card: (t) => ({transform: `translateX(${t * 5}px)`})}")  # now the line is in front
    assert not found.faults and "runs across the words" in found.touches[0].what


def test_words_that_have_left_are_not_hit(measure):
    body = ('<p id="gone" style="left:200px;top:600px" data-text><span id="g">Night one</span></p>'
            '<p id="came" style="left:200px;top:600px" data-text>Night two</p>')
    gone = "{g: (t) => ({opacity: t < 2 ? 1 : 0}), came: (t) => ({opacity: t < 2 ? 0 : 1})}"
    assert measure(body, gone) == clash.Clashes()
    slid = "{g: (t) => ({display: 'inline-block', transform: `translateY(${t < 2 ? 0 : 90}px)`}), came: (t) => ({opacity: t < 2 ? 0 : 1})}"
    assert measure(body, slid, "#gone{overflow:hidden;height:70px}") == clash.Clashes()
    both = measure(body, "{g: (t) => ({opacity: 1}), came: (t) => ({opacity: t < 2 ? 0 : 1})}")
    assert len(both.faults) == 1 and "on top of each other" in both.faults[0]


def test_a_page_it_cannot_read_gives_no_answer_rather_than_a_clean_one(page):
    said = []
    page.on("console", lambda m: said.append(m.text))
    page.set_content(clash.measuring("<html><body><p>no film here</p></body></html>"))
    page.wait_for_timeout(500)
    assert said and clash.measured("\n".join(said)) is None
