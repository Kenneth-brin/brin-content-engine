"""Phase 3: the structured script for the day's picked idea. Every Claude call is the scripted FakeClient."""

import ast
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import func, select

from engine import costs, state
from engine.config import Settings, SettingsError
from engine.content import captions as cap
from engine.content.flow import STUCK_AFTER, process_picks
from engine.content.lines import BY_ID, LINES, SAID, TRIGGERS, gate_of, question_problem
from engine.content.script import ReelScript, script_problems
from engine.content.templates import THREE_THINGS, read_slots
from engine.compliance import EM_DASH, check_text
from engine.models import (
    FAILED, NO_TEMPLATE, PICKED, SCRIPTED, SCRIPTING, SENT, WAITING, DayPick, Idea, IdeaBatch, Notice, Piece,
    UsageEntry,
)
from tests import fake_claude as fc

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = ROOT.parent / "brinfd" / "Brin-Front-Desk" / "backend" / "brin_front_desk"
TODAY = date(2026, 12, 15)  # a Tuesday
NOW = datetime(2026, 12, 15, 21, 10, tzinfo=timezone.utc)  # 15:10 Central, after the cutoff
MARKETING = ["maria@x.test"]


@pytest.fixture
def content_services(services):
    services.settings.ideas_enabled = True
    services.settings.content_enabled = True
    services.settings.marketing_emails = list(MARKETING)
    return services


def seed_pick(session, fmt="reel", day=TODAY, title="The 9 PM caller"):
    batch = IdeaBatch(run_date=day, slot=0, kind="morning", status=SENT)
    session.add(batch)
    session.flush()
    idea = Idea(batch_id=batch.id, rank=1, title=title, format=fmt, stream="PP-02", hook="Is Botox safe while I'm pregnant?",
                angle="A caller tries three times. The line will not budge.", cta="Try the live demo.", label="evergreen",
                evidence_summary="", sources="[]", status=PICKED)
    session.add(idea)
    session.flush()
    session.add(DayPick(run_date=day, idea_id=idea.id, picked_by="maria@x.test"))
    session.commit()
    return idea.id


def client(script=None, review=None):
    return fc.FakeClient(script=script or fc.script_writes(fc.reel_script()), script_review=review or fc.script_review_pass)


def calls(fake, key):
    return [c for c in fake.calls if key in c["output_config"]["format"]["schema"]["properties"]]


def piece(session):
    session.expire_all()
    return session.scalar(select(Piece))


# ---------------------------------------------------------------- the template and the product's words


def test_slots_and_limits_come_from_the_composition_itself():
    slots = THREE_THINGS.slots
    assert list(slots) == ["time", "q1", "a1", "tag1", "rule1", "q2", "a2", "tag2", "rule2", "q3", "a3", "tag3", "rule3",
                           "closing", "cta", "url"]
    assert {k: s.max_length for k, s in slots.items() if k in ("time", "q1", "a1", "rule1", "closing", "cta", "url")} == {
        "time": 8, "q1": 60, "a1": 140, "rule1": 32, "closing": 48, "cta": 40, "url": 32}


def test_a_composition_without_limits_is_refused(tmp_path):
    from engine.content.templates import TemplateError

    page = tmp_path / "index.html"
    page.write_text("""<html data-composition-variables='[{"id":"q1","type":"string"}]'></html>""", encoding="utf-8")
    with pytest.raises(TemplateError, match="maxLength"):
        read_slots(page)


def test_the_template_shows_the_product_lines_and_they_pass_the_rules():
    slots = THREE_THINGS.slots
    # v3: the med spa clinical refusal, the ruled-out topic refusal and the demo's own emergency script
    assert [slots[a].default for a in ("a1", "a2", "a3")] == [BY_ID[i].text for i in ("clinical", "ruled-out", "emergency")]
    for n, line_id in enumerate(("clinical", "ruled-out", "emergency"), start=1):
        assert question_problem(slots[f"q{n}"].default, BY_ID[line_id]) is None  # each default question trips its line
    for line in LINES:
        assert len(line.text) <= slots["a1"].max_length and len(line.tag) <= slots["tag1"].max_length, line.id
        assert check_text(line.text) == [], line.id


def test_only_lines_the_demo_says_word_for_word_are_offered():
    """Replies the voice model words for itself (prices, hours, identity, the varying unknown line) are left out."""
    assert {li.id for li in LINES} == {"clinical", "ruled-out", "emergency"}
    assert {li.gate for li in LINES} == {"clinical", "prohibited", "emergency"}


def test_a_question_must_trip_its_lines_gate_and_no_earlier_one():
    assert gate_of("Is Botox safe while I’m pregnant?") == "clinical"
    assert gate_of("Can I get a discount on lip filler?") == "prohibited"
    assert gate_of("My lip went white after filler. Is that normal?") == "emergency"  # emergency is checked first
    assert gate_of("What do lips cost?") is None
    assert "would not make the line say" in question_problem("What do lips cost?", BY_ID["ruled-out"])
    assert "trips the emergency refusal first" in question_problem("Can I get a double discount?", BY_ID["ruled-out"])
    assert "trips the unsure refusal first" in question_problem("The bruising is not normal, is it?", BY_ID["clinical"])
    assert gate_of("I painted my nails") == "clinical"  # conservative: a trigger at the start of a word counts


def _strings(node) -> list[str]:
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _named(file: str, *names: str) -> list[str]:
    tree = ast.parse((PRODUCT / file).read_text(encoding="utf-8"))
    found = []
    for node in tree.body:
        target = node.targets[0] if isinstance(node, ast.Assign) else node.target if isinstance(node, ast.AnnAssign) else None
        if isinstance(target, ast.Name) and target.id in names:
            found += _strings(node.value)
    return found


needs_product = pytest.mark.skipif(not PRODUCT.exists(), reason="the product repo (../brinfd) is not next to this one")


@needs_product
@pytest.mark.parametrize("line", LINES, ids=[li.id for li in LINES])
def test_every_line_is_the_products_own_words(line):
    """The reel may shorten a line to its opening sentences; it may never reword one."""
    file = line.source.split()[0]
    spoken = [s for s in _strings(ast.parse((PRODUCT / file).read_text(encoding="utf-8")))
              if s == line.text or (s.startswith(line.text + " ") and line.text.endswith("."))]
    assert spoken, f"{line.id}: not found word for word in {file}"


@needs_product
@pytest.mark.parametrize("said", SAID, ids=[s.id for s in SAID])
def test_every_fixed_sentence_is_the_products_own_words(said):
    file, name = said.source.split()
    if not file.endswith(".py"):  # a page: the words as the page has them, however its lines are broken
        page = " ".join((PRODUCT / file).read_text(encoding="utf-8").split())
        assert said.text in page, f"{said.id}: not word for word in {file}"
        return
    found = _named(file, name) or _strings(ast.parse((PRODUCT / file).read_text(encoding="utf-8")))  # a constant, or
    assert any(s == said.text or s.startswith(said.text + " ") for s in found), \
        f"{said.id}: not word for word in {file} ({name})"  # a string inside a function, or its opening sentence


@needs_product
def test_every_lines_calls_list_labels_are_the_products_own():
    labels = _named("models.py", "TICKET_KINDS", "OUTCOMES")
    for line in LINES:
        assert line.kind in labels and line.outcome in labels, line.id


