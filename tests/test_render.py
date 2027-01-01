"""Phase 3: template fill, render and automatic QA. The HyperFrames CLI and ffprobe are tests/fake_hyperframes.py,
except in the opt-in real render test (RUN_RENDER_TESTS=1), and in CI's image job, which renders for real."""

import json
import os
import re
import shutil
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, inspect, select

from engine.config import Settings
from engine.content import render as rd
from engine.content.flow import MAX_RENDER_ATTEMPTS, RENDER_STUCK_AFTER, process_picks, process_renders
from engine.content.render import HyperframesRenderer, Rendered, RenderError, check_problems, prepare, probe_problems
from engine.content.templates import THREE_THINGS, read_slots
from engine.models import FAILED, RENDERED, RENDERING, SCRIPTED, Notice, Piece
from tests.test_content import NOW, client, content_services, piece, seed_pick  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
FAKE = Path(__file__).with_name("fake_hyperframes.py")
FAKE_CLI = f"{Path(sys.executable).as_posix()} {FAKE.as_posix()}"
GOOD_PROBE = {"streams": [{"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "pix_fmt": "yuv420p"},
                          {"codec_type": "audio", "codec_name": "aac"}], "format": {"duration": "28.3", "size": "1000"}}


# ---------------------------------------------------------------- the day's text in a copy of the template


def test_the_days_text_is_written_into_a_copy_and_nowhere_else(tmp_path):
    values = {"q1": "Can I take <ibuprofen> & retinol?", "rule1": "No medical advice, it's firm."}
    original = (THREE_THINGS.folder / "index.html").read_bytes()
    project = prepare(THREE_THINGS, values, tmp_path)
    assert (THREE_THINGS.folder / "index.html").read_bytes() == original  # the template itself is untouched
    assert sorted(p.name for p in project.iterdir()) == ["assets", "hyperframes.json", "index.html", "meta.json",
                                                         "package.json"]  # no renders, previews or caches
    page = (project / "index.html").read_text(encoding="utf-8")
    shown = page.split("<body", 1)[1]
    assert shown.count(">Can I take &lt;ibuprofen&gt; &amp; retinol?<") == 2  # the hook and the card, escaped
    assert shown.count(">No medical advice, it's firm.<") == 2  # the rule and the stack
    attribute = page.split("data-composition-variables='", 1)[1].split("'", 1)[0]  # a raw ' would end it early
    assert "it&#x27;s firm." in attribute and attribute.endswith("]")
    slots = read_slots.__wrapped__(project / "index.html")  # the declared defaults now hold the day's text
    assert slots["q1"].default == values["q1"] and slots["rule1"].default == values["rule1"]
    assert slots["a1"].default == THREE_THINGS.slots["a1"].default  # what was not given is left as it was
    assert json.loads((tmp_path / "variables.json").read_text(encoding="utf-8")) == values


def test_a_value_for_a_slot_the_template_lacks_is_refused(tmp_path):
    with pytest.raises(ValueError, match="no slot for: price"):
        prepare(THREE_THINGS, {"price": "$99"}, tmp_path)


def test_the_template_reads_its_length_from_the_composition():
    assert THREE_THINGS.duration == 28.3


# ---------------------------------------------------------------- what the check and the probe decide


def finding(section_code, severity, selector="#x"):
    return {"code": section_code, "severity": severity, "selector": selector, "message": "m"}


def test_check_errors_and_new_layout_warnings_stop_a_piece():
    report = {
        "ok": False,
        "lint": {"findings": [finding("timeline_track_too_dense", "warning", "[data-composition-id]")]},
        "layout": {"findings": [finding("outside_safe_zone", "warning", "span.clock"),  # reviewed: mid-lift
                                finding("text_overflow", "warning", "#r1-text")]},
        "craft": {"findings": [finding("line_unread", "warning", "#hook-text")]},
        "runtime": {"findings": [finding("script_error", "error", "")]},
    }
    problems, notes = check_problems(report, THREE_THINGS)
    assert problems == ["layout text_overflow #r1-text: m", "runtime script_error: m"]
    assert notes == ["craft line_unread #hook-text: m"]
    assert check_problems({"ok": False}, THREE_THINGS) == (["The check failed without naming a finding."], [])


def test_the_probe_holds_the_video_to_the_template_and_the_poster():
    assert probe_problems(GOOD_PROBE, THREE_THINGS, 1000) == []
    only_pixels = json.loads(json.dumps(GOOD_PROBE))
    only_pixels["streams"][0]["pix_fmt"] = "yuv444p"  # plays nowhere on phones
    assert probe_problems(only_pixels, THREE_THINGS, 1000) == ["The video is h264 yuv444p, not h264 yuv420p."]
    bad = {"streams": [{"codec_type": "video", "codec_name": "hevc", "width": 1920, "height": 1080, "pix_fmt": "yuv444p"}],
           "format": {"duration": "24.5"}}
    problems = " ".join(probe_problems(bad, THREE_THINGS, 200 * 1048576))
    for expected in ("1920x1080, not 1080x1920", "hevc yuv444p", "no AAC sound track", "lasts 24.50 s; the template lasts 28.30",
                     "200 MB; the most is 100 MB"):
        assert expected in problems


# ---------------------------------------------------------------- the renderer, with a stand-in CLI


@pytest.fixture
def fake_env(tmp_path, monkeypatch):
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_LOG", str(log))
    for name in ("FAKE_CHECK", "FAKE_RENDER_FAIL", "FAKE_RENDER_SLEEP", "FAKE_PROBE", "FAKE_DURATION", "FAKE_SNAPSHOT_FAIL",
                 "FAKE_FFMPEG_FAIL", "FAKE_LOUDNESS"):
        monkeypatch.delenv(name, raising=False)
    return lambda: [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def renderer():
    # The stand-in's switches are passed on purpose: nothing else from the environment reaches the CLI.
    switches = {k: v for k, v in os.environ.items() if k.startswith("FAKE_")}
    return HyperframesRenderer(command=FAKE_CLI, workers=3, ffprobe=FAKE_CLI, ffmpeg=FAKE_CLI, extra_env=switches)


def test_a_quiet_reel_is_raised_and_its_picture_is_not_touched(tmp_path, fake_env):
    out = tmp_path / "piece.mp4"
    result = renderer()(THREE_THINGS, {}, out, tmp_path / "work")
    _, _, heard, raised, again, _ = (c["args"] for c in fake_env())
    assert heard[heard.index("-i") + 1] == str(out) and again[again.index("-i") + 1] == raised[-1]
    assert raised[raised.index("-c:v") + 1] == "copy" and "volume=8.40dB," in raised[raised.index("-af") + 1]  # -22.4 to -14
    assert "Sound raised from -22.4 to -14.1 LUFS." in result.notes
    assert out.read_bytes().startswith(b"not really a jpg") and result.sha256 == rd.sha256(out)  # the raised one is posted
    assert not (tmp_path / "work" / "louder.mp4").exists()


@pytest.mark.parametrize("loudness,wanted", [
    ("-22.6 -1.5", "volume=7.00dB,"),  # sharp sounds: pressed down 7 dB at most, so it stays a little quieter
    ("-9.0 -0.1", "volume=-5.00dB,"),  # too loud is put right too
    ("-14.6 -3.0", None), ("-70.0 -60.0", None), ("-inf -inf", None), ("quiet please", None)])
def test_how_far_a_reel_is_raised(tmp_path, fake_env, monkeypatch, loudness, wanted):
    monkeypatch.setenv("FAKE_LOUDNESS", loudness)
    out = tmp_path / "piece.mp4"
    result = renderer()(THREE_THINGS, {}, out, tmp_path / "work")
    raised = [c["args"][c["args"].index("-af") + 1] for c in fake_env() if "-af" in c["args"] and "-c:v" in c["args"]]
    assert result.problems == [] and out.is_file()
    assert raised[0].startswith(wanted) if wanted else raised == []


@pytest.mark.parametrize("how", ["1", "partial"])
def test_a_reel_is_kept_as_it_was_when_its_sound_cannot_be_raised(tmp_path, fake_env, monkeypatch, how):
    monkeypatch.setenv("FAKE_FFMPEG_FAIL", how)
    out = tmp_path / "piece.mp4"
    result = renderer()(THREE_THINGS, {}, out, tmp_path / "work")
    assert result.problems == [] and out.read_bytes().startswith(b"not really a video")
    assert any(n.startswith("The sound was left as it is: Invalid data") for n in result.notes)
    gone = HyperframesRenderer(command=FAKE_CLI, ffprobe=FAKE_CLI, ffmpeg="no-such-ffmpeg", extra_env=renderer().extra_env)
    result = gone(THREE_THINGS, {}, tmp_path / "b.mp4", tmp_path / "work-b")
    assert result.problems == [] and any("Could not run no-such-ffmpeg" in n for n in result.notes)


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="CI's test machine has no ffmpeg")
def test_a_real_video_comes_out_loud_with_the_same_frames(tmp_path):
    import subprocess

    out = tmp_path / "quiet.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x568:rate=30:duration=6", "-f", "lavfi", "-i",
                    "sine=frequency=330:duration=6", "-af", "volume=-6dB", "-pix_fmt", "yuv420p", "-c:a", "aac", str(out)], check=True)

    def frames():
        return subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-map", "0:v:0", "-f", "framemd5", "-"], check=True,
                              capture_output=True, text=True).stdout

    real, before = HyperframesRenderer(), frames()
    assert real._loudness(tmp_path, out)[0] < -20
    assert real._louder(tmp_path, out, tmp_path).startswith("Sound raised from -2")
    level, peak = real._loudness(tmp_path, out)
    assert -15 < level < -13 and peak < -1 and frames() == before


