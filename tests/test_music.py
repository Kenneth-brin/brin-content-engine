"""The music library (1 Jan 2027): the director names a mood, code takes a track the last posts did not use, the builder gets
that one, and every caption carries the credit its licence asks for."""

import json
from datetime import date
from pathlib import Path

import pytest

from engine.content import brag_agent, captions, director, music
from engine.content.music import MOODS, NEAR, Track
from engine.content.variety import RecentPost
from tests import fake_claude as fc

ROOT = '<div id="root" data-composition-id="main" data-start="0" data-duration="20">'


def _track(tid, *moods, path=None, **extra):
    return Track(**{"id": tid, "title": tid.title(), "artist": "Someone", "source": "x.example", "licence": "CC BY 4.0",
                    "file": str(path or tid + ".mp3"), "moods": moods, "bpm": 100, "seconds": 45.0, **extra})


@pytest.fixture
def shelf(monkeypatch, tmp_path):
    def fill(*tracks):
        for t in tracks:
            t.path.parent.mkdir(exist_ok=True, parents=True)
            t.path.write_bytes(b"mp3")
        monkeypatch.setattr(music, "library", lambda: tracks)
    monkeypatch.setattr(music, "AGENT", tmp_path / "agent")
    return fill


def test_the_real_library_is_whole():
    tracks = music.library()
    assert len({t.id for t in tracks}) == len(tracks) == len({t.path.name for t in tracks})
    for t in tracks:
        assert t.path.is_file() and t.moods and set(t.moods) <= set(MOODS) and t.bpm and t.seconds >= 32, t.id
        assert t.licence and t.title in t.credit and t.artist in t.credit
        assert all(0 <= b <= t.seconds for b in t.beats)
        # the credit goes out in captions, so it must pass the captions' own rules
        assert not captions.poster_key_lines(t.credit) and not captions._ADDRESS.search(t.credit)
        assert not captions.invented_quotes(t.credit, [])
    assert set(NEAR) == set(MOODS) and all(set(n) <= set(MOODS) for n in NEAR.values())


def test_the_mood_decides_and_the_last_posts_are_not_repeated(shelf):
    a, b, sly, up = _track("a", "tense"), _track("b", "tense"), _track("c", "sly"), _track("d", "upbeat")
    shelf(a, b, sly, up)
    assert {music.choose("tense", [], str(n)).id for n in range(20)} == {"a", "b"}  # not always the first one
    assert music.choose("tense", [], "x") == music.choose("tense", [], "x")
    assert {music.choose("tense", ["a"], str(n)).id for n in range(20)} == {"b"}
    assert music.choose("tense", ["a", "b"], "x").id == "c"  # a near mood before the same track again
    assert music.choose("tense", ["b", "c", "a", "d"], "x").id == "a"  # all just used: the one longest ago that fits
    assert music.choose("tense", ["d", "d", "d", "d", "a", "b"], "x").id in "ab"  # rested by now
    assert music.choose("calm", ["a", "b", "c", "d"][:3] + ["d"], "x").id == "d"  # nothing calm or near: whatever rested longest
    shelf(a, b)
    assert music.choose("calm", ["a"], "x").id == "b"  # nothing near at all: one the last posts never played
    shelf(a, b, sly, up)
    assert music.choose("", [], "x").id == music.choose("nonsense", [], "x").id == "d"


def test_a_track_that_is_not_there_is_never_chosen(shelf):
    a, gone = _track("a", "tense"), _track("gone", "tense")
    shelf(a, gone)
    gone.path.unlink()
    assert {music.choose("tense", [], str(n)).id for n in range(20)} == {"a"}
    a.path.unlink()
    assert music.choose("tense", [], "x") is None


def test_the_credit_is_the_played_tracks_and_code_writes_it(shelf):
    a, b = _track("a", "tense"), _track("b", "sly", edited=True)
    shelf(a, b)
    page = ROOT + '<audio src="assets/sfx/a.mp3"><audio id="bgm" src="assets/music/b.mp3" data-volume="0.4">'
    assert music.used(page) == b
    wrong = "Hello.\n\nMusic: Sascha Ende, ende.app (CC BY 4.0)\n\n#medspa"
    assert music.credited(wrong, page) == "Hello.\n\n#medspa\n\nMusic: B by Someone, x.example (edited). CC BY 4.0"
    assert music.credited(music.credited(wrong, page), page).count("Music:") == 1
    assert music.credited(wrong, ROOT) == "Hello.\n\n#medspa"  # no music, no credit
    assert music.credited("", page) == ""  # an empty caption is still seen as empty


def test_missing_music_is_put_in_and_the_narrator_is_heard_over_it(shelf):
    a = _track("a", "tense")
    shelf(a)
    page = music.settle(ROOT + "</div>", a, narrated=False)
    assert music.used(page) == a and 'data-duration="20"' in page.split("<audio")[1] and 'data-volume="0.45"' in page
    assert page.startswith(ROOT)
    assert music.settle(page, a, narrated=False) == page
    loud = ROOT + ('<audio src="assets/music/a.mp3" data-volume="0.45"><audio src="assets/music/a.mp3" data-volume="0.1">'
                   '<audio src="assets/music/a.mp3"><audio src="assets/voice/00.wav" data-volume="1">')
    quiet = music.settle(loud, a, narrated=True)
    assert [v.split('"')[0] for v in quiet.split('data-volume="')[1:]] == ["0.14", "0.1", "0.14", "1"]