@needs_product
def test_every_trigger_is_in_the_products_vocabulary():
    core, spa = "policy/core.py", "policy/profiles/med_spa.py"
    vocabulary = {
        "emergency": _named(core, "EMERGENCY_PHRASES", "EMERGENCY_TERMS") + _named(spa, "EMERGENCY_PHRASES", "EMERGENCY_TERMS"),
        "unsure": _named(core, "UNSURE_ALARM_PHRASES"),
        "clinical": _named(core, "CLINICAL_PHRASES", "CLINICAL_TERMS") + _named(spa, "CLINICAL_PHRASES", "CLINICAL_TERMS"),
        "prohibited": _named(spa, "TOPICS"),
    }
    for gate, triggers in TRIGGERS.items():
        missing = [t for t in triggers if t not in vocabulary[gate]]
        assert not missing, f"{gate}: not in the product's vocabulary: {missing}"


@needs_product
def test_the_demo_still_rules_out_every_topic_and_speaks_its_own_emergency_script():
    seed = (PRODUCT / "seed.py").read_text(encoding="utf-8")
    assert "PROHIBITED_TOPIC_CHOICES = [\n    rule.label for rule in policy.topic_catalogue()\n]" in seed
    assert BY_ID["emergency"].text in _strings(ast.parse(seed))


# ---------------------------------------------------------------- captions


def test_each_post_gets_its_own_tracked_link():
    link = cap.utm_link("facebook", TODAY, "PP-02", "three-things", 7)
    assert link.startswith("https://brinfrontdesk.com/demo?")
    assert parse_qs(urlparse(link).query) == {"utm_source": ["facebook"], "utm_medium": ["social"],
                                              "utm_campaign": ["2026-12-15-pp-02"], "utm_content": ["three-things-7"]}


def test_lines_the_poster_would_read_as_settings_are_caught():
    caption = "Caption: hello\n  time: 9 AM\nCaptions: close\nPlatform: x\nBrin: fine\nThe caller asks: fine too"
    assert cap.poster_key_lines(caption) == ["Caption: hello", "time: 9 AM", "Captions: close", "Platform: x"]


def test_lines_are_split_where_the_poster_splits_them():
    """The poster splits only on \\r\\n, \\r and \\n, so "caption" + a line separator + ": x" is one setting line."""
    assert cap.poster_key_lines("The call.\rcaption : what the poster reads as a setting") == [
        "caption : what the poster reads as a setting"]


def test_a_caption_may_quote_only_what_is_shown():
    shown = ["Is Botox safe while I'm pregnant?", BY_ID["clinical"].text]
    told = f'The caller asks, “Is Botox safe while I’m pregnant?” The line answers, "{BY_ID["clinical"].text}"'
    assert cap.invented_quotes(told, shown) == []
    added = told + ' Then the line said, "Most clients are fine after the first trimester."'
    assert cap.invented_quotes(added, shown) == ["Most clients are fine after the first trimester."]
    final = {"facebook": added, "instagram": told, "linkedin": told}
    assert any("Facebook caption quotes words not shown on screen" in p for p in cap.final_problems(final, shown))


def test_shown_text_is_found_whatever_the_quotes_and_spacing():
    caption = "At 9:12 PM the caller asks, \u201cIs Botox safe while I\u2019m pregnant?\u201d  No medical\nadvice"
    assert cap.missing_shown_text(caption, ["9:12 PM", "Is Botox safe while I'm pregnant?", "No medical advice.",
                                            "Only prices you approved."]) == ["Only prices you approved."]


def test_caption_drafts_need_one_link_and_instagram_none():
    good = fc.reel_script()["captions"]
    assert cap.draft_problems(good) == []
    bad = dict(good, facebook=good["facebook"] + " {link}", linkedin=good["linkedin"].replace("{link}", ""),
               instagram=good["instagram"].replace("link in bio", "tap") + " https://brinfrontdesk.com")
    problems = " ".join(cap.draft_problems(bad))
    assert "facebook caption must contain {link} exactly once (it has 2)" in problems
    assert "linkedin caption must contain {link} exactly once (it has 0)" in problems
    assert "must not carry a link" in problems and 'must say "link in bio"' in problems


def test_the_products_real_answers_may_be_quoted_even_when_not_shown():
    shown = ["No medical advice."]
    real = [BY_ID["clinical"].text]
    told = f'No medical advice. The line answers, "{BY_ID["clinical"].text}"'
    final = {"facebook": told, "instagram": told, "linkedin": told}
    assert not any("quotes words" in p for p in cap.final_problems(final, shown, real))
    assert any("quotes words" in p for p in cap.final_problems(final, shown))  # not its line: not quotable
    invented = told + ' It added, "Most clients are fine."'
    assert any("Most clients are fine." in p for p in cap.final_problems(dict(final, facebook=invented), shown, real))


def test_facebook_and_linkedin_carry_no_link_but_the_tracked_one():
    good = fc.reel_script()["captions"]
    for extra in (" or https://example.com/offer", " or www.example.com", " or brinfrontdesk.com/demo"):
        problems = cap.draft_problems(dict(good, linkedin=good["linkedin"] + extra))
        assert problems == ["The linkedin caption may carry no web address but {link}: every visit must be tracked."], extra
    assert cap.draft_problems(dict(good, instagram=good["instagram"] + " www.example.com")) == [
        "The instagram caption must not carry a link: Instagram links are not clickable."]


def test_captions_are_held_to_the_brand_rules_too():
    """A caption can break a rule the screen does not: hashtags and extra sentences are checked as well."""
    shown = ["Hello."]
    captions = {"facebook": "Hello. Every caller gets booked.", "instagram": "Hello. #MedSpaAI", "linkedin": "Hello."}
    problems = cap.final_problems(captions, shown)
    assert any(p.startswith("Facebook caption: Never \"booked\"") for p in problems)
    assert any(p.startswith('Instagram caption: Never "AI"') for p in problems)
    assert not any(p.startswith("Linkedin") for p in problems)


def test_finished_captions_keep_the_posters_limits():
    shown = ["Hello."]
    captions = {"facebook": "Hello.", "instagram": "Hello. " + " ".join(f"#t{n}" for n in range(31)), "linkedin": "Hello." * 600}
    problems = " ".join(cap.final_problems(captions, shown))
    assert "more than 30 hashtags" in problems and "Linkedin caption is 3600 characters; the most is 3000" in problems
    assert "Facebook" not in problems


# ---------------------------------------------------------------- what code checks before any review


def _problems(**changes):
    return script_problems(ReelScript.from_answer(fc.reel_script(**changes)), THREE_THINGS)


def test_a_good_script_has_no_problems():
    assert _problems() == []


def test_the_script_cannot_write_the_products_answers():
    answer = fc.reel_script()
    answer["scenes"][0]["answer"] = "Botox is perfectly safe in pregnancy."  # an extra field is ignored
    values = ReelScript.from_answer(answer).variables()
    assert [values["a1"], values["a2"], values["a3"]] == [BY_ID[i].text for i in ("clinical", "ruled-out", "emergency")]
    assert values["tag1"] == "Passed to your team" and values["tag2"] == "" and values["url"] == "brinfrontdesk.com/demo"


def test_a_question_that_would_not_get_that_answer_goes_back():
    """The demo only says a line when the caller's words trip its gate: any other pairing misquotes the product."""
    wrong = (fc.SCENES[0], ("What do lips cost?", "ruled-out", "No deals you never approved."), fc.SCENES[2])
    assert any('"What do lips cost?" would not make the line say the ruled-out answer' in p for p in _problems(scenes=wrong))
    earlier = (("Is it safe? My lip went white.", "clinical", "No medical advice."), fc.SCENES[1], fc.SCENES[2])
    assert any("trips the emergency refusal first" in p for p in _problems(scenes=earlier))