def test_a_render_runs_check_render_and_probe_on_the_copy(tmp_path, fake_env, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@db/engine")
    out = tmp_path / "out" / "piece-1.mp4"
    result = renderer()(THREE_THINGS, {"q1": "Is Botox safe while I'm pregnant?"}, out, tmp_path / "work")
    assert result.problems == [] and out.is_file() and result.sha256 == rd.sha256(out)
    check, render, *sound, probe = fake_env()
    project = str((tmp_path / "work" / "project").resolve())
    # the platforms we post to: Instagram and Facebook reels (not TikTok, whose rail pushed reels off centre)
    assert check["args"] == ["check", ".", "--json", "--safe-zone=reels"] and Path(check["cwd"]).resolve() == Path(project)
    assert render["args"][:3] == ["render", ".", "--output"] and Path(render["cwd"]).resolve() == Path(project)
    for flag in ("--strict-variables", "--strict"):
        assert flag in render["args"]
    assert render["args"][render["args"].index("--variables-file") + 1] == str(tmp_path / "work" / "variables.json")
    assert render["args"][render["args"].index("--workers") + 1] == "3"
    assert probe["args"][:2] == ["-v", "error"] and probe["args"][-1] == str(out)
    assert all(call["telemetry_off"] for call in (check, render, *sound, probe))  # no usage reports from the server
    assert all(call["secrets"] == [] for call in (check, render, *sound, probe))  # no keys or database address for npm code


def test_a_relative_output_path_lands_where_it_was_asked(tmp_path, fake_env, monkeypatch):
    """The CLI runs inside the project copy; a relative path must not be read from there (RENDERS_DIR=renders)."""
    monkeypatch.chdir(tmp_path)
    out = Path("renders") / "piece-1.mp4"
    result = renderer()(THREE_THINGS, {}, out, Path("work"))
    assert result.problems == [] and (tmp_path / "renders" / "piece-1.mp4").is_file()
    assert result.path == (tmp_path / "renders" / "piece-1.mp4").resolve()


def test_a_check_that_could_not_run_its_browser_is_a_render_error(tmp_path, fake_env, monkeypatch):
    """The machine's trouble, worth the one more try, not the piece's: a QA failure would lose the day."""
    for report in ({"ok": False, "browserSkipped": True},
                   {"ok": False, "runtime": {"findings": [finding("check_deadline", "error", "index.html")]}}):
        monkeypatch.setenv("FAKE_CHECK", json.dumps(report))
        with pytest.raises(RenderError, match="could not run its browser"):
            renderer()(THREE_THINGS, {}, tmp_path / "p.mp4", tmp_path / "w")
        monkeypatch.delenv("FAKE_CHECK")
        (tmp_path / "w").rename(tmp_path / f"w-{report.get('browserSkipped', 'code')}")


def test_an_unreadable_probe_is_a_render_error(tmp_path, fake_env, monkeypatch):
    for probe in ("not json", json.dumps({"format": {"duration": "N/A"}})):
        monkeypatch.setenv("FAKE_PROBE", probe)
        work = tmp_path / f"w{len(probe)}"
        with pytest.raises(RenderError, match="ffprobe gave no readable answer"):
            renderer()(THREE_THINGS, {}, tmp_path / "p.mp4", work)


def test_a_timeout_stops_everything_the_command_started(tmp_path):
    """A command that starts a long-lived child (as the CLI starts Chrome) is stopped with all it started, on time."""
    import time

    script = tmp_path / "spawner.py"
    script.write_text("import subprocess, sys, time\n"
                      "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])\n"
                      "time.sleep(60)\n", encoding="utf-8")
    started = time.monotonic()
    with pytest.raises(RenderError, match="took longer than 1 seconds; it and everything it started were stopped"):
        rd._run([sys.executable, str(script)], tmp_path, 1)
    assert time.monotonic() - started < 15  # not held until the grandchild's 20 s run out


def test_a_configured_command_is_found_and_unquoted():
    parts = rd.command_line(f'"{Path(sys.executable).as_posix()}" -c "print(1)"')
    assert Path(parts[0]).resolve() == Path(sys.executable).resolve() and '"' not in parts[0]
    assert Path(rd.command_line("python --version")[0]).is_absolute()  # found on PATH, e.g. npx.cmd on Windows


def test_a_check_problem_stops_before_anything_is_rendered(tmp_path, fake_env, monkeypatch):
    monkeypatch.setenv("FAKE_CHECK", json.dumps({"ok": False, "layout": {"findings": [finding("text_overflow", "warning")]}}))
    out = tmp_path / "piece.mp4"
    result = renderer()(THREE_THINGS, {}, out, tmp_path / "work")
    assert result.problems == ["layout text_overflow #x: m"] and not out.exists()
    assert [c["args"][0] for c in fake_env()] == ["check"]


def test_a_wrong_video_is_a_qa_problem(tmp_path, fake_env, monkeypatch):
    monkeypatch.setenv("FAKE_DURATION", "12.0")
    result = renderer()(THREE_THINGS, {}, tmp_path / "piece.mp4", tmp_path / "work")
    assert result.problems == ["The video lasts 12.00 s; the template lasts 28.30 s."]


def test_a_crash_a_timeout_or_no_report_is_a_render_error(tmp_path, fake_env, monkeypatch):
    monkeypatch.setenv("FAKE_RENDER_FAIL", "1")
    with pytest.raises(RenderError, match="(?s)exit 3.*Chrome crashed"):
        renderer()(THREE_THINGS, {}, tmp_path / "a.mp4", tmp_path / "w1")
    monkeypatch.setenv("FAKE_RENDER_FAIL", "partial")  # a crash that leaves half a file is still a crash
    with pytest.raises(RenderError, match="exit 3"):
        renderer()(THREE_THINGS, {}, tmp_path / "half.mp4", tmp_path / "w0")
    monkeypatch.delenv("FAKE_RENDER_FAIL")
    monkeypatch.setenv("FAKE_RENDER_SLEEP", "5")
    monkeypatch.setattr(rd, "RENDER_TIMEOUT_S", 1)
    with pytest.raises(RenderError, match="took longer than"):
        renderer()(THREE_THINGS, {}, tmp_path / "b.mp4", tmp_path / "w2")
    monkeypatch.setenv("FAKE_CHECK", "not json")
    with pytest.raises(RenderError, match="The check gave no report"):
        renderer()(THREE_THINGS, {}, tmp_path / "c.mp4", tmp_path / "w3")
    with pytest.raises(RenderError, match="Could not run"):
        HyperframesRenderer(command="no-such-hyperframes-binary")(THREE_THINGS, {}, tmp_path / "d.mp4", tmp_path / "w4")


# ---------------------------------------------------------------- an image: one still, as a JPG


def test_an_image_is_one_still_made_a_jpg(tmp_path, fake_env):
    from engine.content.templates import CHAT_CARD

    out = tmp_path / "out" / "piece-1-1.jpg"
    renderer = HyperframesRenderer(command=FAKE_CLI, ffprobe=FAKE_CLI, extra_env={"FAKE_LOG": os.environ["FAKE_LOG"]})
    renderer.ffmpeg = FAKE_CLI
    result = renderer(CHAT_CARD, {"q1": "Is Botox safe while I'm pregnant?"}, out, tmp_path / "work")
    assert result.problems == [] and out.is_file()
    check, snapshot, convert, probe = fake_env()
    assert check["args"][0] == "check" and "render" not in [c["args"][0] for c in fake_env()]  # no video for an image
    assert snapshot["args"][:5] == ["snapshot", ".", "--at", "0.5", "--no-end"] and "--json" in snapshot["args"]
    assert convert["args"][:4] == ["-v", "error", "-y", "-i"] and convert["args"][-1] == str(out)
    assert probe["args"][-1] == str(out)


def test_an_image_that_is_not_a_4_5_jpg_is_stopped(tmp_path, fake_env, monkeypatch):
    from engine.content.templates import CHAT_CARD

    monkeypatch.setenv("FAKE_PROBE", json.dumps({"streams": [{"codec_type": "video", "codec_name": "png", "width": 1080,
                                                               "height": 1920}], "format": {"size": "1"}}))
    renderer = HyperframesRenderer(command=FAKE_CLI, ffprobe=FAKE_CLI,
                                   extra_env={k: v for k, v in os.environ.items() if k.startswith("FAKE_")})
    renderer.ffmpeg = FAKE_CLI
    result = renderer(CHAT_CARD, {}, tmp_path / "p.jpg", tmp_path / "w")
    assert result.problems == ["The picture is 1080x1920, not 1080x1350.",
                               "The picture is png, not a JPG (Instagram takes only JPG)."]


def test_a_picture_that_was_not_taken_is_a_render_error(tmp_path, fake_env, monkeypatch):
    from engine.content.templates import CHAT_CARD

    monkeypatch.setenv("FAKE_SNAPSHOT_FAIL", "1")
    renderer = HyperframesRenderer(command=FAKE_CLI, ffprobe=FAKE_CLI,
                                   extra_env={k: v for k, v in os.environ.items() if k.startswith("FAKE_")})
    renderer.ffmpeg = FAKE_CLI
    with pytest.raises(RenderError, match="(?s)The picture was not taken.*Chrome did not start"):
        renderer(CHAT_CARD, {}, tmp_path / "p.jpg", tmp_path / "w")
    monkeypatch.setenv("FAKE_SNAPSHOT_FAIL", "late")  # it wrote a picture, then failed: the picture is not trusted
    renderer.extra_env = {k: v for k, v in os.environ.items() if k.startswith("FAKE_")}
    with pytest.raises(RenderError, match="(?s)The picture was not taken.*crashed after the capture"):
        renderer(CHAT_CARD, {}, tmp_path / "p2.jpg", tmp_path / "w2")


def test_a_picture_that_cannot_be_made_a_jpg_is_a_render_error(tmp_path, fake_env, monkeypatch):
    from engine.content.templates import CHAT_CARD

    monkeypatch.setenv("FAKE_FFMPEG_FAIL", "1")
    renderer = HyperframesRenderer(command=FAKE_CLI, ffprobe=FAKE_CLI,
                                   extra_env={k: v for k, v in os.environ.items() if k.startswith("FAKE_")})
    renderer.ffmpeg = FAKE_CLI
    with pytest.raises(RenderError, match="(?s)could not be made a JPG.*Invalid data"):
        renderer(CHAT_CARD, {}, tmp_path / "p.jpg", tmp_path / "w")


def test_the_image_template_declares_what_the_engine_needs():
    from engine.content.templates import CHAT_CARD, IMAGE_TEMPLATES, MONDAY_MORNING, PAIN_POINT_CARD, THREE_THINGS_CARD

    assert IMAGE_TEMPLATES[:4] == [CHAT_CARD, THREE_THINGS_CARD, PAIN_POINT_CARD, MONDAY_MORNING]
    assert all(t.extension == ".jpg" and t.still_at == 0.5 for t in IMAGE_TEMPLATES)
    assert (PAIN_POINT_CARD.scenes, set(PAIN_POINT_CARD.slots)) == (0, {"pain", "detail", "fix", "cta", "url"})
    assert (THREE_THINGS_CARD.height, THREE_THINGS_CARD.scenes) == (1350, 3)
    assert set(THREE_THINGS_CARD.slots) == {"closing", "rule1", "q1", "rule2", "q2", "rule3", "q3", "cta", "url"}
    for template in IMAGE_TEMPLATES:
        page = (template.folder / "index.html").read_text(encoding="utf-8")
        assert 'data-width="1080" data-height="1350"' in page and not re.search(r"""(?:src|href)=["']https?://""", page)
    assert (CHAT_CARD.width, CHAT_CARD.height, CHAT_CARD.scenes, CHAT_CARD.still_at) == (1080, 1350, 1, 0.5)
    assert set(CHAT_CARD.slots) == {"time", "q1", "a1", "tag1", "rule1", "cta", "url"}
    page = (CHAT_CARD.folder / "index.html").read_text(encoding="utf-8")
    assert 'data-width="1080" data-height="1350"' in page
    assert not re.search(r"""(?:src|href)=["']https?://""", page)


# ---------------------------------------------------------------- the worker step


class FakeRenderer:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes) or ["ok"]
        self.calls = []

    def __call__(self, template, values, out, work):
        self.calls.append(values)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"half a vid")  # what a crash can leave behind
            raise outcome
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"video")
        problems = [] if outcome == "ok" else [outcome]
        return Rendered(out, sha256="ab" * 32, problems=problems, notes=["craft line_unread #hook-text: m"],
                        probe={"format": {"duration": "28.3"}})


