"""Carousels (30 Dec 2026): several stills on one page, planned, checked and pictured as one post."""

import json
import os
import shutil
import sys
from datetime import date
from functools import partial
from pathlib import Path

import pytest

from engine.content import brag_agent, carousel, director
from engine.content.brag_agent import STYLE_SKILL, caption_problems, check_page, locks_report, make_gate, make_reel, only_soft, template_for
from engine.content.clash import Clashes
from engine.content.render import HyperframesRenderer
from engine.knowledge import load_knowledge_base
from engine.llm import Claude
from engine.models import Idea
from tests import fake_claude as fc

FAKE_CLI = f'"{Path(sys.executable).as_posix()}" "{(Path(__file__).parent / "fake_hyperframes.py").as_posix()}"'
STARTER = STYLE_SKILL / "carousel.html"
LINKS = {"facebook": "https://brinfrontdesk.com/demo?a", "linkedin": "https://brinfrontdesk.com/demo?b"}
COVER = "What does every caller ask first?"


def _idea():
    return Idea(title="What callers ask", format="carousel", kind="educational", stream="evergreen", hook=COVER, angle="a list",
                cta="Save this")


def _captions(body=COVER):
    return {"facebook": f"{body} It is the price. {{link}}", "linkedin": f"{body} It is the price. {{link}}",
            "instagram": f"{body} It is the price. brinfrontdesk.com/demo, link in bio."}


def _set(folder, change=lambda page: page, captions=None):
    reel = folder / "reel"
    shutil.copytree(STYLE_SKILL / "still", reel, ignore=shutil.ignore_patterns(".hyperframes"), dirs_exist_ok=True)
    (reel / "index.html").write_text(change(STARTER.read_text(encoding="utf-8")), encoding="utf-8")
    (reel / "captions.json").write_text(json.dumps(captions or _captions()), encoding="utf-8")
    (reel / "NOTES.md").write_text("Message: Write your answers down once.\n", encoding="utf-8")
    return reel


def stand_in_skills(monkeypatch, tmp_path):
    """HyperFrames' own skills are on a laptop and in the server's image, not where CI runs the tests."""
    skill = tmp_path / "skill"
    skill.mkdir()
    sources = {n: STYLE_SKILL if n == "brin-reel-style" else skill for n in brag_agent.SKILLS}
    monkeypatch.setattr(brag_agent, "skill_sources", lambda: sources)


class Studio:
    missing = 0

    def check(self, template):
        return [], []

    def clashes(self, template, out):
        return getattr(self, "bumping", Clashes())

    def frames(self, template, at, out):
        self.at = at
        Path(out).mkdir(parents=True)
        return [(t, b"a jpeg") for t in at[: len(at) - self.missing]]


def _gate(services, swipe=None, studio=None):
    fake = fc.FakeClient(script_review=fc.script_review_pass, swipe=swipe)
    kb = load_knowledge_base(services.settings.knowledge_base_path)
    return make_gate(Claude(services, client=fake), kb, LINKS, studio=studio or Studio(), still=True, idea=_idea(), carousel=True), fake


def test_the_starter_is_a_clean_carousel(tmp_path):
    reel = _set(tmp_path)
    assert locks_report(reel, carousel=True) == []
    marks = check_page(reel / "index.html")[1]
    assert carousel.moments(marks) == [0.5, 1.5, 2.5, 3.5, 4.5]
    assert carousel.cover_texts(marks) == ["What does every caller", "ask first?"]


@pytest.mark.parametrize(("old", "new", "problem"), [
    ('data-slide="3" data-start="2"', 'data-slide="3" data-start="2.5"', 'slide 3 must be data-slide="3" data-start="2" data-duration="1"'),
    ('data-slide="2"', 'data-slide="4"', "slide 2 must be"),
    ('data-start="0" data-duration="5"', 'data-start="0" data-duration="6"', 'the root lasts one second a slide: data-duration="5"'),
    ("Save this for Monday.", "Save this " + "for Monday " * 25, "slide 5 has 55 words: at most 45"),
    ('<section class="clip slide" id="s5" data-slide="5"', '<section class="clip slide" id="s5"', "the page has 4"),
    ("assets/brand/mark.png", "assets/x.png", "the Brin mark is missing: put it on slide 5"),
    ("font-size: 104px", "font-size: 24px", "text of 24 px cannot be read on a phone"),
    ('<p class="big" data-text>Save this for Monday.</p>', "", None),
])
def test_code_measures_the_set(tmp_path, old, new, problem):
    reel = _set(tmp_path, lambda page: page.replace(old, new, 1))
    found = locks_report(reel, carousel=True)
    assert found == [] if problem is None else any(problem in p for p in found), found