def test_scene_count_lines_and_time_are_checked():
    two = fc.SCENES[:2]
    assert any("exactly 3 scenes" in p for p in _problems(scenes=two))
    same = (fc.SCENES[0], fc.SCENES[0], fc.SCENES[2])
    assert any("different line" in p for p in _problems(scenes=same))
    made_up = (fc.SCENES[0], fc.SCENES[1], ("Q?", "invented", "Rule."))
    assert any("Unknown line ids: invented" in p for p in _problems(scenes=made_up))
    assert any('like "9:12 PM"' in p for p in _problems(time="21:12"))


def test_slot_limits_and_the_rules_apply_to_every_word_shown():
    long_rule = (fc.SCENES[0], fc.SCENES[1], (fc.SCENES[2][0], "emergency", "It always sends emergencies to 911."))
    assert any("(rule3) is 35 characters; the most is 32" in p for p in _problems(scenes=long_rule))
    assert any("No em dashes" in p for p in _problems(closing=f"Three things {EM_DASH} whoever asks."))
    assert any('Never "AI"' in p for p in _problems(cta="Hear the AI answer."))
    assert any("(closing) is empty" in p for p in _problems(closing=""))


# ---------------------------------------------------------------- the worker step, end to end


def test_the_picked_idea_becomes_an_approved_script(content_services, session):
    idea_id = seed_pick(session)
    fake = client()
    lines = process_picks(content_services, client=fake, now=NOW)
    assert lines == ['Piece 1: script for "The 9 PM caller" passed the compliance gate.']
    p = piece(session)
    assert (p.idea_id, p.status, p.template, p.format, p.run_date) == (idea_id, SCRIPTED, "three-things", "reel", TODAY)
    variables, captions = json.loads(p.variables), json.loads(p.captions)
    assert variables["q1"] == "Is Botox safe while I'm pregnant?" and variables["a2"] == BY_ID["ruled-out"].text
    assert cap.utm_link("facebook", TODAY, "PP-02", "three-things", p.id) in captions["facebook"]
    assert cap.utm_link("linkedin", TODAY, "PP-02", "three-things", p.id) in captions["linkedin"]
    assert "{link}" not in json.dumps(captions) and "link in bio" in captions["instagram"]
    assert "{link}" in json.loads(p.script)["captions"]["facebook"]  # what the writer wrote is kept as written
    assert p.gate_notes == "Round 1: passed (template three-things)."
    assert len(calls(fake, "scenes")) == 1 and len(calls(fake, "problems")) == 1
    review_prompt = calls(fake, "problems")[0]["messages"][0]["content"]
    assert BY_ID["clinical"].text in review_prompt and "utm_source=linkedin" in review_prompt  # it sees the finished post
    steps = set(session.scalars(select(UsageEntry.step)))
    assert steps == {"content.script", "content.review"}


def test_a_piece_is_made_once(content_services, session):
    seed_pick(session)
    process_picks(content_services, client=client(), now=NOW)
    again = client()
    assert process_picks(content_services, client=again, now=NOW + timedelta(minutes=5)) == [] and again.calls == []
    assert session.scalar(select(func.count()).select_from(Piece)) == 1


def test_only_todays_pick_is_made(content_services, session):
    seed_pick(session, day=TODAY - timedelta(days=1))
    fake = client()
    assert process_picks(content_services, client=fake, now=NOW) == [] and fake.calls == []


def test_a_failed_check_is_rewritten_with_the_problems(content_services, session):
    seed_pick(session)
    first = fc.reel_script(closing=f"Three things {EM_DASH} whoever asks.")
    fake = client(script=fc.script_writes(first, fc.reel_script()))
    process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == SCRIPTED
    writes = calls(fake, "scenes")
    assert len(writes) == 2 and len(calls(fake, "problems")) == 1  # the review only saw the clean script
    retry = writes[1]["messages"][0]["content"]
    assert "No em dashes" in retry and "Last script:" in retry and "whoever asks" in retry
    assert writes[0]["output_config"]["effort"] == "high" and writes[1]["output_config"]["effort"] == "medium"
    assert p.gate_notes.startswith("Round 1: Closing line (closing): No em dashes")
    assert p.gate_notes.endswith("Round 2: passed (template three-things).")


def test_an_image_caption_missing_its_text_goes_back(content_services, session):
    # The brand rule: images never carry text that is not also said in copy.
    seed_pick(session, fmt="image")
    thin = fc.pain_script(facebook="Every missed call, answered. Try it: {link}")
    fake = client(script=fc.script_writes(thin, fc.pain_script()))
    process_picks(content_services, client=fake, now=NOW)
    retry = calls(fake, "scenes")[1]["messages"][0]["content"]
    assert "The Facebook caption must repeat every text shown on screen" in retry and fc.PAIN in retry
    assert piece(session).status == SCRIPTED


def test_a_reel_caption_tells_it_in_its_own_words(content_services, session):
    # Kenneth, 17 Dec 2026: captions promote lightly ("this is us, and how it helps you"), in step with the video,
    # rather than read the screen back.
    seed_pick(session)
    short = fc.reel_script(facebook="Your phone at 9 PM, handled the way you approved. Try it: {link}")
    fake = client(script=fc.script_writes(short))
    process_picks(content_services, client=fake, now=NOW)
    assert piece(session).status == SCRIPTED and len(calls(fake, "scenes")) == 1


def test_the_writer_is_told_to_introduce_us_not_disclaim():
    from engine.content.script import WRITE_SYSTEM
    said = " ".join(WRITE_SYSTEM.split())  # the prompt wraps its lines
    assert "this is us, and this is how it helps you" in said and "never salesy" in said
    assert 'Never open with "Did you know"' in said and "Never write a disclaimer" in said
    assert "A reel's caption does not repeat what is on screen" in said


def test_three_failed_reviews_make_nothing_and_say_so(content_services, session):
    seed_pick(session)
    fake = client(review=fc.script_review_fail())
    lines = process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == FAILED and p.variables is None and p.captions is None and p.script is not None
    assert lines == ["Piece 1: Failed the compliance gate 3 times."]
    assert len(calls(fake, "scenes")) == 3 and len(calls(fake, "problems")) == 3
    sent = content_services.mailer.sent[-1]
    assert sorted(sent.to) == sorted(["ops@example.test", "founder@example.test", "maria@x.test"])
    assert "could not be made" in sent.subject and "real person's quote" in sent.text


def test_a_review_without_a_verdict_is_not_a_pass(content_services, session):
    seed_pick(session)
    process_picks(content_services, client=client(review=lambda kwargs: fc.answer({"problems": []})), now=NOW)
    p = piece(session)
    assert p.status == FAILED and "The reviewer failed it without a reason." in p.gate_notes


def test_a_review_that_passes_but_lists_a_problem_is_not_a_pass(content_services, session):
    seed_pick(session)
    review = lambda kwargs: fc.answer({"passes": True, "problems": ["The caption implies HIPAA cover."]})  # noqa: E731
    process_picks(content_services, client=client(review=review), now=NOW)
    p = piece(session)
    assert p.status == FAILED and "HIPAA cover" in p.gate_notes