@pytest.fixture
def scripted(content_services, session, tmp_path):  # noqa: F811
    content_services.settings.renders_dir = tmp_path / "renders"
    seed_pick(session)
    process_picks(content_services, client=client(), now=NOW)
    assert piece(session).status == SCRIPTED
    return content_services


def test_a_scripted_piece_is_rendered_with_its_own_text(scripted, session, tmp_path):
    fake = FakeRenderer()
    assert process_renders(scripted, renderer=fake, now=NOW) == ["Piece 1: rendered and through the automatic QA."]
    p = piece(session)
    assert (p.status, p.render_attempts, p.video_sha256) == (RENDERED, 1, "ab" * 32)
    assert Path(p.video_path) == (tmp_path / "renders" / "piece-1-1.mp4").resolve() and Path(p.video_path).is_file()
    assert fake.calls == [json.loads(p.variables)]  # exactly the approved script's values
    assert json.loads(p.qa)["notes"] == ["craft line_unread #hook-text: m"] and p.rendered_at is not None
    again = FakeRenderer()
    assert process_renders(scripted, renderer=again, now=NOW) == [] and again.calls == []  # rendered once


def test_what_the_qa_stops_is_failed_reported_and_removed(scripted, session):
    process_renders(scripted, renderer=FakeRenderer("layout text_overflow #r1-text: m"), now=NOW)
    p = piece(session)
    assert p.status == FAILED and "text_overflow" in p.detail and json.loads(p.qa)["problems"]
    assert not list(scripted.settings.renders_dir.glob("*.mp4"))  # nothing a later step could post
    assert set(session.scalars(select(Notice.key))) == {"piece-failed:1", "piece-failed-detail:1"}
    plain = next(m for m in scripted.mailer.sent if m.subject.startswith("No post made"))
    assert "did not pass the automatic checks" in plain.text and "text_overflow" not in plain.text  # plain words
    detail = next(m for m in scripted.mailer.sent if m.subject.startswith("Technical details"))
    assert "text_overflow #r1-text" in detail.text and detail.to == ["ops@example.test"]


