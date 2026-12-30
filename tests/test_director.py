"""The director (30 Dec 2026): what is worth filming is decided, and planned, before anything is built."""

import pytest

from engine.content import director
from engine.content.brag_agent import BOARD_FILE, STYLE_SKILL, prepare
from engine.content.variety import RecentPost
from engine.knowledge import load_knowledge_base
from engine.llm import Claude
from engine.models import Idea
from tests import fake_claude as fc

LIVE = RecentPost("Busy desk", "reel", "selling", "s", "11:40 AM.", ("11:40 AM.", "Two at checkout."), "", "product-demo")


def _idea(**kw):
    base = dict(title="One line", format="reel", kind="creative", style="drawn-story", shape="reversal", stream="PP-01",
                hook="h", angle="a", cta="c")
    return Idea(**{**base, **kw})


def _kb(services):
    return load_knowledge_base(services.settings.knowledge_base_path)


def test_the_library_is_whole():
    assert len(director.styles()) == 10 and len(director.shapes()) == 10
    for s in director.styles().values():
        assert s.name and s.fits and "Hero moment" in s.guide and "Never" in s.guide, s.id
        assert len(s.id) <= 32 and "\u2014" not in s.guide
    system = director.concepts_system()
    assert all(f"- {s}:" in system for s in [*director.styles(), *director.shapes()])


def test_each_of_the_ideas_gets_its_own_style_and_the_last_posts_style_rests():
    found = [fc.concept(str(n), style=s) for n, s in enumerate(["product-demo", "parody", "parody", "blueprint", "tiny-town"])]
    marks = [fc.mark(n, score) for n, score in enumerate((10, 8, 9, 7, 8))]
    assert director.choose(found, marks, [], 3, "product-demo") == [2, 4, 3]  # best parody, then other styles, not the last one's
    assert director.choose(found, marks, [], 5, "product-demo") == [2, 4, 3, 0, 1]  # repeats only when nothing else is left


def test_the_kind_that_is_due_is_chosen_before_a_better_mark():
    found = [fc.concept("a", "creative"), fc.concept("b", "educational", "blueprint")]
    assert director.choose(found, [fc.mark(0, 10), fc.mark(1, 7)], ["educational"], 2, None) == [1, 0]
    assert director.choose(found, [fc.mark(0, 10), fc.mark(1, 4)], ["educational"], 2, None) == [0, 1]  # never a weak one first


@pytest.mark.parametrize("must", director.MUSTS)
def test_a_concept_that_fails_a_must_comes_last(must):
    found = [fc.concept("a"), fc.concept("b", "selling", "blueprint")]
    assert director.choose(found, [fc.mark(0, 10, **{must: False}), fc.mark(1, 3)], ["creative"], 1, None) == [1]


def test_the_judge_never_sees_why_the_writer_likes_it(services):
    fake = fc.FakeClient(concepts=lambda k: fc.answer({"truths": ["t"], "concepts": [fc.concept("A")]}))
    out = director.concepts(Claude(services, client=fake), _kb(services), [], [], [LIVE], ["creative"], 5, [])
    assert out[0]["title"] == "A"
    judged = fake.calls[1]["messages"][0]["content"]
    assert "A happens." in judged and "It asks the owner first." not in judged and "The better the visit" not in judged
    assert "style product-demo" in fake.calls[0]["messages"][0]["content"]


def test_weak_concepts_go_back_with_the_reasons_and_good_ones_do_not(services):
    def run(score):
        rounds = iter("AB")

        def write(kwargs):
            r = next(rounds)
            return fc.answer({"truths": [], "concepts": [fc.concept(f"{r}{n}") for n in range(3)]})

        marked = {"marks": [fc.mark(n, score, why="A feature list.") for n in range(3)]}
        fake = fc.FakeClient(concepts=write, marks=lambda k: fc.answer(marked))
        return fake, director.concepts(Claude(services, client=fake), _kb(services), [], [], [], [], 3, [])

    fake, _ = run(7)
    assert len(fake.calls) == 2  # three good ones were wanted and written: one round
    fake, out = run(5)
    asked = [c["messages"][0]["content"] for c in fake.calls if "concepts" in c["output_config"]["format"]["schema"]["properties"]]
    assert len(asked) == 2 and "A0 (15 of 30): A feature list." in asked[1] and "as someone who did not write them" not in asked[0]
    assert len(out) == 5 and {c["title"][0] for c in out} == {"A", "B"}  # the best of both rounds


