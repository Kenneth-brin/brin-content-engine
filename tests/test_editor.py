"""Topic 9, step 3: the editor agent designs a reel inside the series' page. Every Claude call is the scripted FakeClient
and HyperFrames is a stand-in, so nothing is paid or rendered here; the locks are code and run for real."""

from datetime import date

from engine.config import DEFAULT_KNOWLEDGE_BASE
from engine.content.editor import Draft, Limits, edit_reel, read_draft
from engine.content.lines import OFFER_SHAPE, SAID_BY_ID
from engine.content.storyboard_writer import links_for
from engine.knowledge import load_knowledge_base
from engine.llm import Claude
from engine.models import Idea
from tests import fake_claude as fc

HOOK = "You close for the holidays. Your callers don't."
HELD = SAID_BY_ID["held"].text
URL = "brinfrontdesk.com/demo"

SCENES = f"""<div id="s1" class="clip scene" data-start="0" data-duration="4" data-track-index="2" data-hold>
  <h2 class="h" data-text><span>You close</span> <span>for the holidays.</span> Your callers don't.</h2>
</div>
<div id="s2" class="clip scene" data-start="3.67" data-duration="6" data-track-index="3" data-hold>
  <span data-label>Demo line</span><span data-detail>Dana W.</span>
  <p data-said>{HELD}</p>
</div>
<div id="s3" class="clip scene" data-start="9.33" data-duration="6.5" data-track-index="2" data-hold>
  <img src="assets/brand/lockup-frontdesk.png" alt="" /><h1 data-text>Try the live demo.</h1><div data-text>{URL}</div>
</div>"""
GOOD = Draft(styles="#s1 .h { font-family: 'Fraunces', serif; color: var(--ink); background: rgba(96, 120, 234, 0.1); }",
             scenes=SCENES, timeline='write("#s1 .h", 0); grow("#s2 p", 4.2);',
             sfx=[{"file": "drop_001.ogg", "at": 3.7, "volume": 0.5}])


def test_a_clean_draft_passes_the_locks_and_lists_what_it_shows():
    problems, shown, seconds, scenes = read_draft(GOOD)
    assert problems == []
    assert [(s.kind, s.scene, s.text) for s in shown] == [
        ("text", 1, HOOK), ("label", 2, "Demo line"), ("detail", 2, "Dana W."), ("said", 2, HELD),
        ("text", 3, "Try the live demo."), ("text", 3, URL)]
    assert abs(seconds - 15.83) < 0.01 and len(scenes) == 3


def test_the_locks_hold_the_theme_the_product_words_and_the_timing():
    def problems(**changes):
        return " | ".join(read_draft(Draft(**{**GOOD.__dict__, **changes}))[0])

    assert "not in the palette" in problems(styles="#s1 .h { color: #ff0066; }")
    assert "not in the palette" in problems(styles="#s1 .h { color: rgba(255, 0, 102, 0.5); }")
    assert "not the brand's" in problems(styles="#s1 .h { font-family: Comic Sans MS; }")
    assert "may not be redefined" in problems(styles="#s1 { --ground: #ffffff; }")
    assert "may not load" in problems(styles="@import url(https://x.test/a.css);")
    assert "may not write text" in problems(timeline='document.querySelector("#s1 h2").textContent = "Booked!";')
    assert "no clock" in problems(timeline="tl.to('#s1', {x: Math.random() * 10}, 0);")
    assert "not inside a data-text" in problems(scenes=SCENES.replace('<p data-said>', '<p>'))
    assert "word for word" in problems(scenes=SCENES.replace(HELD, "It's booked for you."))
    offer = OFFER_SHAPE.format(t1="10:30 AM", t2="1:00 PM", t3="2:30 PM", offer_day="Tuesday", offer_date="5 January")
    assert "word for word" not in problems(scenes=SCENES.replace(HELD, offer))
    assert "not a label" in problems(scenes=SCENES.replace(">Demo line<", ">Live AI agent<"))
    assert "use 555" in problems(scenes=SCENES.replace(">Dana W.<", ">713 482 0142<"))
    assert "booked" in problems(scenes=SCENES.replace("Try the live demo.", "Get booked tonight."))
    assert "needs at least" in problems(scenes=SCENES.replace('data-duration="6"', 'data-duration="2"'))
    assert "must be 15 to 30 s" in problems(scenes=SCENES.replace('data-duration="6.5"', 'data-duration="30"'))
    assert "only images under assets/brand/" in problems(scenes=SCENES.replace("assets/brand/", "https://x.test/"))
    assert "is not one of" in problems(sfx=[{"file": "airhorn.mp3", "at": 1, "volume": 0.5}])