def test_a_broken_render_gets_one_more_try(scripted, session):
    lines = process_renders(scripted, renderer=FakeRenderer(RenderError("Chrome crashed")), now=NOW)
    assert lines == ["Piece 1 will be rendered again: Chrome crashed"]
    assert (piece(session).status, piece(session).render_attempts) == (SCRIPTED, 1)
    assert not list(scripted.settings.renders_dir.glob("*.mp4"))  # half a file is not kept
    process_renders(scripted, renderer=FakeRenderer(RenderError("Chrome crashed again")), now=NOW + timedelta(minutes=5))
    p = piece(session)
    assert (p.status, p.render_attempts) == (FAILED, MAX_RENDER_ATTEMPTS) and "broke twice" in p.detail
    assert scripted.mailer.sent and "could not be made" in scripted.mailer.sent[-1].subject


def test_a_render_bug_fails_the_piece_at_once_and_leaves_no_file(scripted, session):
    process_renders(scripted, renderer=FakeRenderer(ValueError("The template has no slot for: price")), now=NOW)
    assert piece(session).status == FAILED and "no slot for: price" in piece(session).detail
    assert not list(scripted.settings.renders_dir.glob("*.mp4"))


def test_a_stale_render_cannot_undo_the_one_that_replaced_it(scripted, session):
    """Attempt 1 outlives its claim; attempt 2 renders the piece. Attempt 1's crash or result then changes nothing."""
    from engine.content.flow import video_file

    for ending in (RenderError("A's Chrome crashed"), ValueError("A's bug"), "layout text_overflow #x: m", "ok"):
        def overtaken(template, values, out, work, ending=ending):
            p = piece(session)
            p.status, p.render_attempts, p.video_path = RENDERED, 2, str(video_file(scripted, 1, 2))
            session.commit()
            Path(p.video_path).parent.mkdir(parents=True, exist_ok=True)
            Path(p.video_path).write_bytes(b"attempt 2's good video")
            if isinstance(ending, Exception):
                raise ending
            out.write_bytes(b"attempt 1's late video")
            return Rendered(out, sha256="ef" * 32, problems=[] if ending == "ok" else [ending])

        p = piece(session)
        p.status, p.render_attempts, p.video_path = SCRIPTED, 0, None
        session.commit()
        sent = len(scripted.mailer.sent)
        lines = process_renders(scripted, renderer=overtaken, now=NOW)
        assert lines == ["Piece 1: render attempt 1 ended after it was replaced; nothing changed."], ending
        p = piece(session)
        assert (p.status, p.render_attempts) == (RENDERED, 2) and Path(p.video_path).read_bytes() == b"attempt 2's good video"
        assert not video_file(scripted, 1, 1).exists() and len(scripted.mailer.sent) == sent  # no false alarm


