"""The narrator (30 Dec 2026): recorded first, the scenes stretched to it, on screen for whoever watches on mute, and never
a reason to lose a reel."""

from pathlib import Path

import pytest

from engine.config import Settings
from engine.content import brag_agent, director, narration
from engine.content.narration import Line
from tests import fake_claude as fc


def _board(*voices, narrator="george", lengths=(3, 4, 10, 3)):
    scenes, at = [], 0.0
    for n, voice in enumerate(voices):
        job = "hook" if n == 0 else "sign-off" if n == len(voices) - 1 else "escalation"
        scenes.append(fc.scene(at, at + lengths[n], job, voice=voice))
        at += lengths[n]
    return {"message": "m", "hero_moment": "h", "scenes": scenes, "narrator": narrator, "sound": "s", "avoid": "a"}


def test_scenes_stretch_to_what_is_said_and_follow_each_other():
    board, lines = narration.fit(_board("Shy.", "She circles the phone.", "", "She stays."), [1.0, 6.0, 0.0, 1.2])
    times = [(s["from"], s["to"]) for s in board["scenes"]]
    assert times == [(0.0, 3.0), (3.0, 9.65), (9.65, 19.65), (19.65, 22.65)]  # only the second was too short for its line
    assert [(x.file, x.start, x.seconds) for x in lines] == [("00.wav", 0.25, 1.0), ("01.wav", 3.25, 6.0), ("03.wav", 19.9, 1.2)]


def test_a_film_that_grows_too_long_gives_up_its_spare_time_first_and_is_silent_if_that_is_not_enough():
    board, lines = narration.fit(_board("a", "b", "", "d"), [4.0, 9.0, 0.0, 7.5])
    assert board["scenes"][-1]["to"] == pytest.approx(32.0, abs=0.05)
    for scene, line in zip([board["scenes"][n] for n in (0, 1, 3)], lines, strict=True):
        assert scene["from"] < line.start and line.start + line.seconds < scene["to"]
    assert narration.fit(_board("a", "b", "", "d"), [12.0, 12.0, 0.0, 9.0]) is None


def test_every_spoken_line_is_in_the_film_and_on_screen():
    lines = [Line("00.wav", "She circles the phone.", 0.2, 2), Line("01.wav", "It\u2019s Tuesday, again.", 3, 1)]
    page = '<audio src="assets/voice/00.wav">'
    found = narration.problems(page, ["She circles", "the phone.", "It's Tuesday"], lines)
    assert found == ["01.wav is not in the film (VOICE.md says where)",
                     'the narrator says "It\u2019s Tuesday, again." but it is not on screen word for word']


def _speaks(monkeypatch, returncode=0):
    ran = []

    def run(command, cwd, timeout, extra_env=None):
        ran.append((command, extra_env))
        if "ffprobe" in command:
            return narration_result(0, "2.5\n")
        ran[-1] += (Path(command[command.index("--text-file") + 1]).read_text(encoding="utf-8"),)
        if returncode == 0:
            Path(command[command.index("--output") + 1]).write_bytes(b"wav")
        return narration_result(returncode, "")

    monkeypatch.setattr(narration, "_run", run)
    return ran


def narration_result(code, out):
    import subprocess

    return subprocess.CompletedProcess([], code, out, "no model")


def test_each_line_is_said_in_the_chosen_voice(monkeypatch, tmp_path):
    monkeypatch.setenv("HYPERFRAMES_PYTHON", "/opt/kokoro/bin/python")
    ran = _speaks(monkeypatch)
    assert narration.record(_board("Shy.", "", "- \"Hello\"?", "End."), tmp_path / "v", "hyperframes") == [2.5, 0.0, 2.5, 2.5]
    said = [r for r in ran if "tts" in r[0]]
    assert [r[2] for r in said] == ["Shy.", "- \"Hello\"?", "End."] and all("bm_george" in r[0] for r in said)
    assert said[0][1] == {"HYPERFRAMES_PYTHON": "/opt/kokoro/bin/python"}
    assert sorted(p.name for p in (tmp_path / "v").iterdir()) == ["00.wav", "02.wav", "03.wav"]


def test_a_reel_is_made_without_a_voice_when_it_cannot_speak(monkeypatch, tmp_path):
    _speaks(monkeypatch, returncode=1)
    board, voice = brag_agent.give_voice(_board("Shy.", "", "", "End."), tmp_path / "v", "hyperframes")
    assert voice is None and board["narrator"] == "none" and not any(s["voice"] for s in board["scenes"])

    def broken(*a, **k):
        raise narration.RenderError("no such program")

    monkeypatch.setattr(narration, "_run", broken)
    assert narration.record(_board("Shy.", "", "", "End."), tmp_path / "v", "hyperframes") is None
    silent = _board("", "", "", "", narrator="none")
    assert brag_agent.give_voice(silent, tmp_path / "v", "hyperframes") == (silent, None)
    assert brag_agent.give_voice(None, tmp_path / "v", "hyperframes") == (None, None)