def test_the_sheet_names_one_track_and_its_level():
    track = _track("a", "tense", beats=(3.2, 6.4))
    assert "`assets/music/a.mp3`" in music.sheet(track, False) and '"0.45"' in music.sheet(track, False)
    assert '"0.14"' in music.sheet(track, True) and "3.2, 6.4 s" in music.sheet(track, True)
    assert "0.60 s" in music.sheet(_track("a", "tense"), False)


def test_a_reel_gets_its_moods_track_and_remembers_it(shelf, monkeypatch, tmp_path, services):
    from engine.knowledge import load_knowledge_base
    from engine.models import Idea

    a, b = _track("a", "tense"), _track("b", "tense")
    shelf(a, b)
    skill = tmp_path / "skill"
    skill.mkdir()
    monkeypatch.setattr(brag_agent, "skill_sources", lambda: {
        n: brag_agent.STYLE_SKILL if n == "brin-reel-style" else skill for n in brag_agent.SKILLS})
    board = {"message": "m", "hero_moment": "h", "narrator": "none", "mood": "tense", "sound": "s", "avoid": "x",
             "scenes": [fc.scene(0, 3, "hook"), fc.scene(3, 20, "sign-off")]}
    monkeypatch.setattr(director, "storyboard", lambda *args, **kwargs: board)
    monkeypatch.setattr(brag_agent.openings, "openings", lambda *args, **kwargs: [])
    seen = {}

    def runner(workspace, limits, env, model, on_log, gate, prompt):
        seen["tracks"] = [p.name for p in (workspace / "reel/assets/music").glob("*")]
        seen["sheet"] = (workspace / "MUSIC.md").read_text(encoding="utf-8")
        seen["board"] = (workspace / "STORYBOARD.md").read_text(encoding="utf-8")
        (workspace / "reel/index.html").write_text(ROOT + "</div>", encoding="utf-8")
        return brag_agent.SessionResult(cost_usd=1.0)

    recent = [RecentPost("Last", "image", None, "", "", (), "", music="b"), RecentPost("Before", "reel", None, "", "", (), "", music="a")]
    idea = Idea(title="t", format="reel", stream="PP-01", hook="h", angle="a", cta="c")
    kb = load_knowledge_base(services.settings.knowledge_base_path)
    made = brag_agent.make_reel(None, kb, idea, tmp_path / "ws", date(2027, 1, 4), {}, 1.0, {}, runner=runner, recent=recent,
                                gate=lambda reel: ["check: broken"])
    assert seen["tracks"] == ["b.mp3"] and "b.mp3" in seen["sheet"]  # an image plays nothing, so only the reel's track rests
    assert "**Music:** tense" in seen["board"]
    assert "[music] B (tense)" in made.notes
    assert music.used((tmp_path / "ws/reel/index.html").read_text(encoding="utf-8")) == b
    outcome = brag_agent.ReelOutcome("passed", folder=tmp_path / "ws/reel", notes=["[narrator] heart: Hi."])
    assert brag_agent.heard(outcome) == {"music": "b", "narrated": True}


def test_the_director_hears_what_the_last_reels_sounded_like(shelf):
    shelf(_track("a", "tense"), _track("b", "grand"))
    recent = [RecentPost("1", "reel", None, "", "", (), "", music="b", narrated=True), RecentPost("2", "image", None, "", "", (), ""),
              RecentPost("3", "reel", None, "", "", (), "", music="a")]
    told = director.heard_lately(recent, voice=True)
    assert "newest first: grand, tense" in told and "told 1 of the last 2 reels" in told
    assert "narrator" not in director.heard_lately(recent, voice=False) and director.heard_lately([], voice=True) == ""
    board = {"scenes": [fc.scene(0, 3, "hook"), fc.scene(3, 16), fc.scene(16, 20, "sign-off", "Try")], "narrator": "none"}
    assert "a reel has music: choose its mood" in director.board_problems({**board, "mood": "none"}, [])
    assert not any("mood" in p for p in director.board_problems({**board, "mood": "sly"}, []))


def test_ideas_are_planned_for_a_narrator_only_when_one_can_speak():
    assert "No voiceover." in director.concepts_system() and "narrator" not in director.concepts_system().split("What can be made")[1]
    assert "about half of the reels" in director.concepts_system(voice=True) and "No voiceover." not in director.concepts_system(True)


def test_the_ideas_step_asks_for_narrated_ideas_when_the_setting_is_on(services):
    from engine.knowledge import load_knowledge_base
    from engine.llm import Claude

    kb = load_knowledge_base(services.settings.knowledge_base_path)
    for voice in (True, False):
        fake = fc.FakeClient(concepts=lambda k: fc.answer({"truths": ["t"], "concepts": [fc.concept("A")]}))
        director.concepts(Claude(services, client=fake), kb, [], [], [], ["creative"], 1, [], voice=voice)
        assert ("about half of the reels" in str(fake.calls[0]["system"])) == voice


def test_the_library_file_is_plain_data():
    raw = json.loads(Path(music.LIBRARY).read_text(encoding="utf-8"))
    assert set(raw) == {"tracks"}