def test_a_stale_render_cannot_finish_one_still_in_progress(scripted, session):
    """Attempt 2 is still rendering when attempt 1 returns: only the attempt number tells them apart."""
    def overtaken(template, values, out, work):
        p = piece(session)
        p.render_attempts = 2  # the piece was reset and claimed again; still rendering
        session.commit()
        out.write_bytes(b"attempt 1's late video")
        return Rendered(out, sha256="ef" * 32)

    lines = process_renders(scripted, renderer=overtaken, now=NOW)
    assert lines == ["Piece 1: render attempt 1 ended after it was replaced; nothing changed."]
    p = piece(session)
    assert (p.status, p.render_attempts, p.video_path) == (RENDERING, 2, None)


def test_a_script_ready_too_late_is_not_rendered(scripted, session):
    """Paused for days: a post this late is no longer the day's post, scripted or not."""
    fake = FakeRenderer()
    process_renders(scripted, renderer=fake, now=NOW + timedelta(days=3))
    p = piece(session)
    assert p.status == FAILED and "not made within 3 days" in p.detail and fake.calls == []


def test_a_render_stuck_mid_way_is_tried_again_then_failed(scripted, session):
    p = piece(session)
    started = NOW - RENDER_STUCK_AFTER - timedelta(seconds=1)
    p.status, p.render_attempts, p.updated_at = RENDERING, 1, started
    session.commit()
    fake = FakeRenderer()
    process_renders(scripted, renderer=fake, now=NOW)
    assert piece(session).status == RENDERED and len(fake.calls) == 1  # back to scripted, then rendered
    p = piece(session)
    p.status, p.render_attempts, p.updated_at = RENDERING, MAX_RENDER_ATTEMPTS, started
    session.commit()
    process_renders(scripted, renderer=FakeRenderer(), now=NOW)
    assert piece(session).status == FAILED and "while rendering, twice" in piece(session).detail


