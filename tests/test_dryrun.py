"""The dry run: one post per template through the real script checks, render and hand-off, nothing paid or sent."""

from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from engine.config import Settings
from engine.content.render import Rendered, sha256
from engine.content.templates import TEMPLATES
from engine.dryrun import LocalDrive, canned_answer, dry_run
from engine.models import UsageEntry


def fake_render(template, values, out, work):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(f"{template.id} {sorted(values.items())}".encode("utf-8"))
    if template.format == "image":
        probe = {"streams": [{"codec_type": "video", "codec_name": "mjpeg", "width": 1080, "height": 1350}], "format": {}}
    else:
        probe = {"streams": [{"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920}],
                 "format": {"duration": str(template.duration)}}
    return Rendered(out, sha256=sha256(out), probe=probe)


def test_every_template_reaches_the_stand_in_inbox(tmp_path):
    results = dry_run(Settings.from_env({}), tmp_path, renderer=fake_render)
    assert [r["template"] for r in results] == list(TEMPLATES)
    for result in results:
        assert result["status"] == "with_poster", (result["template"], result["detail"], result["lines"])
        assert result["post"].parent == tmp_path / result["template"] / "Drive" / "Inbox"
        media = TEMPLATES[result["template"]].extension
        assert len(result["files"]) == 2 and "post.txt" in result["files"] and any(f.endswith(media) for f in result["files"])
        assert result["emails"]  # marketing's copy, written to a file, not sent
        text = (result["post"] / "post.txt").read_text(encoding="utf-8")
        assert text.startswith("platforms: facebook, instagram, linkedin") and "{link}" not in text


def test_nothing_is_paid_or_sent(tmp_path):
    dry_run(Settings.from_env({}), tmp_path, renderer=fake_render, only="chat-card")
    engine = create_engine(f"sqlite:///{(tmp_path / 'chat-card' / 'dry-run.db').as_posix()}")
    with Session(engine) as session:
        costs = session.scalars(select(UsageEntry.cost_usd)).all()
    engine.dispose()
    assert costs and all(c == 0 for c in costs)  # the canned writer and reviewer were logged, at $0


def test_the_canned_script_is_each_templates_own_text():
    for template in TEMPLATES.values():
        answer = canned_answer(template)
        assert answer["template"] == template.id and len(answer["scenes"]) == template.scenes
        for platform in ("facebook", "linkedin"):
            assert answer["captions"][platform].count("{link}") == 1


def test_the_local_drive_keeps_ids_through_moves(tmp_path):
    drive = LocalDrive(tmp_path / "Drive")
    folders = drive.child_folders("root")
    assert {"Inbox", "Waiting for approval", "Rejected"} <= set(folders)
    work = drive.create_folder("root", "workspace")
    post = drive.create_folder(work, "2026-12-09 A post")
    file_id = drive.upload(post, "post.txt", "text/plain", data=b"hello")
    drive.move(post, folders["Inbox"])
    assert drive.parents(post) == [folders["Inbox"]] and drive.read_text(file_id) == "hello"
    assert (tmp_path / "Drive" / "Inbox" / "2026-12-09 A post" / "post.txt").is_file()
    drive.trash(post)
    assert not (tmp_path / "Drive" / "Inbox" / "2026-12-09 A post").exists() and Path(tmp_path / "Drive" / ".trash").is_dir()
