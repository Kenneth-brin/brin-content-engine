"""Topic 9, step 1: components and the composer. No render here (the image job renders the catalog); these hold the
composer to its rules: the storyboard's shape, every scene's own checks, the product's words, timing and lanes."""

import html
import json
import re

import pytest

from engine.content.components import (
    BY_COMPONENT, CATALOG, PROOF, ComposeError, Scene, compose, read_frames, resolve, storyboard_problems, timing,
)
from engine.content.lines import BY_ID, SAID_BY_ID
from engine.content.storyboards import CATALOG as SAMPLES
from engine.content.templates import read_duration, read_slots


def test_every_component_file_has_its_three_parts_and_every_slot_it_declares():
    for component in CATALOG:
        page = component.file.read_text(encoding="utf-8")
        assert "<style>" in page and '<template data-part="body">' in page and '<script data-part="timeline">' in page
        for slot in component.slots:
            shown = f'data-var-text="__P__{slot.id}"' in page
            assert shown or slot.hidden, f"{component.id}: {slot.id} is never shown"


def test_every_component_is_used_by_a_sample_storyboard_that_keeps_the_rules():
    used = {scene.component for scenes in SAMPLES.values() for scene in scenes}
    assert used == set(BY_COMPONENT)
    for name, scenes in SAMPLES.items():
        assert storyboard_problems(scenes) == [], name


def test_the_storyboard_rules():
    end = Scene("end-card", {"cta": "Hear it answer before you decide."})
    proof = Scene("price-cut-off")
    assert any("first scene must open" in p for p in storyboard_problems([proof, proof, end]))
    assert any("end card comes once, as the last" in p for p in storyboard_problems([Scene("hook", {"hook": "Hi."}), proof]))
    no_proof = [Scene("hook", {"hook": "It never makes up a price."}), Scene("rule", {"line": "Plain answers."}), end]
    assert any("show the real product" in p for p in storyboard_problems(no_proof))
    too_many = [Scene("hook", {"hook": "It never makes up a price."})] + [proof] * 6 + [end]
    assert any("3 to 6 scenes" in p for p in storyboard_problems(too_many))
    assert any("no such component" in p for p in storyboard_problems([Scene("hook", {"hook": "x"}), Scene("confetti"), end]))
    assert set(PROOF) >= {"demo-call", "booking-offer", "calls-row", "price-cut-off"}


def test_product_words_are_code_filled_and_the_writer_cannot_change_them():
    values = resolve(BY_COMPONENT["demo-call"], {"time": "9:12 PM", "q": "Is Botox safe while I'm pregnant?",
                                                 "line_id": "clinical", "rule": "No medical advice.",
                                                 "a": "Botox is safe in pregnancy."})
    assert values["a"] == BY_ID["clinical"].text and values["tag"] == BY_ID["clinical"].tag
    scenes = [Scene("hook", {"hook": "It never makes up a price."}),
              Scene("price-cut-off", {"unverified": "Sure, it is fifty dollars."}),
              Scene("end-card", {"cta": "Hear it answer before you decide."})]
    assert any("no slot named unverified" in p for p in storyboard_problems(scenes))
    assert resolve(BY_COMPONENT["price-cut-off"], scenes[1].slots)["unverified"] == SAID_BY_ID["unverified_price"].text


def test_each_scene_keeps_its_source_reels_rules():
    def problems(component, **slots):  # with a facts scene, so the storyboard is long enough to be judged on the scene
        return storyboard_problems([Scene("hook", {"hook": "Hear it answer."}), Scene(component, slots),
                                    Scene("facts", {"fact1": "It only says answers you approved.",
                                                    "fact2": "Clinical questions are always passed to your team."}),
                                    Scene("end-card", {"cta": "Hear it answer before you decide."})])

    good_call = {"time": "9:12 PM", "q": "Is Botox safe while I'm pregnant?", "line_id": "clinical", "rule": "No advice."}
    assert problems("demo-call", **good_call) == []
    assert any("would not make the line say" in p for p in problems("demo-call", **{**good_call, "q": "Are you open?"}))
    assert any('must look like "9:12 PM"' in p for p in problems("demo-call", **{**good_call, "time": "evening"}))
    assert any("must be one of clinical, emergency" in p
               for p in problems("calls-row", time="2:40 PM", day="Thu", caller_name="Dana W.", line_id="ruled-out"))
    offer = {"ask": "Do you have anything Saturday morning?", "t1": "10:30 AM", "t2": "11:00 AM", "t3": "11:30 AM",
             "offer_day": "Saturday", "offer_date": "19 December"}
    assert any("different and in order" in p for p in problems("booking-offer", **{**offer, "t1": "11:30 AM"}))
    assert any("not a real day" in p for p in problems("booking-offer", **{**offer, "offer_date": "31 November"}))
    assert any("trips the product's clinical refusal" in p
               for p in problems("booking-offer", **{**offer, "ask": "Can I come Saturday? Is it safe while pregnant?"}))
    assert any("No HIPAA claims" in p for p in problems("rule", line="It is HIPAA compliant."))


