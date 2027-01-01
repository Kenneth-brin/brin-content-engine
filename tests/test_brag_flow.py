"""The brag agent in the daily flow (Kenneth, 17 Dec 2026: every reel): a picked reel is made by the agent, held to the
same gate, its cost recorded, rendered from its own page, and a rejected one remade with the founder's feedback.
The paid session is a stand-in here; the workspace, the checks on what will be posted, the ledger and the render
step are the real ones."""
import json
import shutil
from pathlib import Path
from decimal import Decimal

import pytest
from sqlalchemy import select

from engine.config import Settings, SettingsError
from engine.content import brag_agent
from engine.content.brag_agent import FIX_SYSTEM, STYLE_SKILL, SessionResult, brief, build_budget, caption_texts, check_page
from engine.content.templates import BRAG, BRAG_STILL
from engine.content.flow import process_picks, process_renders
from engine.content.render import Rendered, sha256
from engine.models import FAILED, RENDERED, SCRIPTED, WAITING, UsageEntry
from tests import fake_claude as fc
from tests.test_content import NOW, client, content_services, piece, seed_pick  # noqa: F401


@pytest.fixture
def brag(content_services, tmp_path, monkeypatch):  # noqa: F811
    """The flow with the brag agent on, and a stand-in for the paid session that records what it was given."""
    content_services.settings.brag_enabled = True
    content_services.settings.renders_dir = tmp_path / "renders"
    seen = {"prepared": [], "sessions": 0, "result": None, "gates": 0, "gate_results": []}

    def prepare(workspace, kb, idea, today, feedback=None, still=False, recent=None, board=None, voice=None, carousel=False,
                track=None):
        seen["voice"], seen["track"] = voice, track
        seen["recent"], seen["board"] = recent, board
        seen["prepared"].append({"workspace": workspace, "feedback": feedback, "still": still})
        shutil.rmtree(workspace, ignore_errors=True)
        start = STYLE_SKILL / ("still" if still else "kit")
        shutil.copytree(start, workspace / "reel", ignore=shutil.ignore_patterns(".hyperframes"))
        (workspace / ".claude" / "skills").mkdir(parents=True)  # what the real one copies in: must not be kept
        (workspace / "BRIEF.md").write_text(brief(kb, idea, today, feedback), encoding="utf-8")
        return {}

    def run(workspace, limits, env=None, model=None, on_log=lambda line: None, gate=None, prompt=None):
        seen["sessions"] += 1
        seen["ceiling"], seen["prompt"] = limits.budget_usd, prompt
        captions = seen.get("captions") or _captions_for(workspace / "reel")
        (workspace / "reel" / "captions.json").write_text(json.dumps(captions), encoding="utf-8")
        on_log("[cost] this query $1.90, 30 turns, success; reel so far $1.90")
        return seen["result"] or SessionResult(cost_usd=1.9, passed=True, log=["[cost] this query $1.90"])

    def make_gate(claude, kb, links, cli=None, studio=None, still=False, idea=None, recent=None, carousel=False):
        seen["gate_recent"] = recent
        seen["gate_idea"] = idea
        def gate(reel):  # the paid parts of the gate (HyperFrames check, Opus review) stand in; each call says what
            seen["gates"] += 1
            return seen["gate_results"].pop(0) if seen["gate_results"] else []
        return gate

    monkeypatch.setattr(brag_agent, "prepare", prepare)
    monkeypatch.setattr(brag_agent, "run_session", run)
    monkeypatch.setattr(brag_agent, "make_gate", make_gate)
    return content_services, seen


def _captions_for(reel) -> dict[str, str]:
    """Captions that repeat every text the page shows (what an image needs; a reel may, too)."""
    body = "\n".join(t for t in caption_texts(check_page(reel / "index.html")[1]) if t != "brinfrontdesk.com/demo")
    return {"facebook": body + "\n{link}", "linkedin": body + "\n\n{link}",
            "instagram": body + "\nbrinfrontdesk.com/demo, link in bio. #medspa"}


def _spent(session, step="content.brag") -> list[UsageEntry]:
    return session.scalars(select(UsageEntry).where(UsageEntry.step == step)).all()


