"""Things running into each other (engine/content/clash.py): what counts, what is asked, and what happens to a post that has
it. The measuring itself runs in a real browser: e2e/test_clash_script.py."""

import base64
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from engine.content import brag_agent, clash, editor
from engine.content.clash import Clashes, Touch, judged, measured, measuring
from engine.content.render import RenderError
from engine.knowledge import load_knowledge_base
from engine.llm import Claude

from . import fake_claude as fc
from .test_brag_agent import FakeStudio, _captions, _reel
from .test_carousel import LINKS

WHERE = [100, 200, 300, 260]


def run(**kw):
    return {"from": 4.0, "to": 6.0, "before": True, "after": True, "most": 0.4, "first": 0.1, "last": 0.1, "peak": 5.0, "where": WHERE,
            "seen": 20, "front": 1, "slid": 300, **kw}


def answer(covered=(), pairs=()):
    return {"ms": 9, "moments": 200, "of": 200, "every": 0.1, "things": [], "covered": list(covered), "pairs": list(pairs)}


def pair(a="#car1", b="#car2", words=(False, False), **kw):
    return {"a": a, "b": b, "words": list(words), "runs": [run(**kw)]}


def cover(*at, words='#w "Provider only"', by="#arm", thin=False):
    return {"words": words, "by": by, "thin": thin, "where": WHERE, "at": [list(x) for x in at]}


def test_words_that_are_covered_are_a_fault_without_asking():
    found = judged(answer([cover((5.0, 0.2), (5.5, 0.25))]))
    assert found.faults == ['at 5.5 s the words #w "Provider only" are covered by #arm (25% of the letters), '
                            "around x 100 to 300, y 200 to 260"] and found.touches == []
    assert judged(answer([cover((5.0, 0.3))])).faults  # once, but plainly
    once = Touch(5.0, '#arm runs across the words #w "Provider only"', tuple(WHERE), 1.2)
    assert judged(answer([cover((5.0, 0.2))])) == Clashes(touches=[once])
    assert judged(answer([cover((5.0, 0.04), (5.5, 0.04))])) == Clashes()
    struck = judged(answer([cover((5.0, 0.4), (5.5, 0.4), by="#strike", thin=True)]))  # a word struck out may be the joke
    assert struck.faults == [] and len(struck.touches) == 1


@pytest.mark.parametrize(("measured_pair", "asked"), [
    (pair(), True),
    (pair(most=0.04), False),  # they only brush
    (pair(to=4.1), False),  # a cut or a whip
    (pair(before=False, after=False, slid=30), False),  # drawn as one picture: a paw on a phone
    (pair(before=False, after=False, slid=300), True),  # one slides through the other all the time it is there
    (pair(most=1.0, last=1.0, after=False), False),  # a chip lands on its card
    (pair(most=1.0, first=0.2, last=0.2), True),  # one passes right across the other
    (pair('#t "Hi"', "#card", (True, False), most=1.0, first=0.3, last=1.0), False),  # words on a card that opens
    (pair('#t "Hi"', "#card", (True, False), most=0.6, before=False, after=False, slid=0), True),  # half on, half off
    (pair('#t "Hi"', "#card", (True, False), most=1.0, last=1.0, front=0), True),  # the card is over the words
])
def test_which_touches_are_worth_a_look(measured_pair, asked):
    found = judged(answer(pairs=[measured_pair]))
    assert bool(found.touches) == asked and not found.faults


def test_two_lines_of_words_on_each_other_are_a_fault():
    both = pair('#c1 "Night one"', '#c2 "Night two"', (True, True), most=1.0, first=1.0, last=1.0)
    (fault,) = judged(answer(pairs=[both])).faults
    assert fault.startswith("at 5.0 s the words") and "on top of each other (from 4.0 to 6.0 s)" in fault


def test_one_card_over_five_things_is_one_question_and_so_are_cars_in_one_doorway():
    card = judged(answer(pairs=[pair("#call", b, most=m) for b, m in (("#a", 0.3), ("#b", 0.6), ("#c", 0.4))]))
    assert [t.what for t in card.touches] == ["#call is over #a, #b, #c from 4.0 to 6.0 s"] and card.touches[0].weight == 0.6
    door = judged(answer(pairs=[pair(a, "#door", **{"from": f, "to": 7.0}) for a, f in (("#car1", 4.0), ("#car2", 5.0), ("#car3", 6.0))]))
    assert [t.what for t in door.touches] == ["#car1, #car2, #car3 is over #door from 4.0 to 7.0 s"]
    many = judged(answer(pairs=[pair(f"#a{n}", f"#b{n}", most=n / 100, peak=30 - n) for n in range(10, 30)]))
    assert len(many.touches) == clash.MAX_ASKED and min(t.weight for t in many.touches) == 0.2  # the worst, in the order they happen
    assert [t.at for t in many.touches] == sorted(t.at for t in many.touches)