def test_a_slide_with_no_words_and_words_on_no_slide_are_found(tmp_path):
    wordless = _set(tmp_path / "a", lambda p: p.replace("data-text>The price.</p>", "></p>").replace(
        "data-said>How much is a HydraFacial?</p>", "></p>", 1))
    assert "slides: slide 2 has no words" in locks_report(wordless, carousel=True)
    loose = _set(tmp_path / "b", lambda p: p.replace('data-height="1350">', 'data-height="1350"><p data-text>Loose words</p>', 1))
    assert 'slides: "Loose words" is not inside a slide' in locks_report(loose, carousel=True)


def test_captions_carry_the_cover_and_the_slides_go_out_as_alternative_text(tmp_path):
    marks = check_page(_set(tmp_path) / "index.html")[1]
    assert caption_problems(_captions(), LINKS, marks, still=True)[0] == []
    found = caption_problems(_captions("Callers ask one thing."), LINKS, marks, still=True)[0]
    assert found and all("must repeat every text" in p and "ask first?" in p and "Monday" not in p for p in found)
    quoting = _captions(COVER + ' "How much is a HydraFacial?"')  # shown on slide 2, so it may be quoted
    assert caption_problems(quoting, LINKS, marks, still=True)[0] == []
    alts = carousel.alt_texts(marks)
    assert alts[0] == "Slide 1 of 5. What does every caller ask first?"
    assert alts[1] == "Slide 2 of 5. The price. How much is a HydraFacial?"
    long = carousel.alt_texts([brag_agent.Mark("text", "word " * 400, 1)])[0]
    assert len(long) <= 1000 and long.endswith("word...")


def test_a_still_must_still_repeat_every_word():
    marks = check_page(STYLE_SKILL / "still" / "index.html")[1]
    assert not any(m.slide for m in marks)
    assert any("must repeat every text" in p for p in caption_problems(_captions(), LINKS, marks, still=True)[0])


def test_the_gate_looks_at_every_slide_once(services, tmp_path):
    studio = Studio()
    gate, fake = _gate(services, studio=studio)
    assert gate(_set(tmp_path)) == []
    assert studio.at == [0.5, 1.5, 2.5, 3.5, 4.5]
    seen = fake.calls[-1]["messages"][0]["content"]
    assert sum(part.get("type") == "image" for part in seen) == 5
    assert [part["text"] for part in seen[:-1] if part["type"] == "text"] == [f"Slide {n}:" for n in range(1, 6)]
    assert "Write your answers down once." in seen[-1]["text"]
    assert not (tmp_path / "slides").exists()


def test_the_gate_measures_before_it_pays(services, tmp_path):
    gate, fake = _gate(services)
    assert any("slide 2 must be" in p for p in gate(_set(tmp_path, lambda p: p.replace('data-slide="2"', 'data-slide="7"'))))
    assert not fake.calls


def test_what_an_owner_says_about_the_set_becomes_problems(services, tmp_path):
    said = {"cover_works": False, "cover_fix": "Ask it larger.", "swipes_to_end": False, "stops_at": 3, "why": ["Slide 3 repeats 2."],
            "unreadable": ["Slide 4: the small label."], "bumps": ["Slide 5: the line crosses the mark."],
            "misleads": [{"believes": "It texts.", "certain": True, "fix": "Draw a call."}]}
    found = _gate(services, partial(fc.swipe_pass, **said))[0](_set(tmp_path / "a"))
    assert found == ["misleads: a viewer may believe: It texts. Fix: Draw a call.", "unreadable: Slide 4: the small label.",
                     "clash: Slide 5: the line crosses the mark.", "swipe: the cover gives no reason to swipe; Ask it larger.",
                     "swipe: an owner stops at slide 3; Slide 3 repeats 2."]
    assert only_soft(found[1:]) and not only_soft(found[:1])  # a false impression is never posted
    studio = Studio()
    studio.missing = 1
    assert _gate(services, studio=studio)[0](_set(tmp_path / "b")) == ["slides: 4 of 5 slides could be pictured to judge them"]


def _board(*scenes):
    return {"message": "M", "hero_moment": "H", "scenes": list(scenes), "sound": "none", "avoid": "A"}


