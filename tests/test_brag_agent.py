"""Topic 9: the brag agent. The Agent SDK session itself is not run here (it is paid and long); these hold what code
does around it: the workspace, the guard, the page locks and the gate. HyperFrames and Claude are stand-ins."""

import asyncio
import json
from datetime import date
from pathlib import Path

import pytest

from engine.config import DEFAULT_KNOWLEDGE_BASE
from engine.content.brag_agent import STYLE_SKILL, caption_texts, check_page, make_gate
from engine.content.storyboard_writer import links_for
from engine.knowledge import load_knowledge_base
from engine.llm import Claude
from tests import fake_claude as fc

KIT = STYLE_SKILL / "kit" / "index.html"
PATTERNS = STYLE_SKILL / "patterns" / "index.html"


def test_the_kit_and_the_pattern_reel_keep_their_own_rules():
    for page in (KIT, PATTERNS):
        problems, marks = check_page(page)
        assert problems == [], (page, problems)
        assert {m.kind for m in marks} >= {"text", "said", "label"}
    texts = caption_texts(check_page(KIT)[1])
    assert "Again." in texts and "Approved and on your calendar." in texts
    assert "Lip filler with Maya R." not in texts  # made-up screen text (data-ui) is not repeated in captions


def _page(tmp_path, body, style="", script=""):
    page = tmp_path / "index.html"
    page.write_text(f"<html><head><style>{style}</style></head><body>{body}<script>{script}</script></body></html>",
                    encoding="utf-8")
    return page


def test_the_page_locks(tmp_path):
    def problems(**parts):
        return " | ".join(check_page(_page(tmp_path, **{"body": '<h2 data-text>You approve</h2>', **parts}))[0])

    assert problems() == ""
    assert "not inside a marked element" in problems(body="<p>stray words</p>")
    assert "word for word" in problems(body="<p data-said>It's booked for you.</p>")
    assert "not a label" in problems(body="<span data-label>AI receptionist</span>")
    assert "longer than 40" in problems(body="<span data-ui>" + "x" * 41 + "</span>")
    assert "not in the palette" in problems(style=".a { color: #ff0066; }")
    assert "not the brand's" in problems(style=".a { font-family: Comic Sans MS; }")
    assert "from the network" in problems(body='<img src="https://x.test/a.png" /><h2 data-text>Hi</h2>')
    assert "no clock" in problems(script="tl.to('.a', { x: Math.random() }, 1);")
    assert "booked" in problems(body="<h2 data-text>Get booked tonight.</h2>")


def test_the_guard_keeps_the_session_in_its_workspace(tmp_path):
    pytest.importorskip("claude_agent_sdk")
    from engine.content.brag_agent import guard

    (tmp_path / ".claude" / "skills").mkdir(parents=True)
    can_use = guard(tmp_path)

    def verdict(tool, given):
        return asyncio.run(can_use(tool, given, None)).behavior

    assert verdict("Read", {"file_path": str(tmp_path / "reel" / "index.html")}) == "allow"
    assert verdict("Read", {"file_path": "C:/Windows/win.ini"}) == "deny"
    assert verdict("Write", {"file_path": str(tmp_path / ".claude" / "skills" / "brag" / "SKILL.md")}) == "deny"
    assert verdict("Bash", {"command": "npx --yes hyperframes@0.10.22 check"}) == "allow"
    assert verdict("Bash", {"command": "curl https://x.test"}) == "deny"
    assert verdict("Bash", {"command": "cat C:/Users/someone/.ssh/id_rsa"}) == "deny"
    assert verdict("WebFetch", {"url": "https://x.test"}) == "deny"
    assert verdict("Skill", {"skill": "brag"}) == "allow"


class FakeStudio:
    def __init__(self, problems=()):
        self.problems, self.checked = list(problems), 0

    def check(self, template):
        self.checked += 1
        return self.problems, []


def _reel(tmp_path, captions):
    reel = tmp_path / "reel"
    reel.mkdir(parents=True)
    (reel / "index.html").write_text(KIT.read_text(encoding="utf-8"), encoding="utf-8")
    if captions is not None:
        (reel / "captions.json").write_text(json.dumps(captions), encoding="utf-8")
    return reel


def _captions():
    texts = caption_texts(check_page(KIT)[1])
    body = "\n".join(t for t in texts if t != "brinfrontdesk.com/demo")
    return {"facebook": body + "\n{link}", "linkedin": body + "\n\n{link}",
            "instagram": body + "\nbrinfrontdesk.com/demo, link in bio. #medspa"}


def _gate(services, studio, review=fc.script_review_pass):
    fake = fc.FakeClient(script_review=review)
    gate = make_gate(Claude(services, client=fake), load_knowledge_base(DEFAULT_KNOWLEDGE_BASE),
                     links_for(date(2026, 12, 15), "PP-04", 7), studio=studio)
    return gate, fake


def test_the_gate_passes_a_clean_reel_and_names_every_problem_otherwise(services, tmp_path):
    studio = FakeStudio()
    gate, fake = _gate(services, studio)
    assert gate(_reel(tmp_path / "a", _captions())) == []
    assert studio.checked == 1 and len(fake.calls) == 1  # the check ran, then the review

    gate, fake = _gate(services, FakeStudio())
    assert any("captions.json is missing" in p for p in gate(_reel(tmp_path / "b", None)))
    assert not fake.calls  # no review is paid for while code still finds problems

    short = {**_captions(), "instagram": "Try the live demo. brinfrontdesk.com/demo link in bio"}
    gate, _ = _gate(services, FakeStudio())
    assert any(p.startswith("captions:") and "Missing" in p for p in gate(_reel(tmp_path / "c", short)))

    gate, fake = _gate(services, FakeStudio(["layout outside_safe_zone .a: off the column"]))
    assert gate(_reel(tmp_path / "d", _captions())) == ["check: layout outside_safe_zone .a: off the column"]

    gate, _ = _gate(services, FakeStudio(), review=fc.script_review_fail("The hold promises a duration."))
    assert gate(_reel(tmp_path / "e", _captions())) == ["review: The hold promises a duration."]


def test_the_workspace_has_everything_the_session_reads(tmp_path, monkeypatch):
    from engine.content import brag_agent

    skills = tmp_path / "skills"
    for name in brag_agent.SKILLS:
        (skills / name).mkdir(parents=True)
        (skills / name / "SKILL.md").write_text(f"---\nname: {name}\n---\n", encoding="utf-8")
    monkeypatch.setattr(brag_agent, "skill_sources", lambda: {n: (STYLE_SKILL if n == "brin-reel-style" else skills / n)
                                                               for n in brag_agent.SKILLS})
    from engine.models import Idea

    idea = Idea(title="t", format="reel", stream="PP-04", hook="h", angle="a", cta="c")
    ws = tmp_path / "ws"
    brag_agent.prepare(ws, load_knowledge_base(DEFAULT_KNOWLEDGE_BASE), idea, date(2026, 12, 15))
    for part in ("BRIEF.md", "CLEAN.md", "kit/index.html", "patterns/index.html", "reel/index.html",
                 ".claude/skills/brag/SKILL.md", ".claude/skills/brin-reel-style/SKILL.md"):
        assert (ws / part).is_file(), part
    assert sorted(Path(ws / "reference").glob("*.jpg"))
    assert "That's held for you and sent to the team to confirm." in (ws / "BRIEF.md").read_text(encoding="utf-8")
