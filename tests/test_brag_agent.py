"""Topic 9: the brag agent. The Agent SDK session itself is not run here (it is paid and long); these hold what code
does around it: the workspace, the guard, the page locks and the gate. HyperFrames and Claude are stand-ins."""

import asyncio
import base64
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest

from engine.config import DEFAULT_KNOWLEDGE_BASE
from engine.content.brag_agent import (STYLE_SKILL, caption_texts, check_page, glance_prompt, make_gate,
                                      written_message)
from engine.content.storyboard_writer import links_for
from engine.knowledge import load_knowledge_base
from engine.llm import Claude
from engine.models import Idea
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
    assert "Lip filler · 2:00 PM" not in texts  # made-up screen text (data-ui) is not repeated in captions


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

    outside = tmp_path.parent / "elsewhere" / "secret.txt"  # absolute on Windows and on Linux alike
    assert verdict("Read", {"file_path": str(tmp_path / "reel" / "index.html")}) == "allow"
    assert verdict("Read", {"file_path": str(outside)}) == "deny"
    assert verdict("Write", {"file_path": str(tmp_path / ".claude" / "skills" / "brag" / "SKILL.md")}) == "deny"
    assert verdict("Bash", {"command": "npx --yes hyperframes@0.10.22 check"}) == "allow"
    assert verdict("Bash", {"command": "curl https://x.test"}) == "deny"
    assert verdict("Bash", {"command": f"cat {outside}"}) == "deny"
    assert verdict("Bash", {"command": "ls reel 2>/dev/null"}) == "allow"
    assert verdict("WebFetch", {"url": "https://x.test"}) == "deny"
    assert verdict("Skill", {"skill": "brag"}) == "allow"
    if sys.platform != "win32":  # the server: every /path is absolute (17 Dec 2026: these were allowed)
        assert verdict("Bash", {"command": "cat /proc/self/environ"}) == "deny"  # holds the API key
        assert verdict("Bash", {"command": "head -c 200 /etc/passwd"}) == "deny"
        assert verdict("Bash", {"command": f"ls {tmp_path / 'reel'}"}) == "allow"


def test_posix_paths_in_commands_are_found_but_not_urls():
    from engine.content.brag_agent import _POSIX_ABSOLUTE
    found = _POSIX_ABSOLUTE.findall("cat /proc/self/environ; ls ./reel && curl https://x.test/a 2>/dev/null")
    assert found == ["/proc/self/environ", "/dev/null"]


class FakeStudio:
    def __init__(self, problems=(), pictures=((0.5, b"a jpeg"),)):
        self.problems, self.checked, self.pictures, self.shot = list(problems), 0, list(pictures), []

    def check(self, template):
        self.checked += 1
        return self.problems, []

    def frames(self, template, at, out):
        self.shot.append((template.format, template.height, list(at), Path(out)))
        Path(out).mkdir(parents=True)
        return self.pictures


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

    # A reel's caption need not repeat the screen (17 Dec 2026), but it may never invent a quote.
    invented = {**_captions(), "instagram": 'The line says "We can fit you in tonight." brinfrontdesk.com/demo link in bio'}
    gate, _ = _gate(services, FakeStudio())
    assert any(p.startswith("captions:") and "quotes words" in p for p in gate(_reel(tmp_path / "c", invented)))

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


def test_the_brand_colours_are_allowed_so_reels_can_vary_their_look():
    # Kenneth, 17 Dec 2026: reels flexible, not only navy to cream, but always Brin's character.
    from engine.content.brag_agent import BRAND_COLOURS, _css_problems
    assert {"#4356c9", "#0a1220", "#faf7f1"} <= BRAND_COLOURS
    assert _css_problems(".g { background: #0a1220; } .h { color: #4356c9; } .p { background: #faf7f1; }") == []
    assert any("not in the palette" in p for p in _css_problems(".a { color: #ff0066; }"))


def test_a_fix_round_only_gets_what_is_left_of_the_ceiling():
    # Round 1, 17 Dec 2026: $4.40 spent against a $3 ceiling, because the fix round started with a fresh $3.
    from engine.content.brag_agent import AgentLimits, fix_budget
    limits = AgentLimits(budget_usd=3.0)
    assert fix_budget(2.10, limits) == 0.9
    assert fix_budget(2.70, limits) is None  # too little left to fix anything
    assert fix_budget(3.40, limits) is None


def test_reel_captions_need_not_repeat_the_screen():
    from engine.content.brag_agent import caption_problems
    links = {"facebook": "https://brinfrontdesk.com/demo?f", "linkedin": "https://brinfrontdesk.com/demo?l"}
    marks = check_page(KIT)[1]
    written = {"facebook": "Your phone, handled the way you approved. Try it: {link}",
               "instagram": "Your phone, handled the way you approved. brinfrontdesk.com/demo, link in bio. #medspa",
               "linkedin": "Your phone, handled the way you approved. Try it: {link}"}
    problems, _ = caption_problems(written, links, marks)
    assert not any("must repeat" in p for p in problems), problems


