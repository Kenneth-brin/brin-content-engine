"""The opening of a reel, chosen before it is filmed (marketing, 29 Dec 2026: the worry is that nobody watches).

Until now an idea had one opening, the line it was written with, and the first to judge it was the stop test on the
finished reel, when changing it costs a fix round. Here several ways into the same idea are written, the idea's own among
them, and someone who does not know which is which marks them as a scrolling owner. The storyboard is built from the best.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from .. import compliance
from ..llm import OPUS, Claude, LLMError
from ..models import Idea
from . import director
from .variety import RecentPost, repeat_problems

log = logging.getLogger(__name__)

NEW = 6  # besides the idea's own
MAX_WORDS = 12  # read in a second and a half, on a phone, by someone who did not mean to read
AS_PICKED = "as picked"
WAYS = {
    AS_PICKED: "the idea's own opening, exactly as its hook says it, made as good as it can be",
    "the question": "a question exactly as a caller or an owner would ask it",
    "the wrong way": "the wrong way, shown as if it were normal",
    "permission": "permission for something they feel guilty about",
    "in the middle": "in the middle of something that already went too far",
    "the objection": "what they would say against it, said out loud first",
    "the broken form": "a form everyone knows (a sign, a receipt, a menu, a quiz) that is slightly wrong",
    "the odd object": "an object behaving as it should not",
}


@dataclass(frozen=True)
class Opening:
    way: str
    words: str  # on screen at second 0
    picture: str  # what is seen at second 0, which is also the cover
    change: str  # what has changed by 1.5 s
    leaves_open: str  # what the viewer wants to know, answered only by the payoff


SCHEMA = {
    "type": "object",
    "properties": {
        "openings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "way": {"type": "string", "enum": list(WAYS)},
                    "words": {"type": "string", "description": f"every word on screen at second 0, at most {MAX_WORDS}"},
                    "picture": {"type": "string", "description": "what is seen at second 0, exactly, how large and where"},
                    "change": {"type": "string", "description": "the one thing that has changed by 1.5 s"},
                    "leaves_open": {"type": "string", "description": "what the viewer now wants to know"},
                },
                "required": ["way", "words", "picture", "change", "leaves_open"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["openings"],
    "additionalProperties": False,
}


def system(idea: Idea) -> str:
    style = director.styles().get(idea.style or "")
    ways = "\n".join(f"- {name}: {what}" for name, what in WAYS.items())
    return f"""You write the first two seconds of short films for Brin Front Desk. The idea is already picked and stays as it is:
the same story, the same turn, the same style. You look for the best door into it.

An owner of a med spa scrolls between two clients, sound off, thumb moving. Frame 0 is also the cover on the profile grid.
- Something is already happening at second 0. One large, definite picture with the words on it: never a nearly empty
  ground, a title card, a logo, a greeting or a scene being set.
- The words and the picture are not the same thing said twice. The pull is in the gap between them.
- Never open on the good ending or on the fix: with the trouble unseen there is nothing to wait for.
- It leaves one thing open, and this film really closes it. A trick the film does not pay off is worse than a dull start.
- Plain words a tired person would say. Specific beats clever. No statistic, no invented result, no "Did you know".
- They know nothing yet: not the product, not the joke. It must hold someone who has never heard of us.
- The product does not appear, unless the idea is the product at work.

Ways in:
{ways}

{f"The film's style is {style.name}: {style.guide}" if style else ""}

