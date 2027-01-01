"""Variety (marketing's feedback, 29 Dec 2026): the content mix, the memory of recent posts, and the check on repeats."""

import json
from datetime import date, timedelta

import pytest

from engine.content.variety import RecentPost, dump, kinds_due, load, recent_block, recent_posts, repeat_problems
from engine.ideas import emails
from engine.ideas.generate import draft_ideas
from engine.knowledge import load_knowledge_base
from engine.llm import Claude
from engine.models import POSTED, WAITING, WITHDRAWN, WITH_POSTER, Idea, IdeaBatch, Piece
from tests import fake_claude as fc

TODAY = date(2026, 12, 30)
REFUSAL = "That's something your provider should advise you on. I can pass your question along to the team."
LIVE = RecentPost("Busy desk", "reel", "selling", "Two at checkout, a clinical question.", "11:40 AM.",
                  ("11:40 AM.", "Two at checkout.", REFUSAL, "Try the live demo"), "")


def _post(session, n, kind, days_ago=1, status=WITH_POSTER, shown=(), caption="A caption."):
    batch = session.query(IdeaBatch).first()
    if batch is None:
        batch = IdeaBatch(run_date=TODAY - timedelta(days=9), slot=0, kind="morning", status="sent")
        session.add(batch)
        session.flush()
    idea = Idea(batch_id=batch.id, rank=n, title=f"Post {n}", format="reel", kind=kind, stream="PP-01", hook="h",
                angle=f"Story {n}", cta="c", label="fresh", evidence_summary="", sources="[]", status="picked")
    session.add(idea)
    session.flush()
    session.add(Piece(idea_id=idea.id, run_date=TODAY - timedelta(days=days_ago), format="reel", status=status,
                      script=json.dumps({"folder": "x", "shown": list(shown)}),
                      captions=json.dumps({"instagram": caption}) if status != WAITING else None))
    session.commit()


def test_half_the_ideas_asked_for_are_super_creative(session):
    assert kinds_due(session, TODAY, 5) == ["creative", "educational", "selling", "creative", "creative"]


def test_the_most_overdue_kind_comes_first(session):
    for n in range(3):
        _post(session, n, "creative")
    assert kinds_due(session, TODAY, 2) == ["educational", "selling"]
    _post(session, 8, "educational", days_ago=40)  # older than the four weeks
    _post(session, 9, "educational", status=WITHDRAWN)  # nobody saw it
    assert kinds_due(session, TODAY, 1) == ["educational"]


def test_recent_posts_are_what_people_saw_newest_first(session):
    _post(session, 1, None, days_ago=6, caption="11:40 AM, two clients at checkout.\n\nMore.")  # made before lines were kept
    _post(session, 2, "selling", days_ago=2, shown=("Hello.", "Again."))
    _post(session, 3, "creative", days_ago=1, status=WITHDRAWN)
    _post(session, 4, "creative", days_ago=0, status=WAITING)
    posts = recent_posts(session)
    assert [(p.title, p.opening) for p in posts] == [("Post 2", "Hello."), ("Post 1", "11:40 AM, two clients at checkout.")]
    remade = session.query(Piece).filter(Piece.script.contains("Hello.")).one()
    assert [p.title for p in recent_posts(session, but_piece=remade.id)] == ["Post 1"]
    assert load(dump(posts)) == posts
    assert [(p.music, p.narrated) for p in posts] == [("", False), ("", False)]  # made before this was kept
    remade.script = json.dumps({"shown": ["Hello."], "music": "happy-beats-9", "narrated": True})
    session.commit()
    assert [(p.music, p.narrated) for p in recent_posts(session)] == [("happy-beats-9", True), ("", False)]
    assert "upbeat music, told by a narrator" in recent_block(recent_posts(session))


def test_the_director_hears_what_the_founder_made_of_each_post(session):
    _post(session, 1, "creative", status=POSTED)
    _post(session, 2, "selling", days_ago=2)
    second = session.query(Piece).order_by(Piece.id.desc()).first()
    second.feedback = "Too much text."
    session.commit()
    block = recent_block(recent_posts(session))
    assert "Post 1 (Super creative, reel, the founder approved it)" in block
    assert 'Post 2 (Selling, reel, the founder asked for: "Too much text.")' in block


