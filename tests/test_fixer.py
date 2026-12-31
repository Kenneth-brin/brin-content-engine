"""The cheap fix rounds (30 Dec 2026): the fixer sees what it fixes, remembers, keeps the brand, and the best version wins."""

import json
import shutil
from datetime import date
from functools import partial
from types import SimpleNamespace

import pytest

from engine.content import brag_agent
from engine.content.brag_agent import STYLE_SKILL, badness, fix_page, fold_drawings, make_gate, make_reel, places
from engine.content.carousel import looked_before
from engine.knowledge import load_knowledge_base
from engine.llm import Claude
from tests import fake_claude as fc
from tests.test_carousel import LINKS, Studio, _idea, _set, stand_in_skills

LONG = "M0 0 " + "L10 10 " * 90


def _page(tmp_path, body):
    (tmp_path / "index.html").write_text(body, encoding="utf-8")
    (tmp_path / "captions.json").write_text("{}", encoding="utf-8")
    return tmp_path


def _edits(*pairs):
    return lambda kwargs: fc.answer({"edits": [{"file": "index.html", "old": a, "new": b} for a, b in pairs]})


def test_long_drawings_are_named_not_sent_and_come_back_whole(services, tmp_path):
    body = f'<p>small</p><path d="{LONG}"/><path d="{LONG}"/><path d="M1 1 L2 2"/>'
    short, drawings = fold_drawings(body)
    assert short == '<p>small</p><path d="[drawing 1]"/><path d="[drawing 1]"/><path d="M1 1 L2 2"/>' and drawings == {"[drawing 1]": LONG}
    fake = fc.FakeClient(fix=_edits(("<p>small</p>", "<p>large</p>"), ('d="M1 1 L2 2"', 'd="M3 3 L4 4"')))
    assert fix_page(Claude(services, client=fake), _page(tmp_path, body), ["clash: x"]) == []
    assert LONG not in str(fake.calls[0]["messages"])
    after = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert after == body.replace("small", "large").replace("M1 1 L2 2", "M3 3 L4 4")


def test_the_brand_is_never_removed_to_settle_a_problem(services, tmp_path):
    body = '<img src="assets/brand/mark.png"><p>tiny</p>'
    fake = fc.FakeClient(fix=_edits(('<img src="assets/brand/mark.png">', ""), ("<p>tiny</p>", "<p>big</p>")))
    left = fix_page(Claude(services, client=fake), _page(tmp_path, body), ["unreadable: the mark"])
    assert left == ["it would have removed the Brin mark"]
    assert (tmp_path / "index.html").read_text(encoding="utf-8") == '<img src="assets/brand/mark.png"><p>big</p>'


def test_the_fixer_sees_the_places_and_what_earlier_rounds_did(services, tmp_path):
    fake = fc.FakeClient(fix=_edits())
    fix_page(Claude(services, client=fake), _page(tmp_path, "<p>x</p>"), ["clash: Slide 3: the line"], True,
             [("slide 3", b"three"), ("slide 8", b"eight")], ["These were put right, keep them so: the logo"])
    asked = fake.calls[0]["messages"][0]["content"]
    assert [part["type"] for part in asked] == ["text", "image", "text", "image", "text"]
    assert asked[0]["text"] == "slide 3:" and asked[2]["text"] == "slide 8:"
    assert asked[-1]["text"].startswith("The pictures above, in order: slide 3, slide 8.")
    assert "Earlier rounds:\n- These were put right, keep them so: the logo" in asked[-1]["text"]


def test_it_looks_where_the_problems_are(tmp_path, monkeypatch):
    reel = _set(tmp_path)
    assert places(["clash: Slide 3: the line", "unreadable: slide 5: the label"], reel, True) == [("slide 3", 2.5), ("slide 5", 4.5)]
    assert places(["swipe: the cover gives no reason to swipe; x", "clash: Slide 9: x"], reel, True) == [("slide 1", 0.5)]
    assert len(places(["swipe: an owner stops before the end; dull"], reel, True)) == 5  # no slide named: all of them
    assert places(["slides: the Brin mark is missing: put it on slide 5 (x)"], reel, True) == [("slide 5", 4.5)]
    assert places(["captions: The Facebook caption is empty."], reel, True) == []  # nothing to see
    shutil.copy2(STYLE_SKILL / "still" / "index.html", reel / "index.html")
    assert places(["glance: unclear"], reel, True) == [("the image", 0.5)]
    monkeypatch.setattr(brag_agent, "template_for", lambda *a, **k: SimpleNamespace(duration=20.0))
    named = places(["still: nothing moves from 5.0 to 9.0 s", "watch: an owner leaves at about 12.5 s; 40 s"], reel, False)
    assert [t for _, t in named] == [5.0, 9.0, 12.5]
    assert [t for _, t in places(["stop: no hook"], reel, False)] == [0.0, 1.0, 2.0]