def test_two_workers_making_the_same_piece_make_it_once(content_services, session):
    from engine.content.flow import _make

    idea_id = seed_pick(session)
    session.add(Piece(idea_id=idea_id, run_date=TODAY, format="reel", status=SCRIPTING, created_at=NOW, updated_at=NOW))
    session.commit()
    late = client()
    assert _make(content_services, late, piece(session).id, NOW) is None and late.calls == []  # the other got there first
    assert session.scalar(select(func.count()).select_from(Piece)) == 1


def test_an_idea_the_template_cannot_tell_is_not_forced_into_it(content_services, session):
    seed_pick(session)
    fake = client(script=fc.script_writes(fc.reel_script(fits=False, why_not="It is about pricing pages, not calls.")))
    process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == NO_TEMPLATE and "pricing pages" in p.detail and len(fake.calls) == 1
    from engine.content.templates import REEL_TEMPLATES

    names = ", ".join(t.id for t in REEL_TEMPLATES)
    assert names.startswith("three-things, ") and p.detail.startswith(f"It does not fit the reel templates ({names}):")
    assert "needs a template we do not have yet" in content_services.mailer.sent[-1].subject


def test_giving_up_while_fixing_a_script_is_a_failure_not_a_missing_template(content_services, session):
    seed_pick(session)
    broken = fc.reel_script(closing=f"Three things {EM_DASH} whoever asks.")
    fake = client(script=fc.script_writes(broken, fc.reel_script(fits=False, why_not="Cannot fix it.")))
    process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == FAILED and p.detail == "The writer gave up while fixing the script: Cannot fix it."
    assert "could not be made" in content_services.mailer.sent[-1].subject


def test_an_image_idea_is_made_as_the_image_the_writer_chooses(content_services, session):
    seed_pick(session, fmt="image")
    one_call = fc.reel_script(scenes=fc.SCENES[:1], template="chat-card")
    fake = client(script=fc.script_writes(one_call))
    process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert (p.status, p.template, p.format) == (SCRIPTED, "chat-card", "image")
    assert set(json.loads(p.variables)) == {"time", "q1", "a1", "tag1", "rule1", "cta", "url"}  # only its own slots
    first = calls(fake, "scenes")[0]
    from engine.content.templates import IMAGE_TEMPLATES

    offered = first["output_config"]["format"]["schema"]["properties"]["template"]["enum"]
    assert offered == [t.id for t in IMAGE_TEMPLATES] and offered[:4] == [
        "chat-card", "three-things-card", "pain-point-card", "monday-morning"]
    prompt = first["messages"][0]["content"]
    assert "Choose the template below that tells this idea best" in prompt
    for name in offered:
        assert f'Template "{name}" (image)' in prompt


def test_the_writer_can_choose_the_three_things_card(content_services, session):
    seed_pick(session, fmt="image")
    fake = client(script=fc.script_writes(fc.reel_script(template="three-things-card")))
    process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert (p.status, p.template) == (SCRIPTED, "three-things-card")
    assert set(json.loads(p.variables)) == {"closing", "rule1", "q1", "rule2", "q2", "rule3", "q3", "cta", "url"}
    assert "utm_content=three-things-card-1" in json.loads(p.captions)["facebook"]  # its own link names it
    assert p.gate_notes == "Round 1: passed (template three-things-card)."


def test_a_caption_may_not_quote_a_line_its_post_does_not_use(content_services, session):
    seed_pick(session, fmt="image")
    one_call = fc.reel_script(scenes=fc.SCENES[:1], template="chat-card")
    stray = BY_ID["emergency"].text  # a real line, but not this post's
    for platform in ("facebook", "instagram", "linkedin"):
        one_call["captions"][platform] += f' It also says, "{stray}"'
    fake = client(script=fc.script_writes(one_call, fc.reel_script(scenes=fc.SCENES[:1], template="chat-card")))
    process_picks(content_services, client=fake, now=NOW)
    retry = calls(fake, "scenes")[1]["messages"][0]["content"]
    assert "quotes words not shown on screen" in retry and stray in retry


def test_a_new_image_version_keeps_its_image_template(content_services, session):
    idea_id = seed_pick(session, fmt="image")
    rejected = fc.reel_script(scenes=fc.SCENES[:1], template="chat-card")
    session.add(Piece(idea_id=idea_id, run_date=TODAY, format="image", template="chat-card", status=WAITING, revision=1,
                      feedback="Gentler, please.", script=json.dumps(rejected), created_at=NOW, updated_at=NOW))
    session.commit()
    fake = client(script=fc.script_writes(rejected))
    process_picks(content_services, client=fake, now=NOW)
    first = calls(fake, "scenes")[0]
    assert first["output_config"]["format"]["schema"]["properties"]["template"]["enum"] == ["chat-card"]
    assert piece(session).template == "chat-card"


def test_a_pain_point_idea_can_be_made_as_a_pain_point_card(content_services, session):
    seed_pick(session, fmt="image")  # its stream is PP-02
    fake = client(script=fc.script_writes(fc.pain_script()))
    process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert (p.status, p.template) == (SCRIPTED, "pain-point-card")
    assert json.loads(p.variables) == {"pain": fc.PAIN, "detail": fc.DETAIL, "fix": fc.FIX,
                                       "cta": "Hear it answer before you decide.", "url": "brinfrontdesk.com/demo"}
    write = calls(fake, "scenes")[0]
    prompt = write["messages"][0]["content"]
    assert "The pain point (PP-02), from the knowledge base:" in prompt and "How the product solves it" in prompt
    assert "Features (what the product does):" in prompt and "Proof Points:" in prompt  # the only claims allowed
    assert {"pain", "detail", "fix"} <= set(write["output_config"]["format"]["schema"]["required"])
    review = calls(fake, "problems")[0]["messages"][0]["content"]
    assert "Features (what the product does):" in review and fc.FIX in review  # the reviewer checks claims against them


def test_a_card_without_calls_needs_no_call_time_but_every_statement():
    from engine.content.templates import PAIN_POINT_CARD

    script = ReelScript.from_answer(fc.pain_script())
    assert script_problems(script, PAIN_POINT_CARD) == []  # no time, no scenes: none shown
    empty = ReelScript.from_answer(fc.pain_script(fix=""))
    assert any("(fix) is empty" in p for p in script_problems(empty, PAIN_POINT_CARD))
    with_calls = ReelScript.from_answer({**fc.pain_script(), "scenes": fc.reel_script()["scenes"]})
    assert any("exactly 0 scenes" in p for p in script_problems(with_calls, PAIN_POINT_CARD))
    claim = ReelScript.from_answer(fc.pain_script(fix="It books every appointment for you."))
    assert any("book or confirm appointments" in p for p in script_problems(claim, PAIN_POINT_CARD))


def test_the_statements_are_only_asked_for_when_a_template_shows_them():
    from engine.content.script import write_schema
    from engine.content.templates import CHAT_CARD, PAIN_POINT_CARD, THREE_THINGS

    reel = write_schema([THREE_THINGS])
    assert not {"pain", "detail", "fix"} & set(reel["properties"]) and "closing" in reel["properties"]
    both = write_schema([CHAT_CARD, PAIN_POINT_CARD])
    assert {"pain", "detail", "fix"} <= set(both["required"]) and "closing" not in both["properties"]


# ---------------------------------------------------------------- a template's own fields, choices, fixed and hidden slots