class FakeStudio:
    def __init__(self):
        self.checked, self.looked = [], []

    def check(self, template):
        self.checked.append(template.folder / "index.html")
        return [], []

    def frames(self, template, at, out):
        self.looked.append(at)
        return [(t, b"\xff\xd8 not really a jpeg") for t in at]


def _turn(tool, payload, n):
    return fc.message([fc.text(f"Turn {n}."), fc.NS(type="tool_use", id=f"tu_{n}", name=tool, input=payload)],
                      stop="tool_use", model="claude-opus-5-5")


def _captions(missing_url=False):
    said = f'"{HOOK}" "{HELD}" Try the live demo.'
    return {"facebook": f"{said}\n{{link}}", "linkedin": f"{said}\n\n{{link}}",
            "instagram": f"{said} {'' if missing_url else URL} link in bio #medspa"}


def _run(services, tmp_path, turns, ceiling=5.0):
    fake = fc.FakeClient(gather=turns, script_review=fc.script_review_pass)
    studio = FakeStudio()
    idea = Idea(title="Closed for the holidays", format="reel", stream="PP-04", hook=HOOK, angle="x", cta="Try it.")
    out = edit_reel(Claude(services, client=fake), load_knowledge_base(DEFAULT_KNOWLEDGE_BASE), idea,
                    links_for(date(2026, 12, 15), "PP-04", 7), tmp_path, studio=studio,
                    limits=Limits(ceiling_usd=ceiling), today=date(2026, 12, 15))
    return out, fake, studio


def test_the_agent_builds_looks_and_finishes_through_the_gate(services, tmp_path):
    bad = {**GOOD.__dict__, "styles": "#s1 .h { color: #ff0066; }"}
    turns = [_turn("write_reel", bad, 1), _turn("write_reel", {"styles": GOOD.styles}, 2),
             _turn("look", {"at": [1.0, 6.0]}, 3), _turn("finish", {"captions": _captions(missing_url=True)}, 4),
             _turn("finish", {"captions": _captions()}, 5)]
    out, fake, studio = _run(services, tmp_path, turns)
    assert out.status == "passed", out.notes
    assert out.turns == 5 and len(studio.checked) == 1  # the bad build never reached the check
    editor_calls = [c for c in fake.calls if "tools" in c]
    second = editor_calls[1]["messages"][-1]["content"][0]["content"]
    assert "not in the palette" in second  # the agent was told why the first build failed
    images = [b for b in editor_calls[3]["messages"][-1]["content"][0]["content"] if b["type"] == "image"]
    assert len(images) == 2  # the frames went back as pictures
    assert editor_calls[-1]["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "output_config" in fake.calls[-1] and "tools" not in fake.calls[-1]  # the review ran last
    assert any(n.startswith("Gate:") and URL in n for n in out.notes)  # Instagram without the link text went back
    page = (out.template.folder / "index.html").read_text(encoding="utf-8")
    assert 'src="assets/bgm/track.mp3"' in page and HELD in page and "--ground: #faf7f1" in page
    assert "utm_content=" in out.final["facebook"] and out.seconds > 15


def test_the_agent_stops_at_the_spend_ceiling(services, tmp_path):
    out, fake, _ = _run(services, tmp_path, [_turn("write_reel", GOOD.__dict__, 1)] * 3, ceiling=0.0001)
    assert out.status == "failed" and "spend ceiling" in out.reason
    assert len([c for c in fake.calls if "tools" in c]) == 1  # one paid turn, then the ceiling held


def test_the_agent_cannot_finish_before_a_clean_build(services, tmp_path):
    turns = [_turn("finish", {"captions": _captions()}, 1), _turn("write_reel", GOOD.__dict__, 2),
             _turn("finish", {"captions": _captions()}, 3)]
    out, fake, _ = _run(services, tmp_path, turns)
    first = [c for c in fake.calls if "tools" in c][1]["messages"][-1]["content"][0]["content"]
    assert "not clean yet" in first and out.status == "passed"