def _said(data, size=40):
    text = base64.b64encode(json.dumps(data).encode()).decode()
    parts = [text[i:i + size] for i in range(0, len(text), size)]
    return [f"CLASH {n}/{len(parts)} {part}" for n, part in enumerate(parts, 1)]


def test_an_answer_with_a_part_missing_is_no_answer():
    lines = _said(answer([cover((5.0, 0.4))]))
    assert measured("\n".join(reversed(lines))) == answer([cover((5.0, 0.4))])
    assert measured("\n".join(lines[:-1])) is None and measured("") is None
    assert measured("\n".join(_said({"error": "no film"}))) is None
    # A piece lost from the middle of a long text still reads as JSON: only the count tells.
    whole = base64.b64encode(json.dumps(answer([cover((5.0, 0.4), words="x" * 9000)])).encode()).decode()
    parts = [whole[i:i + 3000] for i in range(0, len(whole), 3000)]
    lines = [f"CLASH {i}/{len(parts)} {part}" for i, part in enumerate(parts, 1)]
    assert measured("\n".join(lines)) is not None and measured("\n".join(lines[:1] + lines[2:])) is None


def test_the_studio_measures_a_copy_and_says_when_it_could_not(tmp_path, monkeypatch):
    page = tmp_path / "reel"
    page.mkdir()
    (page / "index.html").write_text("<html><body><p data-layout-ignore>a</p></body></html>", encoding="utf-8")
    template, seen = brag_agent.template_for(page, "t"), []

    def works(command, cwd, timeout, extra_env=None):
        seen.append((Path(cwd) / "index.html").read_text(encoding="utf-8"))
        report = {"runtime": {"findings": [{"message": line} for line in _said(answer([cover((5.0, 0.4))]))]}}
        return subprocess.CompletedProcess(command, 1, json.dumps(report), "")

    monkeypatch.setattr(editor, "_run", works)
    found = editor.Studio().clashes(template, tmp_path / "copy")
    assert found.looked and len(found.faults) == 1 and len(seen) == 1
    assert clash.SCRIPT.read_text(encoding="utf-8") in seen[0] and seen[0].endswith("</script></body></html>")
    assert "<script" not in (page / "index.html").read_text(encoding="utf-8")  # the reel itself is untouched
    assert measuring("<p>a</p>").startswith("<p>a</p><script>")

    tries = []

    def broken(*args, **kwargs):
        tries.append(1)
        raise RenderError("Chrome did not start")

    for silent in (broken, lambda command, *a, **k: tries.append(1) or subprocess.CompletedProcess(command, 1, "{}", "")):
        tries.clear()
        monkeypatch.setattr(editor, "_run", silent)
        assert editor.Studio().clashes(template, tmp_path / "copy") == Clashes(looked=False) and len(tries) == 2


def _gate(services, studio, places=None, **kw):
    fake = fc.FakeClient(script_review=fc.script_review_pass, places=places)
    kb = load_knowledge_base(services.settings.knowledge_base_path)
    return brag_agent.make_gate(Claude(services, client=fake), kb, LINKS, studio=studio, **kw), fake


TOUCHES = [Touch(5.0, "#arm is over #cup from 4.0 to 6.0 s", (100, 200, 300, 260), 0.4),
           Touch(9.0, "#car is over #door from 8.0 to 9.5 s", (0, 0, 50, 50), 0.3)]


def test_what_touches_is_looked_at_and_only_the_accidents_are_problems(services, tmp_path, monkeypatch):
    boxes = []
    monkeypatch.setattr(clash, "boxed", lambda jpg, where, width, folder: boxes.append((where, width, folder.is_dir())) or b"boxed")
    studio = FakeStudio()
    studio.bumping = Clashes(touches=TOUCHES)
    gate, fake = _gate(services, studio, places=lambda k: fc.places_meant(k, accidents={1, 7}))
    reel = _reel(tmp_path / "a", _captions())
    (reel.parent / brag_agent.BOARD_FILE).write_text("# Storyboard: the arm", encoding="utf-8")
    assert gate(reel) == ["clash: at 5.0 s the arm lies across the label (#arm is over #cup from 4.0 to 6.0 s, around x 100 to 300, "
                          "y 200 to 260). Fix: Lower the arm."]
    assert boxes == [((100, 200, 300, 260), 1080, True), ((0, 0, 50, 50), 1080, True)]
    said = next(c["messages"][0]["content"] for c in fake.calls if "place 1, 5 s" in str(c) or "place 1, 5.0 s" in str(c))
    assert "2. at 9.0 s: #car is over #door" in said[-1]["text"] and "# Storyboard: the arm" in said[-1]["text"]
    assert not (reel.parent / "clash").exists() and not (reel.parent / "touches").exists()

    gate, fake = _gate(services, studio)  # all of it is meant
    assert gate(_reel(tmp_path / "b", _captions())) == []
    studio.bumping = Clashes()
    gate, fake = _gate(services, studio)  # nothing touches: nobody is asked
    assert gate(_reel(tmp_path / "c", _captions())) == [] and "place 1" not in str(fake.calls)