def _own_fields_template(tmp_path):
    """A template with its own fields: a hook, a choice of scene (steers a photo, never shown), and the product's own
    opening line, filled by code."""
    from engine.content.templates import Template

    variables = [
        {"id": "scene", "type": "string", "label": "Scene", "default": "closed-evening", "maxLength": 20},
        {"id": "hook", "type": "string", "label": "Hook", "default": "Your desk is with a client.", "maxLength": 48},
        {"id": "opening", "type": "string", "label": "The opening line", "default": "", "maxLength": 80},
        {"id": "cta", "type": "string", "label": "Call to action", "default": "Hear it answer.", "maxLength": 40},
        {"id": "url", "type": "string", "label": "Link", "default": "brinfrontdesk.com/demo", "maxLength": 32},
    ]
    folder = tmp_path / "own-fields"
    folder.mkdir()
    (folder / "index.html").write_text(
        f"<html data-composition-variables='{json.dumps(variables)}'><body>"
        '<div data-composition-id="main" data-duration="20"></div></body></html>', encoding="utf-8")
    return Template(id="own-fields", format="reel", description="A test template.", folder=folder, scenes=0,
                    choices=(("scene", ("treatment-room", "closed-evening")),),
                    fixed=(("opening", "You are speaking with a virtual assistant."),), hidden=("scene",))


def _own_fields_answer(**changes):
    shown = "Your desk is with a client. You are speaking with a virtual assistant. Hear it answer."
    answer = {"template": "own-fields", "fits": True, "why_not": "", "time": "", "scenes": [], "cta": "Hear it answer.",
              "scene": "closed-evening", "hook": "Your desk is with a client.",
              "captions": {"facebook": f"{shown} {{link}}", "instagram": f"{shown} brinfrontdesk.com/demo, link in bio.",
                           "linkedin": f"{shown}\n\n{{link}}"}}
    return {**answer, **changes}


def test_a_templates_own_fields_are_written_checked_and_shown(tmp_path):
    from engine.content.script import write_prompt, write_schema

    template = _own_fields_template(tmp_path)
    assert template.fields == ["scene", "hook"]  # not the fixed opening, the call to action or the link
    schema = write_schema([template])
    assert schema["properties"]["scene"]["enum"] == ["treatment-room", "closed-evening"]
    assert {"scene", "hook"} <= set(schema["required"]) and "opening" not in schema["properties"]
    script = ReelScript.from_answer(_own_fields_answer())
    assert script_problems(script, template) == []
    variables = script.variables(template)
    assert variables["opening"] == "You are speaking with a virtual assistant."  # code's words, whatever was written
    from engine.content.script import shown_in_order
    assert shown_in_order(variables, template) == [  # the scene steers the photo: it is not text to repeat
        "Your desk is with a client.", "You are speaking with a virtual assistant.", "Hear it answer.",
        "brinfrontdesk.com/demo"]
    prompt = write_prompt(KB_FOR_PROMPTS(), _idea(), template)
    assert "exactly one of: treatment-room, closed-evening" in prompt and "filled by code with the product's own words" in prompt


def test_a_field_outside_its_choices_or_trying_to_write_the_products_words_goes_back(tmp_path):
    template = _own_fields_template(tmp_path)
    off_list = ReelScript.from_answer(_own_fields_answer(scene="a beach"))
    assert any("(scene) must be one of treatment-room, closed-evening" in p for p in script_problems(off_list, template))
    forged = ReelScript.from_answer(_own_fields_answer(opening="I am a real person at the front desk."))
    assert forged.variables(template)["opening"] == "You are speaking with a virtual assistant."
    assert script_problems(forged, template) == []


def test_own_fields_survive_being_stored_and_read_back(tmp_path):
    script = ReelScript.from_answer(_own_fields_answer())
    again = ReelScript.from_answer(json.loads(json.dumps(script.as_json())))
    assert again.statements["hook"] == "Your desk is with a client." and again.statements["scene"] == "closed-evening"
    template = _own_fields_template(tmp_path)
    assert again.variables(template) == script.variables(template)


# ---------------------------------------------------------------- "Fair question" (reels/fair-question)


def test_fair_question_asks_for_three_doubts_and_answers_and_no_calls():
    from engine.content.script import write_schema
    from engine.content.templates import FAIR_QUESTION, REEL_TEMPLATES

    assert FAIR_QUESTION in REEL_TEMPLATES and FAIR_QUESTION.scenes == 0 and FAIR_QUESTION.duration == 24.8
    assert FAIR_QUESTION.fields == ["objection1", "answer1", "objection2", "answer2", "objection3", "answer3"]
    assert {s.id: s.max_length for s in FAIR_QUESTION.slots.values()} == {
        "objection1": 56, "answer1": 90, "objection2": 56, "answer2": 90, "objection3": 56, "answer3": 90,
        "closing": 48, "cta": 40, "url": 32}
    schema = write_schema(REEL_TEMPLATES)  # a reel idea is offered both reels; each asks only for what it shows
    assert {"objection1", "answer3", "closing"} <= set(schema["required"])
    assert script_problems(ReelScript.from_answer(fc.fair_question_script()), FAIR_QUESTION) == []


def test_a_reel_idea_told_as_fair_question_is_scripted_with_it(content_services, session):
    seed_pick(session)
    fake = client(script=fc.script_writes(fc.fair_question_script()))
    process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == SCRIPTED and p.template == "fair-question"
    variables = json.loads(p.variables)
    assert variables["objection1"] == fc.DOUBTS[0][0] and variables["answer3"] == fc.DOUBTS[2][1]
    assert "a1" not in variables and variables["url"] == "brinfrontdesk.com/demo"
    first = calls(fake, "scenes")[0]["messages"][0]["content"]
    assert "Choose the template below" in first and 'Template "fair-question" (reel)' in first
    assert "never by saying how good it sounds" in first and "there is no live transfer" in first


def test_a_fair_question_answer_that_claims_too_much_goes_back():
    from engine.content.templates import FAIR_QUESTION

    doubts = (fc.DOUBTS[0], ("Will it double-book?", "It books every appointment for you."), fc.DOUBTS[2])
    problems = script_problems(ReelScript.from_answer(fc.fair_question_script(doubts=doubts)), FAIR_QUESTION)
    assert any("(answer2)" in p and "book or confirm appointments" in p for p in problems)
    long = (("x " * 40, "y"), fc.DOUBTS[1], fc.DOUBTS[2])
    assert any("(objection1) is" in p and "the most is 56" in p
               for p in script_problems(ReelScript.from_answer(fc.fair_question_script(doubts=long)), FAIR_QUESTION))


# ---------------------------------------------------------------- "The call you couldn't take" (reels/call-you-couldnt-take)


def test_the_missed_call_reel_shows_one_call_and_the_products_calls_list():
    from engine.content.lines import SAID_BY_ID
    from engine.content.script import shown_in_order, write_schema
    from engine.content.templates import CALL_YOU_COULDNT_TAKE as T
    from engine.content.templates import REEL_TEMPLATES

    assert T in REEL_TEMPLATES and T.scenes == 1 and T.duration == 26.6
    assert T.fields == ["situation", "beat", "caller_name", "day"]  # no rule: this card has none
    assert write_schema([T])["properties"]["scenes"]["items"]["properties"]["line_id"]["enum"] == ["clinical", "emergency"]
    assert write_schema(REEL_TEMPLATES)["properties"]["scenes"]["items"]["properties"]["line_id"]["enum"] == [
        li.id for li in LINES]  # offered beside three-things, which takes any line: checked per template instead
    script = ReelScript.from_answer(fc.missed_call_script())
    assert script_problems(script, T) == []
    variables = script.variables(T)
    assert (variables["kind1"], variables["outcome1"], variables["tag1"]) == (
        "Clinical question", "Passed to your team", "Passed to your team")
    assert variables["next"] == SAID_BY_ID["routed"].text and "rule1" not in variables
    assert "Thu" not in shown_in_order(variables, T)  # the weekday is chrome, not a line the captions must repeat
    emergency = ReelScript.from_answer(fc.missed_call_script(question="My lip went white after filler. Is that normal?",
                                                             line_id="emergency"))
    assert script_problems(emergency, T) == [] and emergency.variables(T)["kind1"] == "Emergency"