def _board(*scenes):
    return {"message": "m", "hero_moment": "h", "scenes": list(scenes), "sound": "s", "avoid": "a"}


HOOK, MIDDLE, END = fc.scene(0, 3, "hook"), fc.scene(3, 16), fc.scene(16, 20, "sign-off", "Try the live demo")


@pytest.mark.parametrize("scenes, problem", [
    ([], "no scenes"),
    ([HOOK, END], "2 scenes"),
    ([HOOK, fc.scene(4, 16), END], "without a gap"),
    ([HOOK, fc.scene(3, 30), fc.scene(30, 40, "sign-off")], "lasts 40 s"),
    ([fc.scene(0, 3), MIDDLE, END], "first scene is the hook"),
    ([HOOK, fc.scene(3, 16, words="word " * 37), END], "37 words"),
    ([fc.scene(0, 3, "hook", "2:40 PM."), MIDDLE, END], "clock time"),
    ([HOOK, fc.scene(3, 16, words="Two at checkout."), END], "already a line"),
    ([HOOK, fc.scene(3, 16, because="Then she sits."), END], "scene at 3 s does not follow"),
    ([HOOK, fc.scene(3, 16, because="So she sits."), fc.scene(16, 20, "sign-off", because="So it ends.")], "nothing gets in the way"),
])
def test_a_storyboard_is_checked_before_it_is_filmed(scenes, problem):
    assert any(problem in p for p in director.board_problems(_board(*scenes), [LIVE])), scenes
    assert director.board_problems(_board(HOOK, MIDDLE, END), [LIVE]) == []


def test_a_weak_storyboard_gets_one_more_try_and_never_stops_the_post(services):
    boards = [_board(HOOK, END), _board(HOOK, MIDDLE, END)]
    fake = fc.FakeClient(board=lambda k: fc.answer(boards.pop(0)))
    assert director.storyboard(Claude(services, client=fake), _kb(services), _idea(), [], "FACTS")["scenes"][1] == MIDDLE
    again = fake.calls[1]
    assert "2 scenes: use 3 to 9" in again["messages"][0]["content"] and "Drawn story" in again["system"]
    fake = fc.FakeClient(board=lambda k: fc.answer(_board(HOOK, END)))
    assert director.storyboard(Claude(services, client=fake), _kb(services), _idea(), [], "FACTS") is None  # the builder plans, as before


def test_the_builder_is_handed_the_plan_and_the_style(services, tmp_path, monkeypatch):
    from datetime import date

    from engine.content import brag_agent

    skill = tmp_path / "skill"
    skill.mkdir()
    sources = {n: STYLE_SKILL if n == "brin-reel-style" else skill for n in brag_agent.SKILLS}
    monkeypatch.setattr(brag_agent, "skill_sources", lambda: sources)
    ws = tmp_path / "ws"
    prepare(ws, _kb(services), _idea(), date(2026, 12, 30), board=_board(HOOK, MIDDLE, END))
    plan = (ws / BOARD_FILE).read_text(encoding="utf-8")
    assert "**Hero moment:** h" in plan and "## 16 to 20 s: sign-off" in plan and "Drawn story (STYLE.md)" in plan
    assert (ws / "STYLE.md").read_text(encoding="utf-8").startswith("# Drawn story")
    prepare(ws, _kb(services), _idea(style=None), date(2026, 12, 30))
    assert not (ws / BOARD_FILE).exists() and not (ws / "STYLE.md").exists()