def test_a_filter_without_brightness_is_refused_when_the_page_dims():
    # Round 2, 17 Dec 2026: a card stepping back from blur(0px) to blur() brightness() flashed black.
    from engine.content.brag_agent import filter_problems
    mixed = 'tl.to("#a", { filter: "blur(2px) brightness(0.9)" }); tl.to("#b", { filter: "blur(0px)" });'
    assert any("has no brightness()" in p for p in filter_problems(mixed))
    clean = ('tl.to("#a", { filter: "blur(" + (1.6 * d) + "px) brightness(" + (1 - d) + ")" }); '
             'tl.to("#b", { filter: "blur(0px) brightness(1)" });')
    assert filter_problems(clean) == []
    assert filter_problems('tl.to("#b", { filter: "blur(4px)" });') == []  # no dimming at all: nothing to mix


def test_the_meter_counts_each_message_once_and_trips_at_the_ceiling():
    from engine.content.brag_agent import SpendMeter
    from engine.llm import OPUS
    meter = SpendMeter(1.0, OPUS)
    big = {"input_tokens": 200_000, "output_tokens": 20_000}
    first = meter.add("m1", big)
    assert first > 0 and meter.add("m1", big) == first  # a message streamed twice is counted once
    assert not meter.over or first >= 1.0
    while not meter.over:
        meter.add(f"m{meter.total}", big)
    assert meter.over
    meter2 = SpendMeter(5.0, OPUS)
    meter2.settle(2.5)  # the SDK's own figure wins when it is higher
    assert meter2.total == 2.5 and meter2.add(None, None) == 2.5


def test_the_fix_call_applies_exact_edits_and_reports_the_rest(services, tmp_path):
    from engine.content.brag_agent import fix_page
    reel = tmp_path / "reel"
    reel.mkdir()
    (reel / "index.html").write_text("<p data-detail>11:30 AM · free</p><p>x</p><p>x</p>", encoding="utf-8")
    (reel / "captions.json").write_text("{}", encoding="utf-8")
    fake = fc.FakeClient(fix=lambda kw: fc.answer({"edits": [
        {"file": "index.html", "old": "<p data-detail>11:30 AM · free</p>", "new": "<p data-detail>11:30 AM</p>"},
        {"file": "index.html", "old": "<p>x</p>", "new": "<p>y</p>"}]}))  # occurs twice: not applied
    unapplied = fix_page(Claude(services, client=fake), reel, ["data-detail too long"])
    assert (reel / "index.html").read_text(encoding="utf-8").startswith("<p data-detail>11:30 AM</p>")
    assert unapplied == ["<p>x</p>"]


def test_the_agent_sees_no_secret_from_the_server(tmp_path):
    from engine.content.brag_agent import agent_env
    env = agent_env("sk-test", {"PATH": "/usr/bin", "DATABASE_URL": "postgresql://u:p@h/db", "RESEND_API_KEY": "re_x",
                                "GOOGLE_SERVICE_ACCOUNT_JSON": "{}", "HOME": "/home/app", "HYPERFRAMES_CMD": "hyperframes"})
    assert env["DATABASE_URL"] == env["RESEND_API_KEY"] == env["GOOGLE_SERVICE_ACCOUNT_JSON"] == ""  # blanked
    assert "HOME" not in env and "HYPERFRAMES_CMD" not in env  # kept as inherited
    assert env["ANTHROPIC_API_KEY"] == "sk-test" and env["PATH"].endswith("/usr/bin") and env["PYTHONPATH"]


def test_the_agent_can_run_codes_own_checks_on_its_page(tmp_path):
    import shutil
    import subprocess

    from engine.content.brag_agent import STYLE_SKILL, locks_report
    reel = tmp_path / "reel"
    shutil.copytree(STYLE_SKILL / "still", reel)
    texts = caption_texts(check_page(reel / "index.html")[1])
    body = "\n".join(t for t in texts if t != "brinfrontdesk.com/demo")
    (reel / "captions.json").write_text(json.dumps({"facebook": body + "\n{link}", "linkedin": body + "\n{link}",
                                                    "instagram": body + "\nbrinfrontdesk.com/demo, link in bio."}),
                                        encoding="utf-8")
    assert locks_report(reel, still=True) == []
    ran = subprocess.run([sys.executable, "-m", "engine.content.brag_agent", "locks", str(reel), "--still"],
                         capture_output=True, text=True, cwd=Path(__file__).resolve().parents[1])
    assert ran.returncode == 0 and ran.stdout.strip() == "clean", ran.stderr
    page = (reel / "index.html").read_text(encoding="utf-8")
    page = page.replace('<span class="l2" data-text>every time', '<span class="l2" data-detail>every time')
    (reel / "index.html").write_text(page, encoding="utf-8")
    assert any("data-detail" in p for p in locks_report(reel, still=True))