def test_the_missed_call_reel_refuses_other_lines_and_days_outside_the_week():
    from engine.content.templates import CALL_YOU_COULDNT_TAKE as T

    ruled_out = ReelScript.from_answer(fc.missed_call_script(question="Can I get a discount on lip filler?",
                                                             line_id="ruled-out"))
    assert any("uses only the lines clinical, emergency (not ruled-out)" in p for p in script_problems(ruled_out, T))
    someday = ReelScript.from_answer(fc.missed_call_script(day="Someday"))
    assert any("(day) must be one of Mon, Tue" in p for p in script_problems(someday, T))


def test_a_reel_idea_told_as_the_missed_call_is_scripted_with_it(content_services, session):
    seed_pick(session)
    fake = client(script=fc.script_writes(fc.missed_call_script()))
    process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == SCRIPTED and p.template == "call-you-couldnt-take"
    variables = json.loads(p.variables)
    assert variables["caller_name"] == "Dana W." and variables["day"] == "Thu" and variables["kind1"] == "Clinical question"
    first = calls(fake, "scenes")[0]["messages"][0]["content"]
    assert "Its calls use only the lines clinical, emergency." in first
    assert "filled by code with the product's own words" in first


# ---------------------------------------------------------------- "The first thing every caller hears"


def test_the_first_words_reel_shows_the_products_two_opening_sentences_exactly():
    from engine.content.lines import SAID_BY_ID
    from engine.content.script import shown_in_order
    from engine.content.templates import FIRST_THING_CALLERS_HEAR as T

    assert T.scenes == 0 and T.duration == 22 and T.fields == ["hook", "beat", "fact1", "fact2"]
    script = ReelScript.from_answer(fc.first_words_script())
    assert script_problems(script, T) == []
    shown = shown_in_order(script.variables(T), T)
    assert SAID_BY_ID["identity"].text in shown and SAID_BY_ID["transcribed"].text in shown
    forged = ReelScript.from_answer({**fc.first_words_script(), "identity": "You are speaking with Maria at the desk."})
    assert forged.variables(T)["identity"] == SAID_BY_ID["identity"].text  # the writer cannot reword the product
    missing = ReelScript.from_answer(fc.first_words_script(instagram="The first thing every caller hears. link in bio"))
    final = cap.fill_links(missing.captions, {"facebook": "https://x", "linkedin": "https://x"})
    assert any("This call is transcribed" in p for p in cap.final_problems(final, shown))  # captions must repeat them


def test_the_first_words_reel_makes_no_compliance_claim():
    from engine.content.templates import FIRST_THING_CALLERS_HEAR as T

    claim = ReelScript.from_answer(fc.first_words_script(fact2="It makes your line HIPAA compliant."))
    assert any("(fact2)" in p and "HIPAA" in p for p in script_problems(claim, T))


# ---------------------------------------------------------------- "Monday morning" (images/monday-morning)


def test_monday_morning_holds_three_calls_with_the_products_outcome_labels():
    from engine.content.script import shown_in_order
    from engine.content.templates import IMAGE_TEMPLATES, MONDAY_MORNING as T

    assert T in IMAGE_TEMPLATES and (T.width, T.height, T.still_at, T.scenes) == (1080, 1350, 0.5, 0)
    script = ReelScript.from_answer(fc.monday_script())
    assert script_problems(script, T) == []
    shown = shown_in_order(script.variables(T), T)
    assert "Alicia M." in shown and "Passed to your team" in shown
    assert not {"7:40 PM", "Fri"} & set(shown)  # times and weekdays only steer the stamps


def test_monday_morning_takes_only_the_products_outcomes_and_real_times():
    from engine.content.templates import MONDAY_MORNING as T

    calls = list(fc.WEEKEND)
    calls[0] = ("7:40 PM", "Fri", "Alicia M.", "Do you have Saturday openings?", "Booked")
    assert any("(r1_outcome) must be one of" in p for p in script_problems(ReelScript.from_answer(fc.monday_script(calls=calls)), T))
    calls[0] = ("evening", "Fri", "Alicia M.", "Do you have Saturday openings?", "Appointment requested")
    assert any('r1_time must look like "9:12 PM"' in p for p in script_problems(ReelScript.from_answer(fc.monday_script(calls=calls)), T))


# ---------------------------------------------------------------- "Held for your approval" (reels/held-for-approval)


def test_held_for_approval_builds_the_offer_in_the_products_own_shape():
    from engine.content.lines import SAID_BY_ID
    from engine.content.script import shown_in_order, write_schema
    from engine.content.templates import HELD_FOR_APPROVAL as T

    assert T.fields == ["hook", "ask", "t1", "t2", "t3", "offer_day", "offer_date", "beat", "caller_name", "service"]
    assert {"offer", "reply", "held"}.isdisjoint(write_schema([T])["properties"])  # code writes those
    script = ReelScript.from_answer(fc.held_script())
    assert script_problems(script, T) == []
    v = script.variables(T)
    assert v["offer"] == "I have 10:30 AM, 11:00 AM or 11:30 AM on Saturday 19 December. Which would you like?"
    assert (v["reply"], v["card_title"], v["asked"]) == (
        "10:30 AM works for me.", "Dana · HydraFacial", "Asked for: Saturday 19 December at 10:30 AM")
    assert (v["held"], v["approved"]) == (SAID_BY_ID["held"].text, SAID_BY_ID["approved"].text)
    shown = shown_in_order(v, T)
    assert "Dana" not in shown and "Saturday" not in shown and v["offer"] in shown  # inputs steer; sentences show


def test_held_for_approval_holds_the_times_days_and_request_to_the_rules():
    from engine.content.templates import HELD_FOR_APPROVAL as T

    def problems(**changes):
        return script_problems(ReelScript.from_answer(fc.held_script(**changes)), T)

    assert any("must be different and in order" in p for p in problems(times=("11:00 AM", "10:30 AM", "11:30 AM")))
    assert any("(t3) must be one of" in p for p in problems(times=("10:30 AM", "11:00 AM", "5:30 PM")))
    assert any("(offer_day) must be one of" in p for p in problems(offer_day="Sunday"))  # the demo practice is closed
    assert any("is not a real day" in p for p in problems(offer_date="31 November"))
    assert any('offer_date must look like "19 December"' in p for p in problems(offer_date="Dec 19"))
    assert any("ask trips the product's clinical refusal" in p
               for p in problems(ask="Can I come in Saturday? Is it safe while pregnant?"))
    assert any("(service) must be one of" in p for p in problems(service="Tattoo removal"))


# ---------------------------------------------------------------- "Questions nobody answered" (images/...)