@pytest.mark.parametrize("opening", ["Tuesday, 2:40 PM.", "11:40 AM.", "It's 7 pm.", "9.40 p.m., voicemail"])
def test_two_posts_in_a_row_may_not_open_on_a_clock_time(opening):
    # 11:40 AM and Tuesday, 2:40 PM went live four days apart.
    assert "opens on a clock time" in repeat_problems([("text", opening)], [LIVE])[0]
    assert repeat_problems([("text", opening)], []) == []


def test_other_openings_are_left_alone():
    for opening in ("Select every phone nobody is answering.", "24 calls. One desk.", "5 AM club? No.", "Post 2:40"):
        assert repeat_problems([("text", opening)], [LIVE]) == []


def test_a_recent_line_or_product_sentence_is_refused():
    found = repeat_problems([("text", "Select every phone."), ("text", "two at checkout"), ("said", REFUSAL),
                             ("text", "Try the live demo")], [LIVE])
    assert len(found) == 2 and "already a line" in found[0] and "without quoting it" in found[1]
    assert repeat_problems([("said", REFUSAL)], [LIVE], f"Words: {REFUSAL}") == []  # the director planned it on purpose
    rested = [RecentPost("x", "reel", None, "", "", (), "")] * 3 + [LIVE]
    assert repeat_problems([("said", REFUSAL)], rested) == []  # three posts later it may be shown again
    old = RecentPost("x", "reel", None, "", "", (), f'It says "{REFUSAL}" and passes it on.')  # only its caption is known
    assert repeat_problems([("said", REFUSAL)], [old])
    short = "How much is a HydraFacial?"
    assert repeat_problems([("said", short)], [RecentPost("x", "reel", None, "", "", (short,), "")]) == []


def test_the_first_idea_is_the_kind_most_overdue_and_the_directors_choices_are_kept(services, session):
    import dataclasses

    services.settings = dataclasses.replace(services.settings, brag_enabled=True, brag_voice=True)
    _post(session, 1, "selling")
    offered = [fc.concept("A", "selling", "product-demo"), fc.concept("B", "educational", "blueprint"),
               fc.concept("C", "creative", "parody")]
    fake = fc.FakeClient(concepts=lambda k: fc.answer({"truths": [], "concepts": offered}), review=fc.review_pass_all)
    kb = load_knowledge_base(services.settings.knowledge_base_path)
    ideas, _ = draft_ideas(Claude(services, client=fake), kb, session, TODAY, 3)
    assert [(i.draft.title, i.draft.style, i.draft.shape) for i in ideas][0] == ("C", "parody", "reversal")
    assert {i.draft.kind for i in ideas} == {"creative", "educational", "selling"}
    assert "The truth behind it: The better the visit" in ideas[0].draft.angle and "Director: stop 6" in ideas[0].draft.notes[0]
    asked = fake.calls[0]
    prompt = asked["messages"][0]["content"]
    assert "Kinds needed most, in order: creative (Super creative)" in prompt and "Post 1 (Selling, reel)" in prompt
    assert "A narrator can be recorded" in asked["system"]  # marketing, 1 Jan 2027: half the reels, once it can speak
    assert "template" not in asked["system"].lower()  # 29 Dec 2026: ideas were still cut to the old templates

    fake = fc.FakeClient(concepts=lambda k: fc.answer({"truths": [], "concepts": offered}), review=fc.review_pass_all)
    draft_ideas(Claude(services, client=fake), kb, session, TODAY, 1, suggestion="Something about gift cards")
    prompt = fake.calls[0]["messages"][0]["content"]
    assert "Kinds needed" not in prompt and "Something about gift cards" in prompt  # marketing's request sets its own kind


def test_the_email_says_what_kind_each_idea_is():
    idea = Idea(title="t", format="reel", kind="creative", style="drawn-story", stream="PP-01", hook="h", angle="a", cta="c", label="fresh",
                evidence_summary="", sources="[]")
    mail = emails.ideas_email(TODAY, [idea], ["https://x.test/pick"], None)
    assert "Super creative, Drawn story, Reel (9:16)" in mail.text and "Super creative, Drawn story, Reel (9:16)" in mail.html