def test_both_prompts_have_the_agent_run_codes_checks_before_it_stops():
    from engine.content.brag_agent import PROMPT, STILL_PROMPT
    for prompt in (PROMPT, STILL_PROMPT):
        assert "python -m engine.content.brag_agent locks reel" in " ".join(prompt.split())


# ---------------------------------------------------------------- the glance test on stills (Kenneth, 17 Dec 2026)


def _still(tmp_path, notes="Message: Every caller gets the answer you approved, word for word.\n"):
    reel = tmp_path / "reel"
    shutil.copytree(STYLE_SKILL / "still", reel, ignore=shutil.ignore_patterns(".hyperframes"))
    texts = caption_texts(check_page(reel / "index.html")[1])
    body = "\n".join(texts)
    (reel / "captions.json").write_text(json.dumps({"facebook": body + "\n{link}", "linkedin": body + "\n\n{link}",
                                                    "instagram": body + "\nbrinfrontdesk.com/demo, link in bio."}),
                                        encoding="utf-8")
    (reel / "NOTES.md").write_text("Angle: approved answers.\n" + notes, encoding="utf-8")
    return reel


def _glance(clear=True, on_message=True, takeaway="My line gives callers the answer I approved.", problems=()):
    return lambda kwargs: fc.answer({"takeaway": takeaway, "clear": clear, "on_message": on_message,
                                     "problems": list(problems)})


def _still_gate(services, studio, glance, review=fc.script_review_pass):
    fake = fc.FakeClient(script_review=review, glance=glance)
    idea = Idea(title="Approved answers, every call", format="image", stream="PP-04", angle="the same answer each time")
    gate = make_gate(Claude(services, client=fake), load_knowledge_base(DEFAULT_KNOWLEDGE_BASE),
                     links_for(date(2026, 12, 15), "PP-04", 7), studio=studio, still=True, idea=idea)
    return gate, fake


def test_the_starter_still_says_one_thing_and_carries_no_call_to_action():
    problems, marks = check_page(STYLE_SKILL / "still" / "index.html")
    assert problems == []
    texts = [m.text for m in marks if m.kind == "text"]
    assert texts == ["Your answer,", "every time it's asked."]  # the headline is the message; the link is in captions


def test_a_still_passes_only_when_an_owner_gets_its_message_at_a_glance(services, tmp_path):
    studio = FakeStudio()
    gate, fake = _still_gate(services, studio, _glance())
    assert gate(_still(tmp_path / "a")) == []
    review, looked = fake.calls  # the review first, then the glance: one picture, then the question about it
    image, question = looked["messages"][0]["content"]
    assert image["type"] == "image" and image["source"]["data"] == base64.b64encode(b"a jpeg").decode()
    assert "Every caller gets the answer you approved" in question["text"] and "Approved answers" in question["text"]
    assert studio.shot[0][:3] == ("image", 1350, [0.5])
    assert not studio.shot[0][3].exists() and studio.shot[0][3].parent == tmp_path / "a"  # never inside reel/
    assert [u.step for u in _usage(services)][-1] == "content.brag-glance"

    gate, _ = _still_gate(services, FakeStudio(), _glance(clear=False, takeaway="Something about a calendar?",
                                                          problems=["The legend has to be decoded."]))
    assert gate(_still(tmp_path / "b")) == [
        'glance: an owner glancing at it takes away "Something about a calendar?"; The legend has to be decoded.']

    gate, _ = _still_gate(services, FakeStudio(), _glance(on_message=False, takeaway=""))
    assert gate(_still(tmp_path / "c")) == [
        "glance: an owner glancing at it takes nothing away; the point is not clear at a glance"]

    gate, _ = _still_gate(services, FakeStudio(pictures=()), _glance())
    assert gate(_still(tmp_path / "d")) == ["glance: no picture of the still could be taken to judge it"]


def test_the_glance_is_paid_for_only_once_everything_else_passed(services, tmp_path):
    gate, fake = _still_gate(services, FakeStudio(), _glance(), review=fc.script_review_fail("A claim."))
    assert gate(_still(tmp_path / "a")) == ["review: A claim."]
    assert len(fake.calls) == 1  # the review only

    studio = FakeStudio()
    gate, fake = _gate(services, studio)  # a reel has no glance test
    assert gate(_reel(tmp_path / "b", _captions())) == [] and not studio.shot and len(fake.calls) == 1


def test_the_message_line_is_read_from_the_notes(tmp_path):
    assert written_message(_still(tmp_path / "a", "- **Message:** Calls after six still get answers.\n")) == \
        "Calls after six still get answers."
    assert written_message(_still(tmp_path / "b", "")) == ""
    assert "(the agent wrote no Message line in NOTES.md)" in glance_prompt(None, "")


def _usage(services):
    from sqlalchemy import select

    from engine.models import UsageEntry
    with services.sessions() as session:
        return session.scalars(select(UsageEntry).order_by(UsageEntry.id)).all()
