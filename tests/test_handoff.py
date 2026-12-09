"""Phase 3: hand-off to the social poster's Drive Inbox. Drive is an in-memory stand-in; where the poster repo is
checked out next to this one (../brin-social-poster), its own post.txt reader and folder check judge the result."""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, select

from engine import state
from engine.config import Settings, SettingsError
from engine.content import captions as cap
from engine.content.flow import process_picks, process_renders
from engine.content.handoff import (
    HANDOFF_STUCK_AFTER, INBOX_FOLDER, MAX_HANDOFF_ATTEMPTS, POST_FILE, WORKSPACE_FOLDER, folder_name, post_problems,
    post_text, process_handoffs, read_post_text, video_name,
)
from engine.content.render import Rendered, sha256
from engine.models import FAILED, HANDING_OFF, RENDERED, SCRIPTED, WITH_POSTER, Notice
from tests import fake_claude as fc
from tests.test_content import NOW, TODAY, client, content_services, piece, seed_pick  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
POSTER = ROOT.parent / "brin-social-poster"
needs_poster = pytest.mark.skipif(not (POSTER / "poster" / "postfile.py").exists(),
                                  reason="the poster repo (../brin-social-poster) is not next to this one")
SERVICE_ACCOUNT = json.dumps({"type": "service_account", "private_key": "-----BEGIN PRIVATE KEY-----\nx\n", "client_email": "e@x"})


class FakeDrive:
    """A Drive folder tree in memory. fail[op] = n makes the next n calls of op raise."""

    def __init__(self, inbox=True):
        self.items = {"root": {"name": "Brin social posts", "parent": None, "folder": True, "trashed": False}}
        self.count = 0
        self.fail: dict[str, int] = {}
        self.fail_after_move = 0
        self.calls: list[str] = []
        if inbox:
            for name in ("Inbox", "Waiting for approval", "Approved", "Posted", "Rejected", "Needs fixing", "Failed"):
                self._new("root", name, True)

    def _new(self, parent, name, folder, data=None, mime=None):
        self.count += 1
        item_id = f"id{self.count}"
        self.items[item_id] = {"name": name, "parent": parent, "folder": folder, "trashed": False, "data": data,
                               "mime": mime}
        return item_id

    def _step(self, op):
        self.calls.append(op)
        if self.fail.get(op):
            self.fail[op] -= 1
            raise ConnectionError(f"Drive {op} failed")

    def children(self, parent, folders=None):
        return [i for i, item in self.items.items() if item["parent"] == parent and not item["trashed"]
                and (folders is None or item["folder"] == folders)]

    def named(self, parent, name):
        return next((i for i in self.children(parent) if self.items[i]["name"] == name), None)

    def child_folders(self, parent_id):
        self._step("folders")
        found = {}
        for i in self.children(parent_id, True):
            found.setdefault(self.items[i]["name"], i)
        return found

    def child_files(self, folder_id):
        self._step("files")
        found = {}
        for i in self.children(folder_id, False):
            found.setdefault(self.items[i]["name"], i)
        return found

    def read_text(self, file_id):
        self._step("read")
        return self.items[file_id]["data"].decode("utf-8")

    def create_folder(self, parent_id, name):
        self._step("create")
        return self._new(parent_id, name, True)

    def upload(self, folder_id, name, mime, path=None, data=None):
        self._step("upload")
        return self._new(folder_id, name, False, Path(path).read_bytes() if path else data, mime)

    def parents(self, item_id):
        self._step("parents")
        item = self.items.get(item_id)
        return None if item is None or item["trashed"] else [item["parent"]]

    def move(self, item_id, to_folder_id):
        self._step("move")
        self.items[item_id]["parent"] = to_folder_id
        if self.fail_after_move:  # the move went through, then the connection dropped
            self.fail_after_move -= 1
            raise ConnectionError("Drive move: no answer")

    def trash(self, item_id):
        self._step("trash")
        self.items[item_id]["trashed"] = True


def write_video(template, values, out, work):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b"a rendered reel " * 100)
    return Rendered(out, sha256=sha256(out), probe={"format": {"duration": "28.3", "size": "1600"}})


@pytest.fixture
def rendered(content_services, session, tmp_path):  # noqa: F811
    settings = content_services.settings
    settings.renders_dir = tmp_path / "renders"
    settings.google_service_account_json, settings.drive_root_folder_id = SERVICE_ACCOUNT, "root"
    seed_pick(session)
    process_picks(content_services, client=client(), now=NOW)
    process_renders(content_services, renderer=write_video, now=NOW)
    assert piece(session).status == RENDERED
    return content_services


