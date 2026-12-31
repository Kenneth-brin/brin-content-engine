"""The opening is chosen before the reel is filmed (31 Dec 2026): several ways in, marked by someone who does not know
which is the idea's own."""

import json

from engine.content import director, openings
from engine.content.openings import AS_PICKED, Opening
from engine.llm import Claude
from tests import fake_claude as fc
from tests.test_director import END, HOOK, LIVE, MIDDLE, _board, _idea, _kb


def way(words, name="the question", **kw):
    return {"way": name, "words": words, "picture": f"The picture of {words}", "change": "It tips over.", "leaves_open": "Who it is.", **kw}


OWN = way("The idea's own line.", AS_PICKED)


def written(*found):
    return lambda kwargs: fc.answer({"openings": list(found)})


def find(services, *found, ratings=None, recent=(), feedback=None):
    fake = fc.FakeClient(openings=written(*found), ratings=ratings)
    return openings.openings(Claude(services, client=fake), _idea(), "FACTS", list(recent), feedback), fake


def rates(marks):
    """marks: words -> (stop and pull, clear) for each reading in turn."""
    turn = iter(range(9))

    def judge(kwargs):
        n = next(turn)
        shown = json.loads(kwargs["messages"][0]["content"].split("The versions:\n", 1)[1])
        out = []
        for o in shown:
            given = marks[o["words"]][n]
            if given is not None:
                out.append({"id": o["id"], "stop": given[0], "pull": 5, "clear": given[1], "fair": True, "why": f"{o['words']} {n}"})
        return fc.answer({"ratings": out})

    return judge


def test_the_best_of_two_readings_wins_and_the_ideas_own_wins_a_tie(services):
    marks = {OWN["words"]: [(6, True), (6, True)], "A?": [(9, True), (2, True)], "B?": [(7, True), (6, True)]}
    rated, _ = find(services, OWN, way("A?"), way("B?"), ratings=rates(marks))
    assert [r.opening.words for r in rated] == ["B?", OWN["words"], "A?"] and rated[0].marks == (12, 11) and rated[0].why == "B? 0"
    assert openings.note(rated) == '[opening] "B?" (the question, 23 of 40, best of 3; the idea\'s own had 22). B? 0'
    rated, _ = find(services, way("A?"), OWN)
    assert rated[0].opening.way == AS_PICKED and "the idea's own had" not in openings.note(rated)


def test_what_is_unclear_or_unfair_comes_after_what_is_not(services):
    marks = {OWN["words"]: [(2, True), (2, True)], "A?": [(9, True), (9, False)]}
    rated, _ = find(services, OWN, way("A?"), ratings=rates(marks))
    assert [r.failed for r in rated] == [0, 1] and rated[0].opening.words == OWN["words"]


def test_the_judge_reads_them_twice_in_opposite_order_and_is_not_told_which_is_which(services):
    _, fake = find(services, OWN, way("A?"), way("B?"))
    writer, one, two = fake.calls
    first, second = (json.loads(c["messages"][0]["content"].split("The versions:\n", 1)[1]) for c in (one, two))
    assert [o["id"] for o in first] == [0, 1, 2] and [o["id"] for o in second] == [2, 1, 0]
    assert set(first[0]) == {"id", "words", "picture", "by_1.5_seconds"}
    assert AS_PICKED not in str(one["messages"]) and "Who it is." not in str(one["messages"])
    assert "Drawn story" in writer["system"] and "FACTS" in str(writer["messages"]) and "The founder" not in str(writer["messages"])


def test_an_opening_a_reading_left_out_cannot_be_chosen(services):
    marks = {OWN["words"]: [(3, True), (3, True)], "A?": [(9, True), None]}
    rated, _ = find(services, OWN, way("A?"), ratings=rates(marks))
    assert [r.opening.words for r in rated] == [OWN["words"]]


def test_code_drops_what_may_not_be_shown_before_anyone_judges_it(services):
    bad = [way("Our AI answers."), way("one two three four five six seven eight nine ten eleven twelve thirteen"), way("8:15 PM."),
           way("Two at\ncheckout."), way("  "), way("No picture", picture=" ")]
    rated, fake = find(services, OWN, way("A?"), *bad, recent=[LIVE])
    assert {r.opening.words for r in rated} == {OWN["words"], "A?"} and len(fake.calls) == 3


def test_an_opening_never_costs_a_post(services):
    rated, fake = find(services, OWN, way("Our AI answers."))  # one left: nothing to compare
    assert rated == [] and len(fake.calls) == 1
    assert find(services, {"way": "the question"})[0] == []  # half an answer

    def refuses(kwargs):
        declined = fc.answer({"openings": []})
        declined.stop_reason = "refusal"
        return declined

    fake = fc.FakeClient(openings=refuses)
    assert openings.openings(Claude(services, client=fake), _idea(), "FACTS", []) == []


def test_the_founders_words_reach_the_writer(services):
    _, fake = find(services, OWN, way("A?"), feedback="Too slow at the start.")
    assert "Too slow at the start." in str(fake.calls[0]["messages"])


CHOSEN = Opening("the question", "Is it\nnormal?", "A phone, huge.", "It rings.", "Who calls.")


def _plan(services, boards):
    fake = fc.FakeClient(board=lambda k: fc.answer(boards.pop(0)))
    return director.storyboard(Claude(services, client=fake), _kb(services), _idea(), [], "FACTS", opening=CHOSEN), fake


def test_the_film_is_planned_from_the_chosen_opening(services):
    kept = _board({**HOOK, "words": "\u201cIs it normal?\u201d"}, MIDDLE, END)
    made, fake = _plan(services, [kept])
    asked = fake.calls[0]["messages"][0]["content"]
    assert made == kept and len(fake.calls) == 1
    assert all(x in asked for x in ("A phone, huge.", "Is it\nnormal?", "It rings.", "Who calls.", "this one counts"))


def test_a_plan_that_drops_the_opening_is_asked_again_but_not_thrown_away(services):
    other, kept = _board(HOOK, MIDDLE, END), _board({**HOOK, "words": "Is it normal? Ask."}, MIDDLE, END)
    made, fake = _plan(services, [other, kept])
    assert made == kept and "must open on the words that were chosen" in fake.calls[1]["messages"][0]["content"]
    made, fake = _plan(services, [other, _board(HOOK, MIDDLE, END)])
    assert made is not None and len(fake.calls) == 2
