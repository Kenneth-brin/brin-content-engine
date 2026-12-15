"""`python -m engine dry-run`: one post per template, through the real script checks, render and hand-off,
with nothing paid, sent or uploaded.

For each template: a throwaway SQLite database with one picked idea; a canned script built from the template's
own text stands in for Claude (it still goes through every code check and the gate, and logs $0); the real
renderer (HYPERFRAMES_CMD, FFmpeg); and a local folder laid out like the poster's Drive (Inbox, Waiting for
approval, ...) stands in for Google Drive. Emails are written to files. What lands in <out>/<template>/Drive/Inbox
is exactly what the poster would receive.
"""

from __future__ import annotations

import itertools
import json
import shutil
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace as NS

from .config import Settings
from .content import captions as cap
from .content.flow import process_picks, process_renders
from .content.handoff import POSTER_FOLDERS, process_handoffs
from .content.lines import LINES, gate_of
from .content.render import HyperframesRenderer
from .content.script import ReelScript, shown_in_order
from .content.templates import TEMPLATES, Template
from .db import Base
from .models import PICKED, SENT, DayPick, Idea, IdeaBatch, Piece, utcnow
from .schedule import today as central_today
from .services import build_services

ROOT_ID = "root"


class LocalDrive:
    """The Drive the hand-off uses (handoff.Drive), on a local folder. Ids are stable across moves, like Drive's."""

    def __init__(self, root: Path):
        self._paths: dict[str, Path] = {ROOT_ID: root}
        self._ids = itertools.count(1)
        root.mkdir(parents=True, exist_ok=True)
        for name in POSTER_FOLDERS:
            (root / name).mkdir(exist_ok=True)

    def _id(self, path: Path) -> str:
        for item_id, known in self._paths.items():
            if known == path:
                return item_id
        item_id = f"local-{next(self._ids)}"
        self._paths[item_id] = path
        return item_id

    def _children(self, parent_id: str, folders: bool) -> dict[str, str]:
        parent = self._paths[parent_id]
        found = sorted(p for p in parent.iterdir() if p.is_dir() == folders and not p.name.startswith("."))
        return {p.name: self._id(p) for p in found}

    def child_folders(self, parent_id: str) -> dict[str, str]:
        return self._children(parent_id, True)

    def child_files(self, folder_id: str) -> dict[str, str]:
        return self._children(folder_id, False)

    def read_text(self, file_id: str) -> str:
        return self._paths[file_id].read_text(encoding="utf-8")

    def create_folder(self, parent_id: str, name: str) -> str:
        path = self._paths[parent_id] / name
        path.mkdir()
        return self._id(path)

    def upload(self, folder_id: str, name: str, mime: str, path: Path | None = None, data: bytes | None = None) -> str:
        target = self._paths[folder_id] / name
        if path is not None:
            shutil.copyfile(path, target)
        else:
            target.write_bytes(data or b"")
        return self._id(target)

    def parents(self, item_id: str) -> list[str] | None:
        path = self._paths.get(item_id)
        return [self._id(path.parent)] if path is not None and path.exists() else None

    def move(self, item_id: str, to_folder_id: str) -> None:
        old = self._paths[item_id]
        new = self._paths[to_folder_id] / old.name
        shutil.move(str(old), str(new))
        for known_id, known in list(self._paths.items()):  # the folder and everything in it keep their ids
            if known == old or old in known.parents:
                self._paths[known_id] = new / known.relative_to(old)

    def trash(self, item_id: str) -> None:
        bin_ = self._paths[ROOT_ID] / ".trash"
        bin_.mkdir(exist_ok=True)
        self.move(item_id, self._id(bin_))