def test_a_stuck_render_leaves_no_file(scripted, session):
    from engine.content.flow import video_file

    p = piece(session)
    p.status, p.render_attempts, p.updated_at = RENDERING, MAX_RENDER_ATTEMPTS, NOW - RENDER_STUCK_AFTER - timedelta(seconds=1)
    session.commit()
    left = video_file(scripted, 1, MAX_RENDER_ATTEMPTS)
    left.parent.mkdir(parents=True, exist_ok=True)
    left.write_bytes(b"half a vid")
    process_renders(scripted, renderer=FakeRenderer(), now=NOW)
    assert piece(session).status == FAILED and not left.exists()


def test_a_render_in_progress_is_left_alone(scripted, session):
    p = piece(session)
    p.status, p.render_attempts, p.updated_at = RENDERING, 1, NOW
    session.commit()
    fake = FakeRenderer()
    assert process_renders(scripted, renderer=fake, now=NOW + timedelta(minutes=10)) == [] and fake.calls == []


def test_a_render_that_finishes_after_being_failed_stays_failed(scripted, session):
    def outlived(template, values, out, work):
        p = piece(session)
        p.status = FAILED
        session.commit()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"video")
        return Rendered(out, sha256="cd" * 32)

    assert process_renders(scripted, renderer=outlived, now=NOW) == [
        "Piece 1: render attempt 1 ended after it was replaced; nothing changed."]
    assert piece(session).status == FAILED and piece(session).video_path is None
    assert not list(scripted.settings.renders_dir.glob("*.mp4"))  # its late file is not left behind