def test_questions_nobody_answered_shows_the_products_own_list():
    from engine.content.lines import SAID_BY_ID
    from engine.content.templates import IMAGE_TEMPLATES, QUESTIONS_NOBODY_ANSWERED as T

    assert T in IMAGE_TEMPLATES and T.fields == ["headline", "q1", "q2", "q3"]
    script = ReelScript.from_answer(fc.gaps_script())
    assert script_problems(script, T) == [] and script.variables(T)["lead"] == SAID_BY_ID["gaps_lead"].text
    refused = ReelScript.from_answer(fc.gaps_script(questions=("Is Botox safe while pregnant?", "Is there parking?",
                                                               "Do you take my insurance?")))
    found = script_problems(refused, T)  # those are refused by the line, not missed
    assert any("q1 trips the product's clinical refusal" in p for p in found)
    assert any("q3 trips the product's prohibited refusal" in p for p in found)


# ---------------------------------------------------------------- "Coverage week" (images/coverage-week)


def test_coverage_week_draws_the_demo_hours_and_one_named_closure():
    from engine.content.script import shown_in_order
    from engine.content.templates import COVERAGE_WEEK as T

    assert T.fields == ["headline", "subhead", "closure_day", "closure_label"]
    script = ReelScript.from_answer(fc.coverage_script())
    assert script_problems(script, T) == []
    assert "Thu" not in shown_in_order(script.variables(T), T)
    assert any("(closure_day) must be one of" in p
               for p in script_problems(ReelScript.from_answer(fc.coverage_script(closure_day="Xmas")), T))
    assert any("24/7" in p for p in script_problems(
        ReelScript.from_answer(fc.coverage_script(subhead="Your Brin line answers 24/7 booking calls.")), T))
    page = (T.folder / "index.html").read_text(encoding="utf-8")  # the demo practice's hours, Monday first
    assert "[[10, 18], [10, 18], [10, 18], [10, 20], [10, 18], [10, 16], null]" in page


# ---------------------------------------------------------------- "Only the prices you approved", "Set up from your website"


def test_the_prices_reel_shows_the_owners_answer_and_the_products_cut_off_line_exactly():
    from engine.content.lines import SAID_BY_ID
    from engine.content.script import shown_in_order
    from engine.content.templates import PRICES_YOU_APPROVED as T

    assert T.fields == ["hook"] and T.duration == 26
    script = ReelScript.from_answer(fc.prices_script())
    assert script_problems(script, T) == []
    shown = shown_in_order(script.variables(T), T)
    assert SAID_BY_ID["unverified_price"].text in shown and SAID_BY_ID["answers_rule"].text in shown
    short = cap.fill_links(ReelScript.from_answer(fc.prices_script(linkedin="It never makes up a price. {link}")).captions,
                           {"facebook": "https://x", "linkedin": "https://x"})
    assert any("someone from the team will confirm the price" in p for p in cap.final_problems(short, shown))


def test_the_setup_reel_shows_the_review_screen_in_the_products_words():
    from engine.content.lines import ACCEPTED_SHAPE, SAID_BY_ID
    from engine.content.templates import SETUP_FROM_WEBSITE as T

    assert T.fields == ["hook"] and T.duration == 28
    script = ReelScript.from_answer(fc.setup_script())
    assert script_problems(script, T) == []
    variables = script.variables(T)
    assert variables["accepted"] == ACCEPTED_SHAPE.format(question=SAID_BY_ID["price_question"].text)
    assert variables["intro"] == SAID_BY_ID["scan_intro"].text
    claim = ReelScript.from_answer(fc.setup_script(closing="Guaranteed revenue from day one."))
    assert any("(closing)" in p for p in script_problems(claim, T))


@needs_product
def test_the_accepted_answer_line_is_the_products_own_shape():
    assert 'f"\\u201c{question}\\u201d is now used on calls."' in (PRODUCT / "routes" / "onboarding.py").read_text(encoding="utf-8")


def KB_FOR_PROMPTS():  # noqa: N802
    from engine.knowledge import load_knowledge_base

    return load_knowledge_base(ROOT / "docs" / "product-knowledge-base.md")


def _idea():
    return Idea(title="After hours", format="reel", stream="PP-04", hook="h", angle="a", cta="Try the live demo.")


def test_once_chosen_the_template_is_kept_through_rewrites(content_services, session):
    seed_pick(session, fmt="image")
    broken = fc.reel_script(template="three-things-card", closing=f"Three things {EM_DASH} whoever asks.")
    fake = client(script=fc.script_writes(broken, fc.reel_script(template="chat-card", scenes=fc.SCENES[:1])))
    process_picks(content_services, client=fake, now=NOW)
    second = calls(fake, "scenes")[1]
    assert second["output_config"]["format"]["schema"]["properties"]["template"]["enum"] == ["three-things-card"]
    assert "Choose the template below" not in second["messages"][0]["content"]
    p = piece(session)  # the rewrite answered for the wrong template: held to the one chosen, it fails its checks
    assert p.template == "three-things-card" and "exactly 3 scenes" in p.gate_notes


def test_a_format_with_no_template_is_not_made(content_services, session):
    seed_pick(session, fmt="carousel")
    fake = client()
    process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == NO_TEMPLATE and p.detail == "There is no carousel template yet." and fake.calls == []


def test_a_broken_call_fails_the_piece_and_reports_it(content_services, session):
    seed_pick(session)

    def refuse(kwargs):
        return fc.message([], stop="refusal", model="claude-opus-5-5")

    process_picks(content_services, client=client(script=refuse), now=NOW)
    p = piece(session)
    assert p.status == FAILED and "Refused" in p.detail
    keys = set(session.scalars(select(Notice.key)))
    assert keys == {f"piece-failed:{p.id}", f"piece-failed-detail:{p.id}"}
    plain, technical = (next(m for m in content_services.mailer.sent if m.subject.startswith(s))
                        for s in ("No post made", "Technical details"))
    assert "Something broke in the engine" in plain.text and "Refused" not in plain.text  # plain words for everyone
    assert "Refused" in technical.text and technical.to == ["ops@example.test"]  # the error output for Kenneth only


def test_a_problem_loading_the_knowledge_base_fails_the_piece_at_once(content_services, session, monkeypatch):
    from engine.content import flow

    def broken(path):
        raise FileNotFoundError("knowledge base missing")

    monkeypatch.setattr(flow, "load_knowledge_base", broken)
    seed_pick(session)
    process_picks(content_services, client=client(), now=NOW)
    p = piece(session)
    assert p.status == FAILED and "knowledge base missing" in p.detail  # not left to look "interrupted" later


def test_at_the_spend_cap_the_pick_waits_and_is_made_the_next_day(content_services, session):
    seed_pick(session)
    entry = costs.record_external(session, step="t", provider="t", model="t", cost_usd=Decimal("150"))
    capped = client()
    lines = process_picks(content_services, client=capped, now=NOW)
    assert lines[0].startswith("Piece 1 waits") and capped.calls == []
    p = piece(session)
    assert (p.status, p.attempts) == (WAITING, 0) and "spend cap" in p.detail
    session.delete(session.get(UsageEntry, entry.id))  # the cap is raised overnight
    session.commit()
    later = client()
    process_picks(content_services, client=later, now=NOW + timedelta(hours=18))  # the next day, after midnight
    p = piece(session)
    assert (p.status, p.run_date, p.attempts) == (SCRIPTED, TODAY, 1)
    assert "utm_campaign=2026-12-15-pp-02" in json.loads(p.captions)["facebook"]  # the day it was picked


