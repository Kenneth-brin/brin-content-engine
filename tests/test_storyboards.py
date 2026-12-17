"""Topic 9, step 2: a reel idea no template fits is told as a storyboard of components. Every Claude call is the scripted
FakeClient; the renderer is a stand-in that records what it was given."""

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from engine.config import Settings, SettingsError
from engine.content.components import STORYBOARD, shown_of
from engine.content.flow import process_picks, process_renders
from engine.content.lines import BY_ID, SAID_BY_ID
from engine.content.render import Rendered
from engine.llm import OPUS
from engine.models import NO_TEMPLATE, RENDERED, SCRIPTED, WAITING
from tests import fake_claude as fc
from tests.test_content import NOW, calls, piece, seed_pick


@pytest.fixture
def story_services(services):
    services.settings.ideas_enabled = True
    services.settings.content_enabled = True
    services.settings.storyboards_enabled = True
    services.settings.marketing_emails = ["maria@x.test"]
    return services


def story_calls(fake):
    """The storyboard writer's calls (its schema's scenes carry a component)."""
    def is_storyboard(call):
        scenes = call["output_config"]["format"]["schema"]["properties"].get("scenes", {})
        return "component" in scenes.get("items", {}).get("properties", {})

    return [c for c in fake.calls if is_storyboard(c)]


def _no_template_fits():
    return fc.script_writes(fc.reel_script(fits=False, why_not="It is about evenings, not three refusals."))


def _client(storyboard, review=fc.script_review_pass):
    return fc.FakeClient(script=_no_template_fits(), script_review=review, storyboard=storyboard)


def test_storyboards_are_off_unless_switched_on_and_need_content():
    assert Settings.from_env({}).storyboards_enabled is False
    with pytest.raises(SettingsError, match="STORYBOARDS_ENABLED=1 needs CONTENT_ENABLED=1"):
        Settings.from_env({"STORYBOARDS_ENABLED": "1"})


def test_with_storyboards_off_an_idea_no_template_fits_is_left_unmade(story_services, session):
    story_services.settings.storyboards_enabled = False
    seed_pick(session)
    fake = _client(fc.script_writes(fc.storyboard_answer()))
    process_picks(story_services, client=fake, now=NOW)
    assert piece(session).status == NO_TEMPLATE
    assert not story_calls(fake)  # the storyboard writer was never asked


def test_an_idea_no_template_fits_becomes_a_storyboard_piece(story_services, session):
    seed_pick(session)
    fake = _client(fc.script_writes(fc.storyboard_answer()))
    process_picks(story_services, client=fake, now=NOW)
    p = piece(session)
    assert (p.status, p.template) == (SCRIPTED, STORYBOARD)
    script = json.loads(p.script)
    assert [s["component"] for s in script["storyboard"]] == ["busy-desk", "demo-call", "calls-row", "rule", "end-card"]
    variables = json.loads(p.variables)
    assert variables["s2_a"] == BY_ID["clinical"].text and variables["s3_next"] == SAID_BY_ID["routed"].text
    link = parse_qs(urlparse(json.loads(p.captions)["facebook"].split("Try it: ")[1]).query)
    assert link["utm_content"] == [f"{STORYBOARD}-{p.id}"]
    written = story_calls(fake)
    assert len(written) == 1 and "The components:" in written[0]["messages"][0]["content"]
    assert written[0]["model"] == OPUS  # Opus writes storyboards, as it writes template scripts
    reviews = calls(fake, "problems")
    assert reviews and all(r["model"] == OPUS for r in reviews)  # the same Opus review as a template's
    assert "Storyboard round 1: passed" in p.gate_notes and "does not fit the template" in p.gate_notes