def inbox_posts(drive):
    return drive.children(drive.named("root", INBOX_FOLDER), folders=True)


# ---------------------------------------------------------------- post.txt


def finished_captions():
    script = fc.reel_script(linkedin="First paragraph.\n\nSecond paragraph, after a blank line. Try it: {link}")
    links = {p: cap.utm_link(p, TODAY, "PP-02", "three-things", 1) for p in cap.LINKED_PLATFORMS}
    return cap.fill_links(script["captions"], links)


def test_post_txt_reads_back_exactly_as_written():
    captions = finished_captions()
    text = post_text(captions)
    assert text.startswith("platforms: facebook, instagram, linkedin\ncaption_facebook: ")
    assert "time:" not in text  # an approved post goes out the next weekday at 9 AM Central
    settings, problems = read_post_text(text)
    assert problems == [] and {k: settings[f"caption_{k}"] for k in cap.PLATFORMS} == captions
    assert post_problems(text, captions, "2026-12-15-three-things.mp4", 1600, 28.3) == []


def test_what_the_poster_would_refuse_or_change_is_caught():
    captions = finished_captions()
    sneaky = dict(captions, facebook=captions["facebook"] + "\nTime: 9 AM")  # read as a setting, not caption text
    problems = " ".join(post_problems(post_text(sneaky), sneaky, "reel.mp4", 1600, 28.3))
    assert "The facebook caption does not read back as written." in problems  # 'Time' read as a setting, not text
    assert any("over the poster's 2200" in p for p in post_problems(
        post_text(dict(captions, instagram="x" * 2300)), dict(captions, instagram="x" * 2300), "r.mp4", 1, 28.3))
    assert post_problems(post_text(captions), captions, "reel.mov", 0, 2.0) == [
        "The file reel.mov is neither an MP4 video nor a JPG image.", "The media file is empty."]
    assert post_problems(post_text(captions), captions, "reel.mp4", 10, 2.0) == [
        "The video lasts 2.0 s; the poster takes 3 s to 15 min."]


def test_an_image_is_held_to_the_posters_image_rules():
    captions = finished_captions()
    text = post_text(captions)
    assert post_problems(text, captions, "a.jpg", 900_000, None, 1080, 1350) == []
    assert post_problems(text, captions, "a.jpg", 9 * 1048576, None, 1080, 1920) == [
        "The image is over Instagram's 8 MB.", "The image is 1080 x 1920; Instagram takes 4:5 portrait to 1.91:1 landscape."]


def test_a_post_txt_that_reads_back_other_platforms_is_caught():
    captions = finished_captions()
    text = post_text(captions).replace("platforms: facebook, instagram, linkedin", "platforms: facebook")
    assert post_problems(text, captions, "r.mp4", 1, 28.3) == [
        "post.txt reads back as platforms ['facebook'], not ['facebook', 'instagram', 'linkedin']."]


def test_folder_and_file_names():
    assert folder_name(TODAY, "The 9 PM call") == "2026-12-15 The 9 PM call"
    assert folder_name(TODAY, "Line\nbreak\tand   spaces") == "2026-12-15 Line break and spaces"
    assert folder_name(TODAY, "\n") == "2026-12-15 Untitled post" and len(folder_name(TODAY, "x" * 500)) == 131
    assert video_name(TODAY, "three-things") == "2026-12-15-three-things.mp4"


def _poster():
    """The poster's postfile module and its two neighbours, without the package's __init__ (which needs Flask)."""
    import importlib
    import types

    if "brin_poster" not in sys.modules:
        package = types.ModuleType("brin_poster")
        package.__path__ = [str(POSTER / "poster")]
        sys.modules["brin_poster"] = package
    postfile = importlib.import_module("brin_poster.postfile")
    return postfile, importlib.import_module("brin_poster.drive").DriveItem


@needs_poster
def test_the_posters_own_rules_accept_the_folder_exactly_as_meant():
    postfile, DriveItem = _poster()
    captions = finished_captions()
    text = post_text(captions)
    long_ago = datetime(2026, 12, 15, tzinfo=timezone.utc)
    children = [
        DriveItem("v", video_name(TODAY, "three-things"), "video/mp4", 1600, long_ago, long_ago, "m",
                  width=1080, height=1920, duration_ms=28300),
        DriveItem("p", POST_FILE, "text/plain", len(text), long_ago, long_ago, "m"),
    ]
    result = postfile.check_folder(children, postfile.decode_post_file(text.encode("utf-8")))
    assert result.ok, result.problems
    assert result.post.platforms == list(cap.PLATFORMS) and result.post.captions == captions
    assert result.post.time_text is None and result.post.media.kind == "video"