def test_an_answer_about_a_place_that_was_not_shown_is_left_out():
    class Says:
        def structured(self, **kwargs):
            return {"places": [{"number": n, "seen": "it bumps", "fix": "Move it.", "verdict": "accident"} for n in (0, 2, 7)]}

    (problem,), meant = clash.ask(Says(), "m", TOUCHES, [b"1", b"2"])
    assert problem.startswith("at 9.0 s it bumps") and meant == []


def test_what_was_meant_is_not_asked_again_until_it_moves(services, tmp_path, monkeypatch):
    monkeypatch.setattr(clash, "boxed", lambda *args: b"boxed")
    studio, asked, verdicts = FakeStudio(), [], [{1}, set(), {1, 2}]

    def places(kwargs):
        asked.append(kwargs["messages"][0]["content"][-1]["text"])
        return fc.places_meant(kwargs, accidents=verdicts[len(asked) - 1])

    gate, _ = _gate(services, studio, places=places)
    arm, car = TOUCHES
    studio.bumping = Clashes(touches=[arm, car])
    assert len(gate(_reel(tmp_path / "a", _captions()))) == 1  # the arm is an accident, the car is meant
    studio.bumping = Clashes(touches=[arm, Touch(9.2, "#car is over #door from 8.1 to 9.6 s", (5, 0, 45, 50), 0.3)])
    assert gate(_reel(tmp_path / "b", _captions())) == []  # an accident is looked at again: it may have been put right
    assert "#arm" in asked[1] and "#car" not in asked[1]
    assert gate(_reel(tmp_path / "c", _captions())) == [] and len(asked) == 2  # all settled: nobody is asked
    studio.bumping = Clashes(touches=[Touch(5.0, arm.what, (100, 230, 300, 290), 0.4), Touch(7.0, car.what, car.where, 0.3),
                                      Touch(9.0, "#bus is over #door from 8.0 to 9.5 s", car.where, 0.3)])
    assert len(gate(_reel(tmp_path / "d", _captions()))) == 2 and all(x in asked[2] for x in ("#arm", "#car", "#bus"))


def test_not_being_able_to_look_is_said_not_taken_for_clean(services, tmp_path):
    studio = FakeStudio()
    studio.bumping = Clashes(looked=False)
    assert _gate(services, studio)[0](_reel(tmp_path / "a", _captions())) == \
        ["clash: it could not be measured whether things run into each other"]
    studio.bumping = Clashes(touches=TOUCHES)
    studio.frames = lambda template, at, out: [(t, b"x") for t in at[:1]] if template.id == "clash" else [(t, b"x") for t in at]
    Path(tmp_path / "b").mkdir()
    problems = _gate(services, studio)[0](_reel(tmp_path / "b" / "x", _captions()))
    assert problems == ["clash: it could not be looked at everywhere two things touch"]


def test_the_box_is_asked_for_around_the_place_and_the_bare_picture_does_when_it_cannot_be_drawn(tmp_path, monkeypatch):
    asked = []

    def draws(command, **kwargs):
        asked.append(command[command.index("-vf") + 1])
        Path(command[-1]).write_bytes(b"boxed")

    monkeypatch.setattr(clash.subprocess, "run", draws)
    assert clash.boxed(b"bare", (400, 5, 600, 100), 1080, tmp_path / "a") == b"boxed"
    assert asked == ["drawbox=x=386*iw/1080:y=0*iw/1080:w=228*iw/1080:h=123*iw/1080:color=red:t=4"]

    def missing(command, **kwargs):
        raise FileNotFoundError("ffmpeg")

    for cannot in (missing, lambda command, **kwargs: None):
        monkeypatch.setattr(clash.subprocess, "run", cannot)
        assert clash.boxed(b"bare", (400, 5, 600, 100), 1080, tmp_path / "b") == b"bare"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg, which CI's test machine does not have")
def test_the_box_is_drawn_in_the_pictures_own_scale(tmp_path):
    made = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=white:s=540x960", "-frames:v", "1", "-f", "mjpeg", "-"],
                          capture_output=True, check=True).stdout
    boxed = clash.boxed(made, (400, 800, 600, 1000), 1080, tmp_path)

    def grey(jpg, x, y):
        return subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-vf", f"crop=2:2:{x}:{y},scale=1:1", "-pix_fmt", "rgb24",
                               "-f", "rawvideo", "-"], input=jpg, capture_output=True, check=True).stdout

    edge, inside = grey(boxed, 194, 450), grey(boxed, 250, 450)
    assert edge[0] > 200 and edge[1] < 90 and min(inside) > 230
    assert clash.boxed(b"not a picture", (0, 0, 10, 10), 1080, tmp_path) == b"not a picture"