def test_a_piece_whose_template_is_gone_is_failed(scripted, session):
    p = piece(session)
    p.template = "retired-template"
    session.commit()
    process_renders(scripted, renderer=FakeRenderer(), now=NOW)
    assert piece(session).status == FAILED and "'retired-template'" in piece(session).detail
    assert "no longer in the engine" in next(m for m in scripted.mailer.sent if m.subject.startswith("No post made")).text


def test_nothing_renders_while_paused_or_switched_off(scripted, session):
    from engine import state

    fake = FakeRenderer()
    state.set_paused(session, True, by="test")
    assert process_renders(scripted, renderer=fake, now=NOW) == []
    state.set_paused(session, False, by="test")
    scripted.settings.content_enabled = False
    assert process_renders(scripted, renderer=fake, now=NOW) == [] and fake.calls == []
    assert piece(session).status == SCRIPTED


def test_two_workers_render_a_piece_once(scripted, session):
    from engine.content.flow import _render

    assert _render(scripted, FakeRenderer(), 1, NOW) is not None
    late = FakeRenderer()
    assert _render(scripted, late, 1, NOW) is None and late.calls == []
    assert session.scalar(select(func.count()).select_from(Piece)) == 1


# ---------------------------------------------------------------- settings, image and wiring


def test_render_settings():
    settings = Settings.from_env({"HYPERFRAMES_CMD": " npx --yes hyperframes@0.10.22 ", "RENDERS_DIR": "/data/renders",
                                  "RENDER_WORKERS": "3"})
    assert (settings.hyperframes_cmd, settings.renders_dir, settings.render_workers) == (
        "npx --yes hyperframes@0.10.22", Path("/data/renders"), 3)
    defaults = Settings.from_env({})
    assert (defaults.hyperframes_cmd, defaults.renders_dir, defaults.render_workers) == ("hyperframes", Path("renders"), 2)


def test_the_image_and_the_templates_pin_the_same_hyperframes():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert f"npm install -g hyperframes@{rd.HYPERFRAMES_VERSION}" in dockerfile
    assert "COPY reels ./reels" in dockerfile and "hyperframes browser ensure" in dockerfile
    for package in ROOT.glob("reels/*/package.json"):
        assert re.search(rf"hyperframes@{re.escape(rd.HYPERFRAMES_VERSION)}\b", package.read_text(encoding="utf-8")), package
    assert "HYPERFRAMES_NO_TELEMETRY=1" in dockerfile


def test_a_template_needs_no_network_to_render():
    page = (THREE_THINGS.folder / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"""(?:src|href)=["']https?://""", page), "a script, style or font loaded from the network"


def test_the_tick_renders_after_scripting(content_services, monkeypatch):  # noqa: F811
    from engine import tick

    order = []
    monkeypatch.setattr(tick, "run_due", lambda services, slots, jobs, now: [])
    monkeypatch.setattr(tick, "process_suggestions", lambda services: [])
    monkeypatch.setattr(tick, "process_picks", lambda services: order.append("script") or [])
    monkeypatch.setattr(tick, "process_renders", lambda services: order.append("render") or ["rendered"])
    assert tick.run_tick(content_services, NOW) == ["Render: rendered"] and order == ["script", "render"]