@needs_poster
def test_the_copied_reader_matches_the_posters():
    postfile, _ = _poster()
    corpus = [post_text(finished_captions()), "caption: hi\nplatforms: facebook", "Caption: a\ncaptions: b",
              "hello\ncaption: x", "caption: one\ncaption: two", "time: soon\n\n  more\nplatform: x\nTime : 9",
              "caption: a\r\nb\rc\n", "platforms: instagram\ncaption_instagram: \n  #a #b  \n"]
    for text in corpus:
        assert read_post_text(text) == postfile.parse_post_text(text), text
    assert cap.POSTER_KEYS == postfile.KNOWN_KEYS and cap.CAPTION_LIMITS == postfile.CAPTION_LIMITS


# ---------------------------------------------------------------- the worker step


def test_a_rendered_piece_reaches_the_founder_through_inbox(rendered, session):
    drive = FakeDrive()
    assert process_handoffs(rendered, drive=drive, now=NOW) == ["Piece 1: sent to the founder for approval."]
    p = piece(session)
    assert (p.status, p.handoff_attempts) == (WITH_POSTER, 1) and p.handed_off_at is not None
    (folder,) = inbox_posts(drive)
    assert folder == p.drive_folder_id and drive.items[folder]["name"] == "2026-12-15 The 9 PM caller"
    files = {drive.items[i]["name"]: drive.items[i] for i in drive.children(folder)}
    assert sorted(files) == ["2026-12-15-three-things.mp4", "post.txt"]
    assert files["2026-12-15-three-things.mp4"]["data"] == Path(p.video_path).read_bytes()
    assert files["post.txt"]["data"].decode("utf-8") == post_text(json.loads(p.captions))
    workspace = drive.named("root", WORKSPACE_FOLDER)
    assert workspace and drive.children(workspace) == []  # built there, then moved out in one step
    email = next(m for m in rendered.mailer.sent if m.subject.startswith("Sent to the founder"))
    assert email.to == ["maria@x.test"] and f"https://drive.google.com/drive/folders/{folder}" in email.text
    assert "Is Botox safe while I'm pregnant?" in email.text and "Facebook caption:" in email.text
    assert "To withdraw it, delete that folder" in email.text
    again = FakeDrive()
    assert process_handoffs(rendered, drive=again, now=NOW) == [] and again.calls == []  # handed off once


def test_a_piece_another_worker_is_handing_off_is_left_alone(rendered, session):
    from engine.content.handoff import _hand_off

    p = piece(session)
    p.status, p.handoff_attempts = HANDING_OFF, 1
    session.commit()
    drive = FakeDrive()
    assert _hand_off(rendered, drive, 1, NOW) is None and drive.calls == []
    assert (piece(session).status, piece(session).handoff_attempts) == (HANDING_OFF, 1)


def test_without_drive_settings_pieces_wait_at_rendered(rendered, session):
    rendered.settings.drive_root_folder_id = None
    drive = FakeDrive()
    assert process_handoffs(rendered, drive=drive, now=NOW) == [] and drive.calls == []
    assert piece(session).status == RENDERED


def test_nothing_is_handed_off_while_paused(rendered, session):
    state.set_paused(session, True, by="test")
    drive = FakeDrive()
    assert process_handoffs(rendered, drive=drive, now=NOW) == [] and drive.calls == []


@pytest.mark.parametrize("change", ["deleted", "edited"])
def test_a_video_gone_or_changed_is_rendered_again_first(rendered, session, change):
    video = Path(piece(session).video_path)
    video.unlink() if change == "deleted" else video.write_bytes(b"something else")
    drive = FakeDrive()
    assert process_handoffs(rendered, drive=drive, now=NOW) == ["Piece 1: video missing, rendered again first."]
    p = piece(session)
    assert (p.status, p.render_attempts, p.video_path, p.video_sha256) == (SCRIPTED, 0, None, None)
    assert drive.calls == []  # nothing reaches Drive without its checked video
    process_renders(rendered, renderer=write_video, now=NOW)
    process_handoffs(rendered, drive=drive, now=NOW)
    assert piece(session).status == WITH_POSTER and len(inbox_posts(drive)) == 1


def test_a_post_the_poster_would_refuse_never_reaches_drive(rendered, session):
    p = piece(session)
    captions = json.loads(p.captions)
    captions["facebook"] += "\ntime: 2026-12-16 09:00"  # would be read as a setting
    p.captions = json.dumps(captions)
    session.commit()
    drive = FakeDrive()
    assert process_handoffs(rendered, drive=drive, now=NOW) == ["Piece 1: the poster's rules would refuse it."]
    assert piece(session).status == FAILED and drive.calls == []
    detail = next(m for m in rendered.mailer.sent if m.subject.startswith("Technical details"))
    assert "does not read back as written" in detail.text and detail.to == ["ops@example.test"]


