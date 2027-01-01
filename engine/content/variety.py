"""Variety (marketing's feedback, 29 Dec 2026: "baka walang manuod or iwan lang yung content").

Two live reels in four days told the same story with the same opener, the same first scene and the same product line,
because nothing knew what the last post was. Three things fix that:

- every idea has a kind (super creative, educational, selling), and the ideas step is told which kinds are due, so
  over four weeks half the posts are super creative;
- the ideas step and the video agent are shown the recent posts;
- code refuses a new post that opens like, or repeats the lines of, a recent one (repeat_problems).
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import music
from ..models import FAILED, NO_TEMPLATE, POSTED, SCRIPTING, WAITING, WITHDRAWN, Idea, Piece

CREATIVE, EDUCATIONAL, SELLING = "creative", "educational", "selling"
KINDS = (CREATIVE, EDUCATIONAL, SELLING)
KIND_WORDS = {CREATIVE: "Super creative", EDUCATIONAL: "Educational", SELLING: "Selling"}
MIX = {CREATIVE: 0.5, EDUCATIONAL: 0.25, SELLING: 0.25}  # half super creative: marketing, 29 Dec 2026
MIX_DAYS = 28
RECENT = 6  # posts a new one is compared with: two weeks at three a week
SAID_WINDOW = 3  # a product sentence rests for this many posts
_NOT_SHOWN = (WAITING, SCRIPTING, FAILED, NO_TEMPLATE, WITHDRAWN)  # never made, or never seen by anyone


@dataclass(frozen=True)
class RecentPost:
    title: str
    format: str
    kind: str | None
    story: str  # the idea's angle
    opening: str  # the first words on screen (older posts: the caption's first line)
    lines: tuple[str, ...]  # what it showed, in order; empty for posts made before this was kept
    caption: str
    style: str | None = None  # the director's video style
    note: str = ""  # what the founder made of it
    music: str = ""  # its track, by its id in the music library; empty for posts made before 1 Jan 2027
    narrated: bool = False


def _loads(raw: str | None) -> dict:
    try:
        value = json.loads(raw or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def recent_posts(session: Session, limit: int = RECENT, but_piece: int | None = None) -> list[RecentPost]:
    """The latest posts, newest first. but_piece: the piece being remade, which may resemble itself."""
    query = (select(Piece, Idea).join(Idea, Idea.id == Piece.idea_id)
             .where(Piece.captions.is_not(None), Piece.status.not_in(_NOT_SHOWN)))
    if but_piece is not None:
        query = query.where(Piece.id != but_piece)
    out = []
    for piece, idea in session.execute(query.order_by(Piece.run_date.desc(), Piece.id.desc()).limit(limit)).all():
        script = _loads(piece.script)
        lines = tuple(str(x) for x in script.get("shown") or [])
        caption = str(_loads(piece.captions).get("instagram") or "")
        first = next((line.strip() for line in caption.splitlines() if line.strip()), "")
        asked = f"the founder asked for: {json.dumps(piece.feedback[:200], ensure_ascii=False)}" if piece.feedback else ""
        note = "; ".join(x for x in ("the founder approved it" if piece.status == POSTED else "", asked) if x)
        out.append(RecentPost(idea.title, piece.format, idea.kind, idea.angle, lines[0] if lines else first, lines, caption,
                              idea.style, note, str(script.get("music") or ""), bool(script.get("narrated"))))
    return out


def kinds_due(session: Session, today: date, want: int) -> list[str]:
    """The kinds to offer today, most overdue first, so the last four weeks move toward MIX."""
    rows = session.execute(
        select(Idea.kind, func.count()).join(Piece, Piece.idea_id == Idea.id)
        .where(Piece.run_date >= today - timedelta(days=MIX_DAYS), Piece.status.not_in(_NOT_SHOWN), Idea.kind.in_(KINDS))
        .group_by(Idea.kind)
    ).all()
    counts = {k: 0 for k in KINDS} | {kind: n for kind, n in rows}
    due = []
    for _ in range(want):
        total = sum(counts.values()) + 1
        kind = max(KINDS, key=lambda k: MIX[k] * total - counts[k])  # a tie goes to the earlier kind
        counts[kind] += 1
        due.append(kind)
    return due


# ---------------------------------------------------------------- the check on a finished page

_CLOCK = re.compile(
    r"^\W*((mon|tues|wednes|thurs|fri|satur|sun)day\W+)?(it'?s\s+|at\s+)?\d{1,2}([:.]\d\d)?\s*[ap]\.?m\b\.?(?=\s*($|[,;:!?\n]))", re.I)
_SIGN_OFF = {"try the live demo", "brinfrontdesk.com/demo", "brin front desk"}


def _plain(text: str) -> str:
    return " ".join("".join(c for c in text.casefold() if c.isalnum() or c.isspace() or c in "./").split()).strip(" .")


def repeat_problems(shown: list[tuple[str, str]], recent: list[RecentPost], plan: str = "") -> list[str]:
    """Why a finished post is too close to a recent one. shown: (kind of mark, text) in page order.
    plan: the director's storyboard, which saw the recent posts: a product line it calls for is there on purpose."""
    problems = []
    own = [text for mark, text in shown if mark == "text"]
    if own and _CLOCK.match(own[0]) and any(_CLOCK.match(p.opening) for p in recent):
        problems.append(f'it opens on a clock time ("{own[0]}"), as a recent post did: open another way')
    used = {_plain(line) for p in recent for line in p.lines} - _SIGN_OFF
    for text in dict.fromkeys(own):
        if _plain(text) in used and _plain(text) not in _SIGN_OFF:
            problems.append(f'"{text}" was already a line in a recent post: write a new one')
    for text in dict.fromkeys(text for mark, text in shown if mark == "said"):
        if len(text.split()) >= 8 and text not in plan and any(text in p.lines or text in p.caption for p in recent[:SAID_WINDOW]):
            problems.append(f'the product line "{text}" was shown in one of the last {SAID_WINDOW} posts: '
                            "tell this story without quoting it")
    return problems


def recent_block(recent: list[RecentPost]) -> str:
    """The recent posts as the ideas step and the video agent read them."""
    if not recent:
        return "none yet"
    return "\n".join(
        f"- {p.title} ({KIND_WORDS.get(p.kind or '', 'no kind noted')}, {p.format}"
        + (f", style {p.style}" if p.style else "") + (f", {mood} music" if (mood := music.mood_of(p.music)) else "")
        + (", told by a narrator" if p.narrated else "") + (f", {p.note}" if p.note else "") + f"). Opened with: \"{p.opening}\". "
        f"Story: {p.story}" + (f" On screen: {' / '.join(p.lines[:10])}" if p.lines else "")
        for p in recent)


def dump(recent: list[RecentPost]) -> str:
    return json.dumps([asdict(p) for p in recent], ensure_ascii=False, indent=1)


def load(raw: str) -> list[RecentPost]:
    items: list[dict[str, Any]] = json.loads(raw)
    return [RecentPost(**{**item, "lines": tuple(item["lines"])}) for item in items]