def test_the_builder_gets_the_recordings_and_code_holds_the_film_to_them(monkeypatch, tmp_path, services):
    from datetime import date

    from engine.knowledge import load_knowledge_base
    from engine.models import Idea

    _speaks(monkeypatch)
    skill = tmp_path / "skill"
    skill.mkdir()
    sources = {n: brag_agent.STYLE_SKILL if n == "brin-reel-style" else skill for n in brag_agent.SKILLS}
    monkeypatch.setattr(brag_agent, "skill_sources", lambda: sources)
    board, voice = brag_agent.give_voice(_board("Shy.", "", "", "She stays."), tmp_path / "v", "hyperframes")
    ws, idea = tmp_path / "ws", Idea(title="t", format="reel", stream="PP-01", hook="h", angle="a", cta="c")
    brag_agent.prepare(ws, load_knowledge_base(services.settings.knowledge_base_path), idea, date(2026, 12, 30), board=board, voice=voice)
    assert (ws / "reel/assets/voice/00.wav").is_file() and "| assets/voice/03.wav |" in (ws / "VOICE.md").read_text(encoding="utf-8")
    assert "**The narrator says:** She stays." in (ws / "STORYBOARD.md").read_text(encoding="utf-8")
    assert [p[:19] for p in brag_agent.locks_report(ws / "reel")][:2] == ["voice: 00.wav is no", "voice: 03.wav is no"]


def test_the_directors_lines_are_held_to_the_brand_and_to_the_time():
    fine = _board("Shy.", "She circles the phone.", "", "She stays.")
    assert director.board_problems(fine, []) == []
    assert any("may not say" in p for p in director.board_problems(_board("Our AI answers.", "", "", "End."), []))
    assert any("words for 20 s: at most 42" in p for p in director.board_problems(_board("word " * 50, "", "", "End."), []))


def test_a_narration_that_is_not_one_story_is_rewritten_but_never_costs_the_plan(services):
    """Kenneth, 30 Dec 2026, on the first narrated film: "lacked the connecting structure"."""
    from engine.knowledge import load_knowledge_base
    from engine.llm import Claude
    from engine.models import Idea

    kb = load_knowledge_base(services.settings.knowledge_base_path)
    idea = Idea(title="t", format="reel", stream="PP-01", hook="h", angle="a", cta="c")
    listed, story = _board("Shy.", "Very nearly.", "", "She stays."), _board("She wants to call.", "But it beeps.", "", "So she stays.")

    def plan(boards, listen):
        fake = fc.FakeClient(board=[fc.answer(b) for b in boards], listen=listen)
        return director.storyboard(Claude(services, client=fake), kb, idea, [], "F", voice=True), fake

    def strict(kw):
        good = "But it beeps." in kw["messages"][0]["content"]
        # a quote nobody spoke counts as unsaid, like an empty one
        return fc.listen_follows(kw) if good else fc.listen_follows(kw, ["Why now?"], wants="", stopped_by="she is afraid")

    board, fake = plan([listed, story], strict)
    assert board == story and "never says what they want, what stops them. Why now?" in fake.calls[2]["messages"][0]["content"]
    assert fake.calls[1]["messages"][0]["content"] == "Shy.\nVery nearly.\nShe stays."  # the lines alone, nothing of the plan
    assert plan([listed, listed], strict)[0] == listed  # still a sound plan: used as it is
    silent = {**listed, "narrator": "none"}
    assert plan([silent], strict)[0] == silent  # nothing to listen to


def test_the_director_is_told_about_voices_only_when_there_is_one(services):
    from engine.knowledge import load_knowledge_base
    from engine.llm import Claude
    from engine.models import Idea

    kb = load_knowledge_base(services.settings.knowledge_base_path)
    idea = Idea(title="t", format="reel", stream="PP-01", hook="h", angle="a", cta="c")
    for voice, still, told in ((True, False, True), (False, False, False), (True, True, False)):
        fake = fc.FakeClient()
        director.storyboard(Claude(services, client=fake), kb, idea, [], "F", still=still, voice=voice)
        assert ("george: a slow, serious British man" in fake.calls[0]["system"]) is told
    assert Settings.from_env({"BRAG_VOICE_ENABLED": "1"}).brag_voice and not Settings.from_env({}).brag_voice