def test_drive_trouble_is_tried_again_and_the_half_built_folder_thrown_away(rendered, session):
    drive = FakeDrive()
    drive.fail["upload"] = 1
    assert process_handoffs(rendered, drive=drive, now=NOW)[0].startswith("Piece 1 will be handed off again")
    p = piece(session)
    half = p.drive_folder_id
    assert (p.status, p.handoff_attempts) == (RENDERED, 1) and drive.items[half]["parent"] == drive.named("root", WORKSPACE_FOLDER)
    process_handoffs(rendered, drive=drive, now=NOW + timedelta(minutes=5))
    p = piece(session)
    assert p.status == WITH_POSTER and p.drive_folder_id != half and drive.items[half]["trashed"]
    assert len(inbox_posts(drive)) == 1


def test_drive_failing_every_time_fails_the_piece_in_plain_words(rendered, session):
    drive = FakeDrive()
    drive.fail["create"] = 10
    for n in range(MAX_HANDOFF_ATTEMPTS):
        process_handoffs(rendered, drive=drive, now=NOW + timedelta(minutes=5 * n))
    p = piece(session)
    assert (p.status, p.handoff_attempts) == (FAILED, MAX_HANDOFF_ATTEMPTS) and inbox_posts(drive) == []
    plain = next(m for m in rendered.mailer.sent if m.subject.startswith("No post made"))
    assert "could not be put in the social poster's Drive folder" in plain.text and "ConnectionError" not in plain.text


def test_a_missing_inbox_is_drive_trouble(rendered, session):
    drive = FakeDrive(inbox=False)
    assert process_handoffs(rendered, drive=drive, now=NOW)[0].startswith("Piece 1 will be handed off again")
    assert "Inbox folder is not in the Drive folder root" in piece(session).detail


def test_a_move_whose_answer_was_lost_counts_as_sent(rendered, session):
    drive = FakeDrive()
    drive.fail_after_move = 1
    assert process_handoffs(rendered, drive=drive, now=NOW) == ["Piece 1: sent to the founder for approval."]
    assert piece(session).status == WITH_POSTER and len(inbox_posts(drive)) == 1
    assert len([m for m in rendered.mailer.sent if m.subject.startswith("Sent to the founder")]) == 1


def test_a_folder_that_reached_inbox_before_the_worker_died_is_never_sent_twice(rendered, session):
    """The worker stopped right after the move, before saving: the next look finds the folder gone from the workspace."""
    drive = FakeDrive()
    arrived = drive.create_folder(drive.named("root", INBOX_FOLDER), "2026-12-15 The 9 PM caller")
    drive.create_folder("root", WORKSPACE_FOLDER)
    p = piece(session)
    p.status, p.handoff_attempts, p.drive_folder_id = HANDING_OFF, 1, arrived
    p.updated_at = NOW - HANDOFF_STUCK_AFTER - timedelta(seconds=1)
    session.commit()
    assert process_handoffs(rendered, drive=drive, now=NOW) == ["Piece 1: it had already reached the poster."]
    assert piece(session).status == WITH_POSTER and inbox_posts(drive) == [arrived]


def test_a_stuck_hand_off_is_looked_at_again(rendered, session):
    drive = FakeDrive()
    p = piece(session)
    p.status, p.handoff_attempts, p.updated_at = HANDING_OFF, 1, NOW - HANDOFF_STUCK_AFTER - timedelta(seconds=1)
    session.commit()
    process_handoffs(rendered, drive=drive, now=NOW)
    assert piece(session).status == WITH_POSTER and len(inbox_posts(drive)) == 1


def test_a_last_attempt_whose_move_went_through_is_sent_not_failed(rendered, session):
    """The move reached Drive but its answer was lost: the engine looks before it tells anyone 'not made'."""
    drive = FakeDrive()
    drive.fail_after_move = 1
    p = piece(session)
    p.handoff_attempts = MAX_HANDOFF_ATTEMPTS - 1
    session.commit()
    assert process_handoffs(rendered, drive=drive, now=NOW) == ["Piece 1: sent to the founder for approval."]
    assert piece(session).status == WITH_POSTER and len(inbox_posts(drive)) == 1
    assert not any(m.subject.startswith("No post made") for m in rendered.mailer.sent)


