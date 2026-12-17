"""The brag agent in the daily flow (Kenneth, 17 Dec 2026: every reel): a picked reel is made by the agent, held to the
same gate, its cost recorded, rendered from its own page, and a rejected one remade with the founder's feedback.
The paid session is a stand-in here; the workspace, the checks on what will be posted, the ledger and the render
step are the real ones."""
import json
import shutil
from decimal import Decimal

import pytest
from sqlalchemy import select

from engine.config import Settings, SettingsError
from engine.content import brag_agent
from engine.content.brag_agent import BRAG, STYLE_SKILL, SessionResult, brief
from engine.content.flow import process_picks, process_renders
from engine.content.render import Rendered, sha256
from engine.models import FAILED, RENDERED, SCRIPTED, WAITING, UsageEntry
from tests import fake_claude as fc
from tests.test_brag_agent import _captions
from tests.test_content import NOW, client, content_services, piece, seed_pick  # noqa: F401


@pytest.fixture
def brag(content_services, tmp_path, monkeypatch):  # noqa: F811
    """The flow with the brag agent on, and a stand-in for the paid session that records what it was given."""
    content_services.settings.brag_enabled = True
    content_services.settings.renders_dir = tmp_path / "renders"
    seen = {"prepared": [], "sessions": 0, "result": None}

    def prepare(workspace, kb, idea, today, feedback=None):
        seen["prepared"].append({"workspace": workspace, "feedback": feedback})
        shutil.rmtree(workspace, ignore_errors=True)
        shutil.copytree(STYLE_SKILL / "kit", workspace / "reel", ignore=shutil.ignore_patterns(".hyperframes"))
        (workspace / ".claude" / "skills").mkdir(parents=True)  # what the real one copies in: must not be kept
        (workspace / "BRIEF.md").write_text(brief(kb, idea, today, feedback), encoding="utf-8")
        return {}

    def run(workspace, limits, env=None, model=None, on_log=lambda line: None, gate=None):
        seen["sessions"] += 1
        seen["ceiling"] = limits.budget_usd
        (workspace / "reel" / "captions.json").write_text(json.dumps(_captions()), encoding="utf-8")
        on_log("[cost] this query $1.90, 30 turns, success; reel so far $1.90")
        return seen["result"] or SessionResult(cost_usd=1.9, passed=True, log=["[cost] this query $1.90"])

    monkeypatch.setattr(brag_agent, "prepare", prepare)
    monkeypatch.setattr(brag_agent, "run_session", run)
    return content_services, seen


def _spent(session) -> list[UsageEntry]:
    return session.scalars(select(UsageEntry).where(UsageEntry.step == "content.brag")).all()


def test_a_picked_reel_is_made_by_the_agent_and_rendered_from_its_own_page(brag, session):
    services, seen = brag
    seed_pick(session)
    lines = process_picks(services, client=client(), now=NOW)
    p = piece(session)
    assert (p.status, p.template) == (SCRIPTED, BRAG), lines
    folder = json.loads(p.script)["folder"]
    assert seen["sessions"] == 1 and seen["ceiling"] == 3.0  # BRAG_REEL_MAX_USD's default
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
    seen["result"] = SessionResult(cost_usd=2.6, passed=False, gate_problems=["review: a claim is not in the Features"])
    seed_pick(session)
    process_picks(services, client=client(), now=NOW)
    p = piece(session)
    assert p.status == FAILED and "a claim is not in the Features" in (p.detail or "")
    assert [float(u.cost_usd) for u in _spent(session)] == [2.6]  # what it cost is recorded even when it fails
    assert services.mailer.sent and any(m for m in services.mailer.sent if "The 9 PM caller" in m.subject)


def test_a_reel_stopped_at_its_ceiling_is_not_made(brag, session):
    services, seen = brag
    seen["result"] = SessionResult(cost_usd=3.05, hit_ceiling=True)
    seed_pick(session)
    process_picks(services, client=client(), now=NOW)
    p = piece(session)
    assert p.status == FAILED and "ceiling" in (p.detail or "")


def test_no_reel_is_started_with_less_than_one_ceiling_left_this_month(brag, session):
    services, seen = brag
    services.settings.monthly_spend_cap_usd = Decimal("2")  # less than the $3 a reel may cost
    seed_pick(session)
    lines = process_picks(services, client=client(), now=NOW)
    p = piece(session)
    assert p.status == WAITING and seen["sessions"] == 0 and "less than one reel" in (p.detail or "").lower()
    assert any("waits" in line for line in lines)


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


def test_images_keep_their_templates_when_the_agent_is_on(brag, session):
    services, seen = brag
    seed_pick(session, fmt="image")
    process_picks(services, client=client(script=fc.script_writes(fc.pain_script())), now=NOW)
    p = piece(session)
    assert p.status == SCRIPTED and p.template != BRAG and seen["sessions"] == 0


def test_brag_settings():
    with pytest.raises(SettingsError, match="BRAG_ENABLED=1 needs CONTENT_ENABLED=1"):
        Settings.from_env({"BRAG_ENABLED": "1"})
    with pytest.raises(SettingsError, match="BRAG_REEL_MAX_USD"):
        Settings.from_env({"BRAG_REEL_MAX_USD": "50"})
    assert Settings.from_env({}).brag_reel_max_usd == Decimal("3") and not Settings.from_env({}).brag_enabled


def test_the_server_refuses_to_start_the_agent_without_its_pieces(monkeypatch, capsys):
    from engine.__main__ import main
    monkeypatch.setattr(brag_agent, "skill_sources", lambda: {})  # a server image without the skills
    assert "the brag skill" in brag_agent.missing_pieces()
    monkeypatch.setenv("BRAG_ENABLED", "1")
    monkeypatch.setenv("CONTENT_ENABLED", "1")
    assert main(["check-settings"]) == 1
    assert "BRAG_ENABLED=1 but the server lacks" in capsys.readouterr().err