def canned_answer(template: Template) -> dict:
    """A script made of the template's own declared text: the words it was designed and checked with."""
    text = {slot.id: slot.default for slot in template.slots.values()}
    scenes = []
    for n in range(1, template.scenes + 1):
        question = text[f"q{n}"]
        line = next(li for li in LINES if li.gate == gate_of(question))
        scenes.append({"question": question, "line_id": line.id, "rule": text.get(f"rule{n}", "")})  # a card may show none
    answer = {"template": template.id, "fits": True, "why_not": "", "time": text.get("time", "9:12 PM"),
              "scenes": scenes, "closing": text.get("closing", ""), "cta": text["cta"],
              **{k: text.get(k, "") for k in ("pain", "detail", "fix")}, **{k: text[k] for k in template.fields}}
    shown = shown_in_order(ReelScript.from_answer({**answer, "captions": {}}).variables(template), template)
    told = " ".join(s for s in shown if s != cap.SHOWN_URL)
    answer["captions"] = {"facebook": f"{told} Try it: {{link}}",
                          "instagram": f"{told} {cap.SHOWN_URL}, link in bio.",
                          "linkedin": f"{told}\n\nTry it: {{link}}"}
    return answer


class CannedClaude:
    """Stands in for the Anthropic client: the canned script, and a review that passes. Logs no tokens."""

    def __init__(self, template: Template):
        self.template = template
        self.messages = self

    def create(self, **kwargs):
        props = kwargs["output_config"]["format"]["schema"]["properties"]
        if "scenes" in props:
            body = canned_answer(self.template)
        elif "problems" in props:
            body = {"passes": True, "problems": []}
        else:
            raise ValueError(f"The dry run has no canned answer for {sorted(props)}")
        usage = NS(input_tokens=0, output_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0,
                   cache_creation=None, server_tool_use=None)
        return NS(content=[NS(type="text", text=json.dumps(body))], stop_reason="end_turn", model=kwargs["model"],
                  stop_details=None, usage=usage)


def _settings(base: Settings, folder: Path) -> Settings:
    return replace(
        base, database_url=f"sqlite:///{(folder / 'dry-run.db').as_posix()}", run_jobs=True, ideas_enabled=True,
        content_enabled=True, mail_backend="file", outbox_dir=str(folder / "emails"), mail_from="Dry run <dry-run@localhost>",
        marketing_emails=["marketing@dry-run.test"], founder_emails=["founder@dry-run.test"], ops_emails=["ops@dry-run.test"],
        renders_dir=folder / "renders", google_service_account_json="(dry run: a local folder)", drive_root_folder_id=ROOT_ID,
        monthly_spend_cap_usd=base.monthly_spend_cap_usd or Decimal("150"), research_options=(),
    )


def run_one(base: Settings, template: Template, out: Path, renderer=None, now: datetime | None = None) -> dict:
    folder = out / template.id
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    services = build_services(_settings(base, folder))
    Base.metadata.create_all(services.engine)
    moment = now or utcnow()
    day = central_today(moment)
    with services.sessions() as session:
        batch = IdeaBatch(run_date=day, slot=0, kind="morning", status=SENT)
        session.add(batch)
        session.flush()
        idea = Idea(batch_id=batch.id, rank=1, title=f"Dry run, {template.id}", format=template.format, stream="PP-01",
                    hook="(dry run)", angle="(dry run)", cta="Try the live demo.", label="evergreen",
                    evidence_summary="", sources="[]", status=PICKED)
        session.add(idea)
        session.flush()
        session.add(DayPick(run_date=day, idea_id=idea.id, picked_by="the dry run"))
        session.commit()
    drive = LocalDrive(folder / "Drive")
    lines = process_picks(services, client=CannedClaude(template), now=moment)
    renderer = renderer or HyperframesRenderer(base.hyperframes_cmd, base.render_workers)
    lines += process_renders(services, renderer=renderer, now=moment)
    lines += process_handoffs(services, drive=drive, now=moment)
    with services.sessions() as session:
        piece = session.query(Piece).one()
        status, detail = piece.status, piece.detail
    services.engine.dispose()
    inbox = folder / "Drive" / "Inbox"
    posts = sorted(p for p in inbox.iterdir() if p.is_dir()) if inbox.exists() else []
    return {"template": template.id, "status": status, "detail": detail, "lines": lines,
            "post": posts[0] if posts else None, "files": sorted(p.name for p in posts[0].iterdir()) if posts else [],
            "emails": sorted(p.name for p in (folder / "emails").glob("*"))}


def dry_run(base: Settings, out: Path, renderer=None, only: str | None = None) -> list[dict]:
    templates = [t for t in TEMPLATES.values() if only in (None, t.id)]
    return [run_one(base, t, out, renderer) for t in templates]