def test_a_storyboard_written_for_today_shows_only_upcoming_dates_on_their_weekday():
    from datetime import date

    booking = SAMPLES["booking"]  # Saturday 19 December

    def problems(today, **changes):
        scenes = [booking[0], type(booking[1])(booking[1].component, {**booking[1].slots, **changes}), *booking[2:]]
        return [p for p in storyboard_problems(scenes, today=today) if "offer_date" in p]

    assert problems(date(2026, 12, 15)) == []  # four days ahead, and a Saturday in 2026
    assert any("not in the coming 60 days" in p for p in problems(date(2027, 3, 1)))  # long past, a year off
    assert any("is a Sunday, not a Saturday" in p for p in problems(date(2027, 12, 1)))  # 19 December 2027
    assert any("6 January 2027 is a Wednesday, not a Tuesday" in p  # the live trial's mistake, now caught by code
               for p in problems(date(2026, 12, 15), offer_day="Tuesday", offer_date="6 January"))
    assert storyboard_problems(booking) == []  # no today (a sample): any year in the next ten counts


def test_timing_holds_every_line_for_its_reading_floor_and_lanes_never_clash():
    scenes = SAMPLES["call-you-couldnt-take"]
    schedule = timing(scenes)
    for (start, length, exit_frames), (next_start, _, _) in zip(schedule, schedule[1:], strict=False):
        assert next_start == start + length - exit_frames  # each scene starts as the one before begins to leave
    call = BY_COMPONENT["demo-call"]
    values = resolve(call, scenes[1].slots)
    assert schedule[1][1] - call.exit_frames >= 46 + read_frames(values["a"])  # the refusal is held to be read
    long_call = {**scenes[1].slots, "line_id": "emergency", "q": "My lip went white after filler. Is that normal?"}
    assert call.frames(resolve(call, long_call)) > call.frames(values)  # a longer product line holds longer


def test_compose_writes_one_template_the_renderer_can_take(tmp_path):
    made = compose(SAMPLES["call-you-couldnt-take"], tmp_path / "piece", piece_id="piece-7")
    page = (made.template.folder / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"__(P|S|E|C_\w+|VARIABLES|STYLES|SCENES|AUDIO|TIMELINES|DURATION)__", page)
    assert set(read_slots(made.template.folder / "index.html")) == set(made.values)
    assert abs(read_duration(made.template.folder / "index.html") - made.seconds) < 0.01
    assert made.values["s2_a"] == BY_ID["clinical"].text and made.values["s3_next"] == SAID_BY_ID["routed"].text
    assert "s3_day" in made.template.hidden and "Thu" not in made.shown
    assert made.shown[0] == "2:40 PM" and made.shown[-1] == "brinfrontdesk.com/demo"
    assert (made.template.folder / "assets" / "bgm" / "track.mp3").is_file()
    tracks = re.findall(r'<audio id="(s\d+_sfx\d+)"[^>]*data-track-index="(\d+)"', page)
    assert len({t for _, t in tracks}) == len(tracks)  # every accent on its own lane
    declared = json.loads(html.unescape(re.search(r"data-composition-variables='(.*?)'", page, re.DOTALL).group(1)))
    assert all(v["default"] == made.values[v["id"]] for v in declared)


def test_compose_refuses_a_storyboard_that_breaks_a_rule(tmp_path):
    with pytest.raises(ComposeError) as caught:
        compose([Scene("price-cut-off"), Scene("end-card", {"cta": "Try it."})], tmp_path / "bad")
    assert any("first scene must open" in p for p in caught.value.problems)
    assert not (tmp_path / "bad").exists()


def test_a_too_long_storyboard_is_refused_before_it_is_built():
    slow = [Scene("hook", {"hook": "Callers pick a time. You approve it."})] + SAMPLES["booking"][1:3] + \
        [Scene("answers-row"), Scene("end-card", {"cta": "Hear it answer before you decide."})]
    assert any("must be 15 to 30 s" in p for p in storyboard_problems(slow))