def test_the_director_plans_slides_not_seconds(services):
    good = [fc.scene(0, 1, "hook"), *(fc.scene(n, n + 1, words=f"Point {n}.") for n in range(1, 4)),
            fc.scene(4, 5, "sign-off", "Save this.")]
    check = lambda *scenes: director.board_problems(_board(*scenes), [], True, True)  # noqa: E731
    assert check(*good) == []
    assert any("4 slides: use 5 to 8" in p for p in check(*good[:3], fc.scene(3, 4, "sign-off")))
    assert any("one slide" in p for p in check(*good[:4], fc.scene(4, 7, "sign-off")))
    assert any("first slide is the hook" in p for p in check(fc.scene(0, 1), *good[1:]))
    assert any("slide 2 has 40 words" in p for p in check(good[0], fc.scene(1, 2, words="word " * 40), *good[2:]))
    assert check(good[0], fc.scene(1, 2, because=" "), *good[2:]) == ["slide 2 does not say what the slide before left open"]
    fake = fc.FakeClient()
    kb = load_knowledge_base(services.settings.knowledge_base_path)
    made = director.storyboard(Claude(services, client=fake), kb, _idea(), [], "FACTS", still=True, carousel=True)
    asked = json.dumps(fake.calls[0]["system"])
    assert len(made["scenes"]) == 5 and "a reason to save it" in asked and "Frame 0 is a finished picture" not in asked
    assert "## Slide 2: escalation" in director.board_text(made, _idea(), True)


def test_the_whole_way_from_idea_to_folder(services, tmp_path, monkeypatch):
    stand_in_skills(monkeypatch, tmp_path)
    monkeypatch.setattr(brag_agent, "make_gate", partial(make_gate, studio=Studio()))
    asked = {}

    def runner(workspace, limits, env, model, on_log, gate, prompt):
        asked["prompt"], asked["page"] = prompt, (workspace / "reel" / "index.html").read_text(encoding="utf-8")
        asked["board"] = (workspace / "STORYBOARD.md").read_text(encoding="utf-8")
        _set(workspace)
        return brag_agent.SessionResult(cost_usd=1.0)

    kb = load_knowledge_base(services.settings.knowledge_base_path)
    fake = fc.FakeClient(script_review=fc.script_review_pass)
    made = make_reel(Claude(services, client=fake), kb, _idea(), tmp_path / "ws", date(2026, 12, 30), LINKS, 2.5, {},
                     runner=runner, carousel=True)
    assert made.status == "passed", made.reason
    assert asked["prompt"] == carousel.PROMPT and asked["page"] == STARTER.read_text(encoding="utf-8")
    assert "## Slide 1: hook" in asked["board"]
    assert made.captions["facebook"].endswith(LINKS["facebook"])


def test_every_slide_is_pictured_in_order_and_checked(tmp_path, monkeypatch):
    log = tmp_path / "log"
    renderer = HyperframesRenderer(command=FAKE_CLI, ffprobe=FAKE_CLI, ffmpeg=FAKE_CLI, extra_env={"FAKE_LOG": str(log)})
    template = template_for(_set(tmp_path), "slide", still=True)
    made = renderer.slides(template, tmp_path / "out" / "post.jpg", tmp_path / "w")
    assert [m.path.name for m in made] == [f"post-{n}.jpg" for n in range(1, 6)] and all(m.path.is_file() and not m.problems for m in made)
    calls = [json.loads(line)["args"] for line in log.read_text(encoding="utf-8").splitlines()]
    assert calls[1][:4] == ["snapshot", ".", "--at", "0.5,1.5,2.5,3.5,4.5"]
    assert [Path(c[4]).name for c in calls if c[:3] == ["-v", "error", "-y"]] == [f"frame-0{n}.png" for n in range(5)]
    big = json.dumps({"streams": [{"codec_type": "video", "codec_name": "mjpeg", "width": 1080, "height": 1080}]})
    renderer.extra_env = {"FAKE_PROBE": big}
    assert all("1080x1080" in m.problems[0] for m in renderer.slides(template, tmp_path / "o2" / "p.jpg", tmp_path / "w2"))
    bad = {"code": "x", "severity": "error", "message": "bad"}
    renderer.extra_env = {"FAKE_CHECK": json.dumps({"ok": False, "lint": {"findings": [bad]}})}
    stopped = renderer.slides(template, tmp_path / "o3" / "p.jpg", tmp_path / "w3")
    assert len(stopped) == 1 and stopped[0].problems and not os.path.exists(tmp_path / "o3")


def test_the_daily_flow_does_not_offer_carousels_yet():
    from engine.ideas.prompts import FORMATS
    assert "carousel" not in FORMATS  # the social poster takes one file a post