def test_an_interrupted_last_attempt_whose_folder_arrived_is_sent_not_failed(rendered, session):
    drive = FakeDrive()
    workspace = drive.create_folder("root", WORKSPACE_FOLDER)
    arrived = drive.create_folder(drive.named("root", INBOX_FOLDER), "2026-12-15 The 9 PM caller")
    p = piece(session)
    p.status, p.handoff_attempts, p.drive_folder_id = HANDING_OFF, MAX_HANDOFF_ATTEMPTS, arrived
    p.updated_at = NOW - HANDOFF_STUCK_AFTER - timedelta(seconds=1)
    session.commit()
    process_handoffs(rendered, drive=drive, now=NOW)
    assert piece(session).status == WITH_POSTER and len(inbox_posts(drive)) == 1 and drive.children(workspace) == []


def test_an_interrupted_last_attempt_whose_folder_never_arrived_fails(rendered, session):
    drive = FakeDrive()
    workspace = drive.create_folder("root", WORKSPACE_FOLDER)
    half = drive.create_folder(workspace, "2026-12-15 The 9 PM caller")
    p = piece(session)
    p.status, p.handoff_attempts, p.drive_folder_id = HANDING_OFF, MAX_HANDOFF_ATTEMPTS, half
    p.updated_at = NOW - HANDOFF_STUCK_AFTER - timedelta(seconds=1)
    session.commit()
    process_handoffs(rendered, drive=drive, now=NOW)
    assert piece(session).status == FAILED and drive.items[half]["trashed"] and inbox_posts(drive) == []


def test_a_replaced_attempt_puts_nothing_in_inbox(rendered, session):
    drive = FakeDrive()
    original = drive.upload

    def upload_while_replaced(folder_id, name, mime, path=None, data=None):
        if name == POST_FILE:  # meanwhile the piece was reset and claimed again
            p = piece(session)
            p.handoff_attempts = 2
            session.commit()
        return original(folder_id, name, mime, path=path, data=data)

    drive.upload = upload_while_replaced
    lines = process_handoffs(rendered, drive=drive, now=NOW)
    assert lines == ["Piece 1: hand-off attempt 1 ended after it was replaced; nothing changed."]
    assert inbox_posts(drive) == [] and piece(session).status == HANDING_OFF
    (built,) = [i for i, item in drive.items.items() if item["name"] == "2026-12-15 The 9 PM caller"]
    assert drive.items[built]["trashed"]  # its half-built folder is thrown away, not left behind


def test_a_folder_made_after_the_attempt_was_replaced_is_thrown_away(rendered, session):
    drive = FakeDrive()
    original = drive.create_folder

    def create_while_replaced(parent_id, name):
        folder = original(parent_id, name)
        if name != WORKSPACE_FOLDER:  # replaced between making the folder and saving its id
            p = piece(session)
            p.handoff_attempts = 2
            session.commit()
        return folder

    drive.create_folder = create_while_replaced
    assert process_handoffs(rendered, drive=drive, now=NOW) == [
        "Piece 1: hand-off attempt 1 ended after it was replaced; nothing changed."]
    (made,) = [i for i, item in drive.items.items() if item["name"] == "2026-12-15 The 9 PM caller"]
    assert drive.items[made]["trashed"] and inbox_posts(drive) == [] and piece(session).drive_folder_id is None


def test_a_video_that_never_reached_the_poster_in_time_is_failed_and_removed(rendered, session):
    video = Path(piece(session).video_path)
    rendered.settings.drive_root_folder_id = rendered.settings.google_service_account_json = None  # never handed off
    process_renders(rendered, renderer=write_video, now=NOW + timedelta(days=3))  # its overdue sweep runs here
    p = piece(session)
    assert p.status == FAILED and "did not reach the social poster within 3 days" in p.detail and not video.exists()
    assert session.scalar(select(Notice.key).where(Notice.key == "piece-failed:1"))


# ---------------------------------------------------------------- an image post, end to end


def write_picture(template, values, out, work):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b"a rendered still " * 100)
    probe = {"streams": [{"codec_type": "video", "codec_name": "mjpeg", "width": 1080, "height": 1350}],
             "format": {"size": "1700"}}
    return Rendered(out, sha256=sha256(out), probe=probe)