def test_a_picked_reel_is_made_by_the_agent_and_rendered_from_its_own_page(brag, session):
    services, seen = brag
    seed_pick(session)
    lines = process_picks(services, client=client(), now=NOW)
    p = piece(session)
    assert (p.status, p.template) == (SCRIPTED, BRAG), lines
    folder = json.loads(p.script)["folder"]
    assert seen["board"]["hero_moment"] == "The bell stops."  # directed before it was built
    assert p.gate_notes.startswith("[director] It answers. Hero moment: The bell stops.")
    assert seen["sessions"] == 1 and seen["ceiling"] == build_budget(3.0) == 2.5  # $3 less the fix reserve
    captions = json.loads(p.captions)
    assert "utm_content=brag-" in captions["facebook"] and "{link}" not in captions["facebook"]
    assert [float(u.cost_usd) for u in _spent(session)] == [1.9]  # the agent's cost is in the month's ledger
    assert not (seen["prepared"][0]["workspace"] / ".claude").exists()  # only reel/ is kept

    given = {}

    def renderer(template, values, out, work):
        given["folder"] = str(template.folder)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"a brag reel " * 100)
        return Rendered(out, sha256=sha256(out), probe={"format": {"duration": "30", "size": "1200"}})

    process_renders(services, renderer=renderer, now=NOW)
    session.refresh(p)
    assert p.status == RENDERED and given["folder"] == folder