def test_which_version_is_better():
    order = [[], ["clash: a"], ["clash: a", "swipe: b"], ["misleads: a"], ["review: a"], ["review: a", "review: b"], ["check: a"],
             ["captions: a"], ["captions: a", "slides: b"]]
    assert sorted(order, key=badness) == order
    assert badness(["captions: a", "clash: b"]) > badness(["review: a"])  # the earliest thing that failed decides


def test_a_second_look_settles_the_first():
    assert looked_before(None) == looked_before([]) == ""
    text = looked_before(["clash: the line"])
    assert "- clash: the line" in text and "always say what misleads" in text


def test_the_gate_remembers_and_can_show_the_fixer(services, tmp_path):
    said = iter([["Slide 3: the line."], []])
    fake = fc.FakeClient(script_review=fc.script_review_pass, swipe=lambda k: fc.swipe_pass(k, bumps=next(said)))
    gate = make_gate(Claude(services, client=fake), load_knowledge_base(services.settings.knowledge_base_path), LINKS, studio=Studio(),
                     still=True, idea=_idea(), carousel=True)
    reel = _set(tmp_path)
    first = gate(reel)
    assert first == ["clash: Slide 3: the line."] and gate(reel) == []
    looks = [c["messages"][0]["content"][-1]["text"] for c in fake.calls if isinstance(c["messages"][0]["content"], list)]
    assert "You looked at this post before" not in looks[0] and "- clash: Slide 3: the line." in looks[1]
    assert gate.look(reel, first) == [("slide 3", b"a jpeg")] and gate.look(reel, ["captions: x"]) == []
    assert not (tmp_path / "look").exists()


@pytest.mark.parametrize(("rounds", "page", "says"), [
    ([["watch: a"], ["watch: b", "watch: c"], ["watch: d", "watch: e"]], "as built", "[undone]"),
    ([["watch: a", "watch: b"], ["watch: c"], ["watch: d", "watch: e"]], "round 1", "[undone]"),
    ([["clash: a", "clash: b"], ["clash: c"], []], "round 2", "passed"),
    ([["captions: a"], ["review: b", "review: c"], ["watch: d"]], "round 2", "[kept]"),
    # What runs into what gets two rounds more, and weighs more than what is left to taste.
    ([["clash: a"], ["clash: b", "clash: c"], ["clash: d", "clash: e"], ["watch: f", "watch: g"]], "round 3", "[kept]"),
    ([["clash: a"], ["clash: b", "clash: c"], ["clash: d", "clash: e"], ["clash: f", "clash: g"], []], "round 4", "passed"),
    ([["clash: a"], *[["clash: b", "clash: c"]] * 4], "as built", "[kept]"),
    # Not being able to look is nothing to fix, and never better than clashes that are known.
    ([["clash: it could not be measured"]], "as built", "[kept]"),
    ([["clash: a", "clash: b"], ["clash: it could not be measured"], ["clash: c"], []], "round 3", "passed"),
])
def test_the_best_version_is_kept_not_the_last(services, tmp_path, monkeypatch, rounds, page, says):
    stand_in_skills(monkeypatch, tmp_path)
    results, asked = iter(rounds), []

    def runner(workspace, limits, env, model, on_log, gate, prompt):
        reel = _set(workspace, lambda p: p.replace("<!doctype html>", "<!doctype html><!-- as built -->"))
        (reel / "NOTES.md").write_text("Message: x\n", encoding="utf-8")
        return brag_agent.SessionResult(cost_usd=1.0)

    def fix(kwargs):
        asked.append(json.dumps(kwargs["messages"]))
        now = (tmp_path / "ws" / "reel" / "index.html").read_text(encoding="utf-8").split("<!-- ")[1].split(" -->")[0]
        return fc.answer({"edits": [{"file": "index.html", "old": f"<!-- {now} -->", "new": f"<!-- round {len(asked)} -->"}]})

    kb = load_knowledge_base(services.settings.knowledge_base_path)
    made = make_reel(Claude(services, client=fc.FakeClient(fix=fix)), kb, _idea(), tmp_path / "ws", date(2026, 12, 30), LINKS, 2.5, {},
                     runner=partial(runner), carousel=True, gate=lambda reel: next(results))
    assert made.status == "passed", made.reason
    assert f"<!-- {page} -->" in (made.folder / "index.html").read_text(encoding="utf-8")
    assert any(says in n for n in made.notes)
    assert len(asked) == len(rounds) - 1  # nothing is paid for that could not help
    if not asked:
        return
    assert ("was undone" in asked[1]) == (badness(rounds[1]) >= badness(rounds[0]))
    assert ("put right, keep them so" in asked[1]) == (badness(rounds[1]) < badness(rounds[0]))