def test_an_image_post_goes_from_pick_to_the_founder(content_services, session, tmp_path):  # noqa: F811
    settings = content_services.settings
    settings.renders_dir = tmp_path / "renders"
    settings.google_service_account_json, settings.drive_root_folder_id = SERVICE_ACCOUNT, "root"
    seed_pick(session, fmt="image")
    process_picks(content_services, client=client(script=fc.script_writes(fc.reel_script(scenes=fc.SCENES[:1]))), now=NOW)
    process_renders(content_services, renderer=write_picture, now=NOW)
    assert Path(piece(session).video_path).name == "piece-1-1.jpg"
    drive = FakeDrive()
    assert process_handoffs(content_services, drive=drive, now=NOW) == ["Piece 1: sent to the founder for approval."]
    (folder,) = inbox_posts(drive)
    files = {drive.items[i]["name"]: drive.items[i] for i in drive.children(folder)}
    assert sorted(files) == ["2026-12-15-chat-card.jpg", POST_FILE] and files["2026-12-15-chat-card.jpg"]["mime"] == "image/jpeg"
    text = files[POST_FILE]["data"].decode("utf-8")
    if (POSTER / "poster" / "postfile.py").exists():  # the poster's own rules accept it as an image post
        postfile, DriveItem = _poster()
        long_ago = datetime(2026, 12, 15, tzinfo=timezone.utc)
        children = [DriveItem("i", "2026-12-15-chat-card.jpg", "image/jpeg", 1700, long_ago, long_ago, "m", width=1080,
                              height=1350),
                    DriveItem("p", POST_FILE, "text/plain", len(text), long_ago, long_ago, "m")]
        result = postfile.check_folder(children, postfile.decode_post_file(text.encode("utf-8")))
        assert result.ok, result.problems
        assert result.post.media.kind == "image" and result.post.platforms == list(cap.PLATFORMS)


# ---------------------------------------------------------------- review 7: where a folder is, decided by Drive


def stuck_with(rendered, session, folder, attempts=1):
    p = piece(session)
    p.status, p.handoff_attempts, p.drive_folder_id = HANDING_OFF, attempts, folder
    p.updated_at = NOW - HANDOFF_STUCK_AFTER - timedelta(seconds=1)
    session.commit()


def test_a_half_built_folder_in_a_renamed_workspace_is_rebuilt_not_reported_sent(rendered, session):
    drive = FakeDrive()
    old = drive.create_folder("root", WORKSPACE_FOLDER)
    half = drive.create_folder(old, "2026-12-15 The 9 PM caller")
    drive.items[old]["name"] = "Engine stuff (do not touch)"  # marketing renamed it
    stuck_with(rendered, session, half)
    assert process_handoffs(rendered, drive=drive, now=NOW) == ["Piece 1: sent to the founder for approval."]
    (sent,) = inbox_posts(drive)
    assert sent != half and drive.items[half]["trashed"] and piece(session).drive_folder_id == sent


class LostAnswerThenBlip(FakeDrive):
    """The move goes through, its answer is lost, then Drive also fails the next question."""

    def move(self, item_id, to_folder_id):
        self.items[item_id]["parent"] = to_folder_id
        self.fail["parents"] = 1
        raise ConnectionError("Drive move: no answer")


def test_unsure_is_never_failed_even_on_the_last_attempt(rendered, session):
    drive = LostAnswerThenBlip()
    p = piece(session)
    p.handoff_attempts = MAX_HANDOFF_ATTEMPTS - 1
    session.commit()
    lines = process_handoffs(rendered, drive=drive, now=NOW)
    assert lines == ["Piece 1: Drive did not answer (ConnectionError: Drive move: no answer); looking again."]
    p = piece(session)
    assert (p.status, p.handoff_attempts) == (RENDERED, MAX_HANDOFF_ATTEMPTS - 1)  # no try used up on a non-answer
    assert not any(m.subject.startswith("No post made") for m in rendered.mailer.sent)
    assert process_handoffs(rendered, drive=drive, now=NOW + timedelta(minutes=5)) == [
        "Piece 1: it had already reached the poster."]
    assert piece(session).status == WITH_POSTER and len(inbox_posts(drive)) == 1


def test_a_folder_the_poster_already_moved_on_counts_as_arrived(rendered, session):
    drive = FakeDrive()
    waiting = drive.named("root", "Waiting for approval")
    moved_on = drive.create_folder(waiting, "2026-12-15 The 9 PM caller")
    stuck_with(rendered, session, moved_on)
    assert process_handoffs(rendered, drive=drive, now=NOW) == ["Piece 1: it had already reached the poster."]
    assert inbox_posts(drive) == []  # nothing new made