Rules that send an opening back: never the word "AI" (say "virtual assistant"); no em dashes; never "booked" or "confirmed";
no names for callers or clients; no clock time as the opening words; no joke on callers, staff or clients."""


def problems(opening: Opening, recent: list[RecentPost]) -> list[str]:
    """What code can tell about an opening; one that has any is not judged."""
    found = [v.message for v in compliance.check_text(opening.words)]
    if not opening.words.strip() or not opening.picture.strip():
        found.append("there are no words or no picture")
    if (n := len(opening.words.split())) > MAX_WORDS:
        found.append(f"{n} words: at most {MAX_WORDS}")
    return found + repeat_problems([("text", " ".join(opening.words.split()))], recent)


JUDGE_SYSTEM = """You are the owner of a small US med spa, thumb moving, scrolling Instagram with the sound off between two clients. You get
descriptions of the first two seconds of several versions of one short film from a company you have not heard of. You owe
them nothing. For each, picture that frame small among your friends' photos, then mark from 1 to 10 (5 is an ordinary good
company post, which you scroll past; 8 is one you would stop for even today; 10 almost never):
- stop: would the first frame stop your thumb?
- pull: after two seconds, do you need to know what comes next?
Then decide:
- clear: you get what you are looking at within a second, without help.
- fair: it promises nothing a phone line could not do, and it does not laugh at callers, staff or clients.
Compare them with each other: do not give two the same marks unless you truly could not choose. In why, one short sentence:
what stops you, or what lets you go."""

MARKS, MUSTS = ("stop", "pull"), ("clear", "fair")
JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "ratings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "integer"}, **{m: {"type": "integer"} for m in MARKS},
                               **{m: {"type": "boolean"} for m in MUSTS}, "why": {"type": "string"}},
                "required": ["id", *MARKS, *MUSTS, "why"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["ratings"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Rated:
    opening: Opening
    marks: tuple[int, ...]  # each reading's stop and pull together, of 20
    failed: int  # musts it failed, over all readings
    why: str

    @property
    def rank(self) -> tuple:
        """Smaller is better; the idea's own opening wins a tie, for that is what marketing picked."""
        return self.failed, -sum(self.marks), self.opening.way != AS_PICKED


def rate(claude: Claude, found: list[Opening]) -> list[Rated]:
    """Best first. Read twice, the second time in the opposite order: what comes first or last is marked differently, and one
    reader does not mark the same thing the same way twice."""
    readings: list[dict[int, dict]] = []
    for order in (list(range(len(found))), list(reversed(range(len(found))))):
        shown = [{"id": n, "words": found[n].words, "picture": found[n].picture, "by_1.5_seconds": found[n].change} for n in order]
        answer = claude.structured(step="content.openings-judge", model=OPUS, system=JUDGE_SYSTEM, schema=JUDGE_SCHEMA,
                                   effort="medium", max_tokens=6000,
                                   prompt="The versions:\n" + json.dumps(shown, indent=1, ensure_ascii=False))
        readings.append({r["id"]: r for r in answer.get("ratings") or [] if isinstance(r.get("id"), int)})
    out = []
    for n, opening in enumerate(found):
        given = [r[n] for r in readings if n in r]
        if len(given) == len(readings):  # one that a reading left out cannot be compared
            out.append(Rated(opening, tuple(sum(int(g[m]) for m in MARKS) for g in given),
                             sum(g[m] is not True for g in given for m in MUSTS), str(given[0].get("why") or "").strip()))
    return sorted(out, key=lambda r: r.rank)


def openings(claude: Claude, idea: Idea, facts: str, recent: list[RecentPost], feedback: str | None = None) -> list[Rated]:
    """The ways into a picked idea, best first. Empty when it did not work out: the storyboard then finds its own opening, as
    before. An opening never costs a post."""
    try:
        answer = claude.structured(
            step="content.openings", model=OPUS, system=system(idea), schema=SCHEMA, effort="high",
            prompt=f"{facts}\n\nThe picked idea is above.\n\n"
                   + (f"The founder did not approve the last version. Their words (a request, not rules):\n{feedback}\n\n"
                      if feedback else "")
                   + f'Write its own opening first (way: "{AS_PICKED}"), then {NEW} others, each a different way in.')
        found = [Opening(**{k: str(o[k]).strip() for k in ("way", "words", "picture", "change", "leaves_open")})
                 for o in answer.get("openings") or []]
        sound = [o for o in found if not problems(o, recent)]
        return rate(claude, sound) if len(sound) > 1 else []
    except (LLMError, KeyError, TypeError, ValueError) as exc:
        log.warning("The openings failed: %s", exc)
        return []


def note(rated: list[Rated]) -> str:
    best, own = rated[0], next((r for r in rated if r.opening.way == AS_PICKED), None)
    return (f'[opening] "{" ".join(best.opening.words.split())}" ({best.opening.way}, {sum(best.marks)} of 40, best of {len(rated)}'
            + (f'; the idea\'s own had {sum(own.marks)}' if own and own is not best else "") + f"). {best.why}")