def test_the_render_columns_are_migrated(tmp_path):
    from alembic import command
    from alembic.config import Config

    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    columns = {c["name"] for c in inspect(create_engine(url)).get_columns("pieces")}
    assert {"render_attempts", "video_path", "video_sha256", "qa", "rendered_at"} <= columns
    command.downgrade(config, "0004_pieces")
    assert "video_path" not in {c["name"] for c in inspect(create_engine(url)).get_columns("pieces")}


@pytest.mark.skipif(os.environ.get("RUN_RENDER_TESTS") != "1", reason="a real render takes seconds: RUN_RENDER_TESTS=1")
def test_a_real_picture_of_the_image_template_passes_the_qa(tmp_path):
    from engine.content.templates import CHAT_CARD

    command = os.environ.get("HYPERFRAMES_CMD", "hyperframes")
    values = {slot.id: slot.default for slot in CHAT_CARD.slots.values()}
    result = HyperframesRenderer(command=command)(CHAT_CARD, values, tmp_path / "real.jpg", tmp_path / "work")
    assert result.problems == [], result.problems


@pytest.mark.skipif(os.environ.get("RUN_RENDER_TESTS") != "1", reason="a real render takes minutes: RUN_RENDER_TESTS=1")
def test_a_real_render_of_the_template_passes_the_qa(tmp_path):
    command = os.environ.get("HYPERFRAMES_CMD", "hyperframes")
    values = {slot.id: slot.default for slot in THREE_THINGS.slots.values()}
    result = HyperframesRenderer(command=command)(THREE_THINGS, values, tmp_path / "real.mp4", tmp_path / "work")
    assert result.problems == [], result.problems


def _smooth(monkeypatch, tmp_path, fps, slow):
    """A page at the given rate and a renderer whose renders time out while `slow` says so. Returns (result, renders)."""
    import json as j

    from engine.content import render as r
    from engine.content.templates import Template

    page = tmp_path / "reel"
    page.mkdir()
    (page / "index.html").write_text(f"<html data-composition-variables='[]'>"
                                     f"<div id=\"root\" data-composition-id=\"main\" data-start=\"0\" "
                                     f"data-duration=\"20\" data-fps=\"{fps}\"></div></html>", encoding="utf-8")
    ran = []

    def run(command, cwd, timeout, extra_env=None):
        if "check" in command:
            return r.subprocess.CompletedProcess(command, 0, j.dumps({"ok": True}), "")
        if "render" in command:
            ran.append((command[-2:] == ["--fps", "30"], timeout))
            if slow(command):
                raise r.RenderTimeout("too slow")
            Path(command[command.index("--output") + 1]).write_bytes(b"video")
            return r.subprocess.CompletedProcess(command, 0, "", "")
        if "null" in command:
            return r.subprocess.CompletedProcess(command, 0, "", "  I: -14.0 LUFS\n  Peak: -2.0 dBFS")
        return r.subprocess.CompletedProcess(command, 0, j.dumps({"format": {"duration": "20", "size": "5"}, "streams": []}), "")

    monkeypatch.setattr(r, "_run", run)
    template = Template(id="t", format="reel", folder=page, scenes=0, description="")
    return (lambda: r.HyperframesRenderer("hyperframes")(template, {}, tmp_path / "o.mp4", tmp_path / "work")), ran


def test_a_film_too_slow_to_render_at_60_is_rendered_at_30_instead_of_failing(monkeypatch, tmp_path):
    # Reels run at 60 fps since 29 Dec 2026, twice the work, and the server is much smaller than a laptop.
    go, ran = _smooth(monkeypatch, tmp_path, 60, slow=lambda c: "--fps" not in c)
    assert any("30 frames a second" in n for n in go().notes)
    assert ran == [(False, 15 * 60), (True, 20 * 60)]  # together inside the 45 minutes a render may go quiet for


def test_a_fast_enough_film_keeps_60_and_a_slow_30_fps_one_still_fails(monkeypatch, tmp_path):
    from engine.content.render import RenderTimeout

    go, ran = _smooth(monkeypatch, tmp_path, 60, slow=lambda c: False)
    assert go().notes == [] and ran == [(False, 15 * 60)]
    (tmp_path / "b").mkdir()
    go, ran = _smooth(monkeypatch, tmp_path / "b", 30, slow=lambda c: True)
    with pytest.raises(RenderTimeout):
        go()
    assert ran == [(False, 25 * 60)]


@pytest.mark.parametrize("fails,code", [(False, 0), (True, 1)])
def test_the_servers_image_must_be_able_to_raise_the_sound(monkeypatch, fails, code):
    from engine import __main__ as cli

    if fails:
        monkeypatch.setenv("FAKE_FFMPEG_FAIL", "1")
    monkeypatch.setattr("engine.content.templates.TEMPLATES", {THREE_THINGS.id: THREE_THINGS})
    monkeypatch.setattr("engine.content.storyboards.CATALOG", {})
    monkeypatch.setattr(rd, "HyperframesRenderer", lambda *a: renderer())
    assert cli._render_test(Settings.from_env({}), None) == code