def test_an_interrupted_hand_off_is_not_sent_days_late(rendered, session):
    p = piece(session)
    p.status, p.handoff_attempts, p.updated_at = HANDING_OFF, 1, NOW  # the worker died mid hand-off
    session.commit()
    later = NOW + timedelta(days=5)  # then the engine was paused for days
    process_renders(rendered, renderer=write_video, now=later)  # its sweep leaves hand-offs to the hand-off
    assert piece(session).status == HANDING_OFF
    drive = FakeDrive()
    lines = process_handoffs(rendered, drive=drive, now=later)
    assert lines == ["Piece 1: Its video was ready but did not reach the social poster within 3 days."]
    assert inbox_posts(drive) == [] and piece(session).status == FAILED and not Path(piece(session).video_path).exists()


def test_past_its_day_a_folder_that_arrived_is_still_recorded_as_sent(rendered, session):
    drive = FakeDrive()
    arrived = drive.create_folder(drive.named("root", INBOX_FOLDER), "2026-12-15 The 9 PM caller")
    stuck_with(rendered, session, arrived)
    later = NOW + timedelta(days=4)
    process_renders(rendered, renderer=write_video, now=later)
    assert process_handoffs(rendered, drive=drive, now=later) == ["Piece 1: it had already reached the poster."]
    assert piece(session).status == WITH_POSTER


def test_past_its_day_with_drive_silent_kenneth_is_told_once_and_the_engine_keeps_asking(rendered, session):
    drive = FakeDrive()
    stuck_with(rendered, session, drive.create_folder(drive.named("root", INBOX_FOLDER), "x"))
    drive.fail["parents"] = 10
    later = NOW + timedelta(days=4)
    for minutes in (0, 5):
        assert process_handoffs(rendered, drive=drive, now=later + timedelta(minutes=minutes)) == [
            "Piece 1: Drive did not answer whether its folder reached the poster; looking again."]
    alerts = [m for m in rendered.mailer.sent if "cannot tell whether piece 1" in m.subject]
    assert len(alerts) == 1 and alerts[0].to == ["ops@example.test"]
    assert piece(session).status == RENDERED and not any(m.subject.startswith("No post made") for m in rendered.mailer.sent)


def test_a_deploy_does_not_use_up_a_try(rendered, session):
    Path(piece(session).video_path).unlink()
    process_handoffs(rendered, drive=FakeDrive(), now=NOW)
    assert (piece(session).status, piece(session).handoff_attempts) == (SCRIPTED, 0)


def test_spaces_at_line_ends_are_trimmed_when_the_script_is_accepted():
    from engine.content.script import ReelScript

    answer = fc.reel_script(linkedin="First paragraph.  \n \nSecond. Try it: {link}  ")
    tidy = ReelScript.from_answer(answer).captions["linkedin"]
    assert tidy == "First paragraph.\n\nSecond. Try it: {link}"
    links = {p: cap.utm_link(p, TODAY, "PP-02", "three-things", 1) for p in cap.LINKED_PLATFORMS}
    captions = cap.fill_links(ReelScript.from_answer(answer).captions, links)
    assert post_problems(post_text(captions), captions, "a.mp4", 1, 28.3) == []


def test_without_drive_a_rendered_piece_is_failed_after_three_days_saying_why(rendered, session):
    rendered.settings.google_service_account_json = rendered.settings.drive_root_folder_id = None
    process_renders(rendered, renderer=write_video, now=NOW + timedelta(days=3))
    assert piece(session).status == FAILED
    detail = next(m for m in rendered.mailer.sent if m.subject.startswith("Technical details"))
    assert "Drive settings (GOOGLE_SERVICE_ACCOUNT_JSON, DRIVE_ROOT_FOLDER_ID) are not set" in detail.text


def test_alert_emails_keep_their_line_breaks_in_html(services):
    from engine import notices

    with services.sessions() as s:
        notices.notify_once(s, services.mailer, key="k", subject="s", text="Title\n- a\n- b\n\nNext <b>", recipients=["x@y"])
    assert services.mailer.sent[-1].html == "<p>Title<br>- a<br>- b</p><p>Next &lt;b&gt;</p>"


# ---------------------------------------------------------------- the real Drive client, against a fake Google service


class FakeRequest:
    def __init__(self, result):
        self.result = result

    def execute(self):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class FakeFiles:
    def __init__(self, pages=None, get=None):
        self.pages, self.get_result, self.calls = list(pages or []), get, []

    def list(self, **kwargs):
        self.calls.append(("list", kwargs))
        return FakeRequest(self.pages.pop(0))

    def get(self, **kwargs):
        self.calls.append(("get", kwargs))
        return FakeRequest(self.get_result)

    def create(self, **kwargs):
        self.calls.append(("create", kwargs))
        return FakeRequest({"id": "new"})

    def update(self, **kwargs):
        self.calls.append(("update", kwargs))
        return FakeRequest({"id": kwargs["fileId"]})