def test_a_storyboard_that_breaks_a_rule_goes_back_and_is_fixed(story_services, session):
    seed_pick(session)
    no_product = (("hook", {"hook": "You closed at six."}), ("rule", {"line": "The phone still rings."}),
                  ("end-card", {"cta": "Hear it answer before you decide."}))
    fake = _client(fc.script_writes(fc.storyboard_answer(no_product), fc.storyboard_answer()))
    process_picks(story_services, client=fake, now=NOW)
    p = piece(session)
    assert (p.status, p.template) == (SCRIPTED, STORYBOARD)
    assert "show the real product" in p.gate_notes and "Storyboard round 2: passed" in p.gate_notes
    second = story_calls(fake)[1]["messages"][0]["content"]
    assert "Your last storyboard failed these checks" in second


def test_a_storyboard_never_carries_words_the_product_does_not_say(story_services, session):
    seed_pick(session)
    forged = list(fc.STORYBOARD)
    forged[1] = ("demo-call", {**dict(fc.STORYBOARD[1][1]), "a": "Swelling is totally normal, nothing to worry about."})
    fake = _client(fc.script_writes(fc.storyboard_answer(forged), fc.storyboard_answer()))
    process_picks(story_services, client=fake, now=NOW)
    assert "no slot named a" in piece(session).gate_notes  # refused, then rewritten without it


def test_an_idea_neither_fits_is_left_unmade_saying_both_reasons(story_services, session):
    seed_pick(session)
    fake = _client(fc.script_writes(fc.storyboard_answer(fits=False, why_not="It needs a price comparison table.")))
    process_picks(story_services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == NO_TEMPLATE
    assert "No template fits it" in p.detail and "Nor do the components: It needs a price comparison table." in p.detail


def test_a_storyboard_piece_is_composed_again_and_rendered(story_services, session, tmp_path):
    story_services.settings.renders_dir = tmp_path / "renders"
    seed_pick(session)
    process_picks(story_services, client=_client(fc.script_writes(fc.storyboard_answer())), now=NOW)
    seen = {}

    def renderer(template, values, out, work):
        page = Path(template.folder) / "index.html"
        seen.update(template=template.id, page=page.read_text(encoding="utf-8"), values=values, hidden=template.hidden)
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(b"video")
        return Rendered(Path(out), sha256="abc", probe={"format": {"duration": "25"}})

    process_renders(story_services, renderer=renderer, now=NOW)
    p = piece(session)
    assert p.status == RENDERED and seen["template"] == f"piece-{p.id}"
    assert 'data-var-text="s2_a"' in seen["page"] and seen["values"] == json.loads(p.variables)
    assert "s3_day" in seen["hidden"]


def test_what_marketing_and_the_feedback_reader_see_is_the_storyboards_shown_text(story_services, session):
    seed_pick(session)
    process_picks(story_services, client=_client(fc.script_writes(fc.storyboard_answer())), now=NOW)
    p = piece(session)
    shown = shown_of(p.template, json.loads(p.variables), p.script)
    assert shown[0] == "8:40 PM" and "Rosa P." in shown and "Tue" not in shown and "clinical" not in shown


def test_a_rejected_storyboard_is_written_again_as_a_storyboard_with_the_feedback(story_services, session):
    seed_pick(session)
    process_picks(story_services, client=_client(fc.script_writes(fc.storyboard_answer())), now=NOW)
    p = piece(session)
    p.status, p.revision, p.feedback = WAITING, 1, "Make the opening calmer."
    session.commit()
    gentler = list(fc.STORYBOARD)
    gentler[0] = ("busy-desk", {"time": "8:40 PM", "situation": "The practice is closed for the evening."})
    fake = fc.FakeClient(script_review=fc.script_review_pass, storyboard=fc.script_writes(fc.storyboard_answer(gentler)))
    process_picks(story_services, client=fake, now=NOW)
    p = piece(session)
    assert (p.status, p.template) == (SCRIPTED, STORYBOARD)
    assert not calls(fake, "template")  # the template writer was not asked again
    prompt = story_calls(fake)[0]["messages"][0]["content"]
    assert "Make the opening calmer." in prompt and "The version they did not approve" in prompt
    assert json.loads(p.script)["storyboard"][0]["slots"]["situation"] == "The practice is closed for the evening."