def test_a_pick_made_while_paused_is_kept_and_made_after_resuming(content_services, session):
    seed_pick(session)
    fake = client()
    state.set_paused(session, True, by="test")
    assert process_picks(content_services, client=fake, now=NOW) == [] and fake.calls == []
    assert piece(session).status == WAITING  # claimed for free, so midnight cannot lose it
    state.set_paused(session, False, by="test")
    process_picks(content_services, client=fake, now=NOW + timedelta(days=1))
    assert piece(session).status == SCRIPTED


def test_a_pick_still_waiting_after_three_days_is_reported(content_services, session):
    seed_pick(session)
    state.set_paused(session, True, by="test")
    process_picks(content_services, client=client(), now=NOW)
    state.set_paused(session, False, by="test")
    fake = client()
    process_picks(content_services, client=fake, now=NOW + timedelta(days=3))
    p = piece(session)
    assert p.status == FAILED and p.detail == "It waited 3 days and was not made. The engine was paused." and fake.calls == []
    assert "could not be made" in content_services.mailer.sent[-1].subject


def test_switched_off_nothing_is_claimed(content_services, session):
    seed_pick(session)
    content_services.settings.content_enabled = False
    fake = client()
    assert process_picks(content_services, client=fake, now=NOW) == [] and fake.calls == []
    assert piece(session) is None


def test_a_passing_outage_is_tried_again_on_later_ticks(content_services, session):
    import anthropic
    import httpx2

    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")

    def down(kwargs):
        raise anthropic.APIConnectionError(request=request)

    seed_pick(session)
    for n in (1, 2):
        assert process_picks(content_services, client=client(script=down), now=NOW + timedelta(minutes=5 * n))[0].startswith(
            "Piece 1 will be tried again")
        assert (piece(session).status, piece(session).attempts) == (WAITING, n)
    process_picks(content_services, client=client(script=down), now=NOW + timedelta(minutes=15))
    p = piece(session)
    assert p.status == FAILED and p.attempts == 3 and "APIConnectionError" in p.detail
    assert content_services.mailer.sent and "could not be made" in content_services.mailer.sent[-1].subject


def test_only_outages_count_as_passing():
    import anthropic
    import httpx2

    from engine.content.flow import _passing

    def status(code):
        response = httpx2.Response(code, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
        return anthropic.APIStatusError("x", response=response, body=None)

    assert [_passing(status(c)) for c in (529, 500, 503, 429, 400, 401, 404)] == [True, True, True, True, False, False, False]
    assert _passing(ValueError("a bug")) is False


def test_a_slow_run_is_not_failed_under_itself(content_services, session, monkeypatch):
    """Each round takes 31 minutes; another worker ticks during round 3, 93 minutes after the claim. Every paid call
    refreshed the heartbeat, so the run is not taken for a stuck one."""
    from engine.content import flow

    clock = [NOW]
    monkeypatch.setattr(flow, "utcnow", lambda: clock[0])
    seed_pick(session)
    broken = fc.reel_script(closing=f"Three things {EM_DASH} whoever asks.")
    rounds = {"n": 0}

    def slow_writer(kwargs):
        rounds["n"] += 1
        clock[0] += timedelta(minutes=31)
        if rounds["n"] == 3:
            process_picks(content_services, client=client())  # the other worker's tick, now
            return fc.answer(fc.reel_script())
        return fc.answer(broken)

    process_picks(content_services, client=client(script=slow_writer))
    p = piece(session)
    assert rounds["n"] == 3 and p.status == SCRIPTED and content_services.mailer.sent == []


def test_a_run_that_finishes_after_being_failed_as_stuck_stays_failed(content_services, session):
    seed_pick(session)

    def writer_outlived(kwargs):
        p = piece(session)
        p.status, p.detail = FAILED, "Interrupted: the worker stopped while writing the script."
        session.commit()
        return fc.answer(fc.reel_script())

    lines = process_picks(content_services, client=client(script=writer_outlived), now=NOW)
    assert lines == ["Piece 1 finished too late: it had already been reported as failed."]
    p = piece(session)
    assert p.status == FAILED and p.variables is None


def test_a_piece_stuck_mid_script_is_failed_and_reported(content_services, session):
    idea_id = seed_pick(session)
    started = NOW - STUCK_AFTER - timedelta(seconds=1)
    session.add(Piece(idea_id=idea_id, run_date=TODAY, format="reel", status=SCRIPTING, created_at=started, updated_at=started))
    session.commit()
    fake = client()
    process_picks(content_services, client=fake, now=NOW)
    p = piece(session)
    assert p.status == FAILED and p.detail.startswith("Interrupted") and fake.calls == []
    assert "could not be made" in content_services.mailer.sent[-1].subject


def test_a_fresh_claim_is_left_alone(content_services, session):
    idea_id = seed_pick(session)
    session.add(Piece(idea_id=idea_id, run_date=TODAY, format="reel", status=SCRIPTING, created_at=NOW, updated_at=NOW))
    session.commit()
    process_picks(content_services, client=client(), now=NOW + timedelta(minutes=5))
    assert piece(session).status == SCRIPTING and content_services.mailer.sent == []


# ---------------------------------------------------------------- settings and wiring


def test_content_needs_the_ideas_step():
    base = {"RUN_JOBS": "1", "DATABASE_URL": "postgresql://x/y", "MAIL_FROM": "a@b.test", "FOUNDER_EMAIL": "f@x.test",
            "OPS_EMAIL": "o@x.test", "MONTHLY_SPEND_CAP_USD": "150", "CONTENT_ENABLED": "1"}
    with pytest.raises(SettingsError, match="needs IDEAS_ENABLED=1"):
        Settings.from_env(base)
    ideas = {**base, "IDEAS_ENABLED": "1", "MARKETING_EMAIL": "m@x.test", "PUBLIC_BASE_URL": "https://engine.example",
             "ANTHROPIC_API_KEY": "k"}
    assert Settings.from_env(ideas).content_enabled
    assert Settings.from_env({**ideas, "RUN_JOBS": ""}).content_enabled  # a laptop without jobs may leave ideas off
    assert Settings.from_env({}).content_enabled is False


def test_one_tick_runs_every_part_even_when_one_fails(content_services, monkeypatch):
    from engine import tick

    done = []
    monkeypatch.setattr(tick, "run_due", lambda services, slots, jobs, now: done.append("jobs") or [])

    def broken(services):
        raise RuntimeError("suggestions down")

    monkeypatch.setattr(tick, "process_suggestions", broken)
    monkeypatch.setattr(tick, "process_picks", lambda services: done.append("picks") or ["made one"])
    lines = tick.run_tick(content_services, NOW)
    assert done == ["jobs", "picks"]
    assert lines == ["Suggestion: processing failed (see the log).", "Piece: made one"]


def test_the_worker_and_the_by_hand_tick_both_run_the_whole_tick(content_services, monkeypatch, capsys):
    import engine.__main__ as cli
    from engine import tick, worker

    ran = []
    monkeypatch.setattr(worker, "get_services", lambda: content_services)
    monkeypatch.setattr(worker, "run_tick", lambda services, now: ran.append("worker") or [])
    worker.tick.func(timestamp=0)
    monkeypatch.setattr(cli, "get_services", lambda: content_services)
    monkeypatch.setattr(tick, "run_tick", lambda services, now: ran.append("cli") or ["Piece: made one"])
    assert cli.main(["tick"]) == 0
    assert ran == ["worker", "cli"] and "Piece: made one" in capsys.readouterr().out