def google_drive(files):
    import threading
    from types import SimpleNamespace

    from engine.content.handoff import GoogleDrive

    drive = GoogleDrive.__new__(GoogleDrive)  # no Google libraries needed: the service is the fake
    drive._local = threading.local()
    drive._local.service = SimpleNamespace(files=lambda: files)
    return drive


def test_google_drive_lists_every_page_of_folders_in_the_shared_drive():
    files = FakeFiles(pages=[{"files": [{"id": "a", "name": "Inbox"}, {"id": "b", "name": "Inbox"}], "nextPageToken": "t"},
                             {"files": [{"id": "c", "name": "Posted"}]}])
    assert google_drive(files).child_folders("root") == {"Inbox": "a", "Posted": "c"}  # the oldest of a name
    first, second = files.calls[0][1], files.calls[1][1]
    assert first["q"] == "'root' in parents and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    assert first["supportsAllDrives"] and first["includeItemsFromAllDrives"] and first["orderBy"] == "createdTime"
    assert second["pageToken"] == "t"


def test_google_drive_parents_move_trash_and_create():
    class NotFound(Exception):
        resp = type("R", (), {"status": 404})()

    assert google_drive(FakeFiles(get=NotFound())).parents("x") is None
    assert google_drive(FakeFiles(get={"parents": ["w"], "trashed": True})).parents("x") is None
    files = FakeFiles(get={"parents": ["workspace"], "trashed": False})
    drive = google_drive(files)
    drive.move("folder", "inbox")
    update = files.calls[-1][1]
    assert (update["fileId"], update["addParents"], update["removeParents"], update["supportsAllDrives"]) == (
        "folder", "inbox", "workspace", True)
    drive.trash("folder")
    assert files.calls[-1][1]["body"] == {"trashed": True} and files.calls[-1][1]["supportsAllDrives"]
    assert drive.create_folder("root", "Content engine workspace") == "new"
    assert files.calls[-1][1]["body"] == {"name": "Content engine workspace", "parents": ["root"],
                                          "mimeType": "application/vnd.google-apps.folder"}

    class Boom(Exception):
        resp = type("R", (), {"status": 500})()

    with pytest.raises(Boom):  # anything but "not found" is not an answer
        google_drive(FakeFiles(get=Boom())).parents("x")


# ---------------------------------------------------------------- settings and wiring


def test_drive_settings_go_together_and_the_key_is_checked():
    assert Settings.from_env({}).drive_ready is False
    ready = Settings.from_env({"GOOGLE_SERVICE_ACCOUNT_JSON": SERVICE_ACCOUNT, "DRIVE_ROOT_FOLDER_ID": " root "})
    assert ready.drive_ready and ready.drive_root_folder_id == "root"
    with pytest.raises(SettingsError, match="go together"):
        Settings.from_env({"DRIVE_ROOT_FOLDER_ID": "root"})
    with pytest.raises(SettingsError, match="not valid JSON") as caught:
        Settings.from_env({"GOOGLE_SERVICE_ACCOUNT_JSON": "{secret-ish", "DRIVE_ROOT_FOLDER_ID": "root"})
    assert "secret-ish" not in str(caught.value)  # never repeats the value
    with pytest.raises(SettingsError, match="not a service account key"):
        Settings.from_env({"GOOGLE_SERVICE_ACCOUNT_JSON": '{"type": "user"}', "DRIVE_ROOT_FOLDER_ID": "root"})


def test_the_tick_hands_off_after_rendering(content_services, monkeypatch):  # noqa: F811
    from engine import tick

    order = []
    monkeypatch.setattr(tick, "run_due", lambda services, slots, jobs, now: [])
    for name, step in (("process_suggestions", "suggest"), ("process_picks", "script"), ("process_renders", "render"),
                       ("process_handoffs", "hand-off")):
        monkeypatch.setattr(tick, name, lambda services, step=step: order.append(step) or [])
    tick.run_tick(content_services, NOW)
    assert order == ["suggest", "script", "render", "hand-off"]


def test_the_hand_off_columns_are_migrated(tmp_path):
    from alembic import command
    from alembic.config import Config

    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    assert {"drive_folder_id", "handoff_attempts", "handed_off_at"} <= {
        c["name"] for c in inspect(create_engine(url)).get_columns("pieces")}
    command.downgrade(config, "0005_render")
    assert "drive_folder_id" not in {c["name"] for c in inspect(create_engine(url)).get_columns("pieces")}


def test_the_image_installs_the_google_client():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "google-api-python-client==" in requirements and "google-auth==" in requirements