def test_a_reel_the_gate_failed_is_not_made_and_marketing_is_told(brag, session):
    services, seen = brag
    seen["result"] = SessionResult(cost_usd=2.1, log=["[cost] this query $2.10"])
    seen["gate_results"] = [["review: a claim is not in the Features"]] * 3  # the build, then both fix rounds
    seed_pick(session)
    fake = fc.FakeClient(fix=lambda kw: fc.answer({"edits": []}))
    process_picks(services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == FAILED and "a claim is not in the Features" in (p.detail or "")
    assert seen["sessions"] == 1 and seen["gates"] == 3 and len(fake.calls) == 4  # opening, plan, two cheap fixes, no 2nd session
    assert [float(u.cost_usd) for u in _spent(session)] == [2.1]  # what it cost is recorded even when it fails
    assert services.mailer.sent and any(m for m in services.mailer.sent if "The 9 PM caller" in m.subject)


def test_a_reel_stopped_at_its_limit_is_not_made(brag, session):
    services, seen = brag
    seen["result"] = SessionResult(cost_usd=2.55, hit_ceiling=True)
    seed_pick(session)
    process_picks(services, client=client(), now=NOW)
    p = piece(session)
    assert p.status == FAILED and "spending limit" in (p.detail or "") and seen["gates"] == 0


@pytest.mark.parametrize("on", [True, False])
def test_the_narrator_is_offered_only_when_the_setting_says_so(brag, session, monkeypatch, on):
    services, _ = brag
    services.settings.brag_voice = on
    asked = []

    def plan(claude, kb, idea, recent, facts, feedback=None, still=False, voice=False, carousel=False, opening=None):
        asked.append(voice)  # and no plan: the builder then plans for itself

    monkeypatch.setattr(brag_agent.director, "storyboard", plan)
    seed_pick(session)
    process_picks(services, client=client(), now=NOW)
    assert asked == [on] and piece(session).status == SCRIPTED


@pytest.mark.parametrize("fmt", ["reel", "image"])
def test_a_reel_is_planned_from_the_opening_that_was_marked_best(brag, session, monkeypatch, fmt):
    given = []
    plan = brag_agent.director.storyboard

    def watched(*args, opening=None, **kwargs):
        given.append(opening)
        return plan(*args, opening=opening, **kwargs)

    monkeypatch.setattr(brag_agent.director, "storyboard", watched)
    own, other = ({"way": way, "words": words, "picture": "A phone.", "change": "It rings.", "leaves_open": "Who."}
                  for way, words in (("as picked", "The 9 PM caller."), ("the question", "Is this normal?")))
    seed_pick(session, fmt=fmt)
    fake = fc.FakeClient(openings=lambda k: fc.answer({"openings": [own, other]}), ratings=lambda k: fc.ratings_even(k, "Is this normal?"))
    process_picks(brag[0], client=fake, now=NOW)
    if fmt == "image":  # an image has no first second: it is one picture
        assert given == [None]
        return
    assert given[0].words == "Is this normal?" and '[opening] "Is this normal?" (the question, 26 of 40' in piece(session).gate_notes


def test_a_reel_is_not_thrown_away_over_a_matter_of_taste(brag, session):
    # Two dollars and a day's post are not lost because a reviewer found it a little slow: the founder decides.
    services, seen = brag
    seed_pick(session)
    soft = ["watch: an owner leaves at about 9 s; Same screen."]
    seen["gate_results"] = [soft, ["check: layout broken by the fix"], ["check: layout broken by the fix"]]
    n = iter(range(9))

    def fix(kwargs):
        old = "</body>" if next(n) == 0 else "nowhere"
        return fc.answer({"edits": [{"file": "index.html", "old": old, "new": "<!-- broken --></body>"}]})

    process_picks(services, client=fc.FakeClient(fix=fix), now=NOW)
    p = piece(session)
    assert p.status == SCRIPTED and "[kept]" in p.gate_notes and "leaves at about 9 s" in p.gate_notes
    page = (Path(json.loads(p.script)["folder"]) / "index.html").read_text(encoding="utf-8")
    assert "broken" not in page  # the version before the fix that broke it


def test_a_false_impression_still_fails_a_reel(brag, session):
    services, seen = brag
    seed_pick(session)
    seen["gate_results"] = [["watch: slow", "misleads: it looks like texting"]] * 3
    process_picks(services, client=fc.FakeClient(fix=lambda k: fc.answer({"edits": []})), now=NOW)
    assert piece(session).status == FAILED


def test_a_failed_check_is_fixed_by_a_cheap_call_not_a_second_session(brag, session):
    # Prod, 17 Dec 2026: a 4-word data-detail sent the reel back, and fixing it in the agent's session cost $2.76.
    services, seen = brag
    seen["gate_results"] = [['data-detail "11:30 AM · free" is too long for a detail (at most 3 words)'], []]
    fake = fc.FakeClient(fix=lambda kw: fc.answer({"edits": [{"file": "index.html", "old": "It answers</span>",
                                                              "new": "It answers you</span>"}]}))
    seed_pick(session)
    process_picks(services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == SCRIPTED and seen["sessions"] == 1 and seen["gates"] == 2
    opened, directed, call = fake.calls  # the ways in, the director's storyboard, then the cheap fix
    assert "the first two seconds" in opened["system"]
    assert "The director" in directed["system"]
    assert call["system"] == FIX_SYSTEM and "11:30 AM" in call["messages"][0]["content"]
    page = (Path(json.loads(p.script)["folder"]) / "index.html").read_text(encoding="utf-8")
    assert "It answers you</span>" in page  # the edit was applied to the reel that will be rendered
    assert "[fix 1] passed" in (p.gate_notes or "")


def test_no_fix_is_tried_when_the_build_used_the_ceiling(brag, session):
    services, seen = brag
    seen["result"] = SessionResult(cost_usd=2.85, log=["[cost] this query $2.85"])
    seen["gate_results"] = [["review: x"]]
    fake = fc.FakeClient(fix=lambda kw: fc.answer({"edits": []}))
    seed_pick(session)
    process_picks(services, client=fake, now=NOW)
    assert piece(session).status == FAILED and len(fake.calls) == 2  # the opening and the plan, no fix


def test_no_reel_is_started_with_less_than_one_ceiling_left_this_month(brag, session):
    services, seen = brag
    services.settings.monthly_spend_cap_usd = Decimal("2")  # less than the $3 a reel may cost
    seed_pick(session)
    lines = process_picks(services, client=client(), now=NOW)
    p = piece(session)
    assert p.status == WAITING and seen["sessions"] == 0 and "less than one reel" in (p.detail or "").lower()
    assert any("waits" in line for line in lines)


def test_the_next_post_is_shown_what_the_last_one_said_but_a_remake_is_not_compared_with_itself(brag, session):
    # 29 Dec 2026: two live reels in four days were nearly the same film, because nothing knew the last one.
    from engine.models import Idea, IdeaBatch, Piece

    services, seen = brag
    seed_pick(session)
    process_picks(services, client=client(), now=NOW)
    first = piece(session)
    assert seen["recent"] == []  # nothing before it
    lines = json.loads(first.script)["shown"]
    assert json.loads(first.script)["music"] == "happy-beats-11"  # the kit's track, which this stand-in page plays
    credit = "Music: Happy Beats / Business Moves Vol. 11 by Sascha Ende, ende.app. CC BY 4.0"
    assert all(text.count("Music:") == 1 and text.endswith(credit) for text in json.loads(first.captions).values())
    assert "Again." in lines  # what it showed is kept with the post: the server's disk is not

    first.status, first.revision = WAITING, 1
    session.commit()
    process_picks(services, client=client(), now=NOW)
    assert seen["recent"] == [] == seen["gate_recent"]

    second = Idea(batch_id=session.scalars(select(IdeaBatch.id)).first(), rank=2, title="Another", format="reel", stream="PP-01",
                  hook="h", angle="a", cta="c", label="fresh", evidence_summary="", sources="[]", status="picked")
    session.add(second)
    session.flush()
    session.add(Piece(idea_id=second.id, run_date=first.run_date, format="reel", status=WAITING))
    session.commit()
    process_picks(services, client=client(), now=NOW)
    assert [(post.lines, post.music) for post in seen["recent"]] == [(tuple(lines), "happy-beats-11")]
    assert seen["gate_recent"] == seen["recent"]


def test_a_rejected_brag_reel_is_remade_with_the_founders_feedback(brag, session):
    services, seen = brag
    seed_pick(session)
    process_picks(services, client=client(), now=NOW)
    p = piece(session)
    p.status, p.revision, p.feedback = WAITING, 1, "Shorter, and show the Calls list sooner."
    session.commit()
    services.settings.brag_enabled = False  # a brag reel's new version stays a brag reel even with the switch off
    process_picks(services, client=client(), now=NOW)
    session.refresh(p)
    assert p.status == SCRIPTED and p.template == BRAG and seen["sessions"] == 2
    again = seen["prepared"][1]
    assert again["feedback"] == "Shorter, and show the Calls list sooner."
    written = (again["workspace"] / "BRIEF.md").read_text(encoding="utf-8")
    assert "The founder did not approve the last version" in written and "show the Calls list sooner" in written
    assert again["workspace"].name.endswith("-r1")  # each version in its own folder
    assert not again["still"]


def test_an_image_is_made_by_the_agent_as_a_still_and_rendered_to_a_jpg(brag, session):
    # Kenneth, 17 Dec 2026: images by the brag agent too.
    services, seen = brag
    seed_pick(session, fmt="image")
    process_picks(services, client=client(), now=NOW)
    p = piece(session)
    assert (p.status, p.template) == (SCRIPTED, BRAG_STILL)
    assert seen["prepared"][0]["still"] and "a still, not a reel" in seen["prompt"]
    assert seen["gate_idea"] is not None  # the glance test judges the image against the idea it was made for
    assert seen["ceiling"] == build_budget(2.0) == 1.5  # BRAG_IMAGE_MAX_USD's default, less the fix reserve
    assert "utm_content=brag-still-" in json.loads(p.captions)["facebook"]
    assert [float(u.cost_usd) for u in _spent(session, "content.brag-still")] == [1.9]
    given = {}

    def renderer(template, values, out, work):
        given["format"], given["still_at"] = template.format, template.still_at
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"a still " * 100)
        return Rendered(out, sha256=sha256(out), probe={"streams": [{"width": 1080, "height": 1350}]})

    process_renders(services, renderer=renderer, now=NOW)
    session.refresh(p)
    assert p.status == RENDERED and p.video_path.endswith(".jpg") and given == {"format": "image", "still_at": 0.5}


def test_an_image_caption_must_carry_every_word_on_it(brag, session):
    # The brand rule: an image never carries text that is not also in its caption (a reel's caption need not).
    services, seen = brag
    seen["captions"] = {"facebook": "Same facts, every caller. {link}", "linkedin": "Same facts, every caller. {link}",
                        "instagram": "Same facts, every caller. brinfrontdesk.com/demo, link in bio."}
    seed_pick(session, fmt="image")
    process_picks(services, client=client(), now=NOW)
    p = piece(session)
    assert p.status == FAILED and "must repeat every text shown on screen" in (p.detail or "")


def test_brag_settings():
    with pytest.raises(SettingsError, match="BRAG_ENABLED=1 needs CONTENT_ENABLED=1"):
        Settings.from_env({"BRAG_ENABLED": "1"})
    with pytest.raises(SettingsError, match="BRAG_REEL_MAX_USD"):
        Settings.from_env({"BRAG_REEL_MAX_USD": "50"})
    with pytest.raises(SettingsError, match="BRAG_IMAGE_MAX_USD"):
        Settings.from_env({"BRAG_IMAGE_MAX_USD": "0"})
    assert Settings.from_env({}).brag_image_max_usd == Decimal("2")
    assert Settings.from_env({}).brag_reel_max_usd == Decimal("3") and not Settings.from_env({}).brag_enabled


def test_the_server_refuses_to_start_the_agent_without_its_pieces(monkeypatch, capsys):
    from engine.__main__ import main
    monkeypatch.setattr(brag_agent, "skill_sources", lambda: {})  # a server image without the skills
    assert "the brag skill" in brag_agent.missing_pieces()
    monkeypatch.setenv("BRAG_ENABLED", "1")
    monkeypatch.setenv("CONTENT_ENABLED", "1")
    assert main(["check-settings"]) == 1
    assert "BRAG_ENABLED=1 but the server lacks" in capsys.readouterr().err
