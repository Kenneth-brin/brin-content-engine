"""A carousel: 5 to 8 pictures told in order, one post (marketing asked for them, 29 Dec 2026; Kenneth, 30 Dec: "okay").

The brag agent designs it as ONE page, 1080x1350, whose slides follow each other one second apart (slide 1 from 0 to 1 s,
slide 2 from 1 to 2 s...), so they share one design and a drawing can run on across their edges. Everything an image goes
through holds for it too; this module adds what only a set of slides needs: their order, their sizes, the test of whether
an owner swipes on, and the alternative text.

The daily flow cannot choose this format yet: the social poster takes one file a post. Trials: agent/trial.py --carousel.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

from ..knowledge import KnowledgeBase
from ..llm import OPUS
from ..models import Idea
from .script import _section
from .variety import KIND_WORDS

MIN_SLIDES, MAX_SLIDES = 5, 8
MAX_WORDS_A_SLIDE = 45  # everything on it, the product's screen included
MIN_TEXT_PX = 30  # on a phone a 1080 px slide is shown about 390 px wide: 30 px reads as 11
MAX_ALT = 1000  # Instagram's limit for a picture's alternative text

PROMPT = """Make the Brin Front Desk carousel described in BRIEF.md: 5 to 8 still slides that belong together, not a reel.

Use the brag skill (/brag --full) for its planning, composition and looking, together with the brin-reel-style skill,
which wins wherever they disagree; read its "Carousels" and "Stills" sections first, and BRIEF.md's kind and recent
posts. Read the kit (kit/), the pattern reel (patterns/) and CLEAN.md for the style's pieces, and be creative inside the
style. If STORYBOARD.md is there it is the director's plan, slide by slide: make that one, in the way STYLE.md says. Your
project is reel/ (the starter carousel, to start from: replace its words, its drawing and its layouts). Format: one page,
1080x1350, one second a slide, no motion, no sound. Write its one-sentence message first (NOTES.md, `Message: ...`).
Look at every slide (`npx --yes hyperframes@0.10.22 snapshot . --at 0.5,1.5,2.5,... --no-end`), alone and next to its
neighbours, before you call it done. Work in this folder only. When reel/ passes `npx --yes hyperframes@0.10.22 check`
with 0 errors and no layout warnings, and reel/captions.json and reel/NOTES.md are written, stop. Before you stop, run
`python -m engine.content.brag_agent locks reel --carousel` (code's own checks on your page and captions) and fix until it
prints `clean`."""


class _Slides(HTMLParser):
    """The timing of the root and of every slide, in the order they stand on the page."""

    def __init__(self) -> None:
        super().__init__()
        self.root: str | None = None
        self.found: list[tuple[str, str, str]] = []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if "data-composition-id" in a and self.root is None:
            self.root = a.get("data-duration", "")
        if "data-slide" in a:
            self.found.append((a["data-slide"], a.get("data-start", ""), a.get("data-duration", "")))


def _number(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def page_problems(page: Path, marks: list) -> list[str]:
    """Code's locks on the set: how many slides, one second each and in order, every one with words big enough to read."""
    html = page.read_text(encoding="utf-8")
    reader = _Slides()
    reader.feed(html)
    count = len(reader.found)
    if not MIN_SLIDES <= count <= MAX_SLIDES:
        return [f"slides: the page has {count} (elements with data-slide): use {MIN_SLIDES} to {MAX_SLIDES}"]
    problems = []
    for n, (name, start, lasts) in enumerate(reader.found, 1):
        if (name, _number(start), _number(lasts)) != (str(n), n - 1, 1):
            problems.append(f'slides: slide {n} must be data-slide="{n}" data-start="{n - 1}" data-duration="1"')
        words = [w for m in marks if m.slide == n for w in m.text.split()]
        if not words:
            problems.append(f"slides: slide {n} has no words")
        elif len(words) > MAX_WORDS_A_SLIDE:
            problems.append(f"slides: slide {n} has {len(words)} words: at most {MAX_WORDS_A_SLIDE}")
    if _number(reader.root or "") != count:
        problems.append(f'slides: the root lasts one second a slide: data-duration="{count}"')
    if "assets/brand/" not in html:
        problems.append(f"slides: the Brin mark is missing: put it on slide {count} (assets/brand/mark.png, beside the "
                        "words Brin Front Desk, data-label)")
    if loose := [m.text for m in marks if not m.slide]:
        problems.append(f'slides: "{loose[0][:40]}" is not inside a slide')
    small = sorted({float(x) for x in re.findall(r"font-size\s*:\s*([0-9.]+)px", html) if float(x) < MIN_TEXT_PX})
    if small:
        problems.append(f"slides: text of {small[0]:g} px cannot be read on a phone: {MIN_TEXT_PX} px or more")
    return problems


def moments(marks: list) -> list[float]:
    """When each slide's picture is taken: the middle of its second."""
    return [n - 0.5 for n in range(1, max((m.slide for m in marks), default=0) + 1)]


def cover_texts(marks: list) -> list[str]:
    return list(dict.fromkeys(m.text for m in marks if m.slide == 1 and m.kind in ("text", "said")))


def alt_texts(marks: list) -> list[str]:
    """Each slide's words, for people who cannot see it. Written by code from the page, so it is always what is shown."""
    last = max((m.slide for m in marks), default=0)
    texts = []
    for n in range(1, last + 1):
        said = [m.text for m in marks if m.slide == n]
        # A headline in two parts stays one sentence: a stop is added only before a new one, or at the end.
        whole = f"Slide {n} of {last}. " + " ".join(
            t if t[-1] in ".!?:;," or after[:1].islower() else t + "." for t, after in zip(said, [*said[1:], ""], strict=True))
        texts.append(whole if len(whole) <= MAX_ALT else whole[:MAX_ALT - 3].rsplit(" ", 1)[0] + "...")
    return texts


SWIPE_SYSTEM = """You are the owner of a small US med spa, scrolling Instagram between clients. A carousel from Brin Front Desk (a
virtual assistant that answers a med spa's phone) comes up. You see its slides in order, one picture each, about as large
as on your phone. Four jobs.
1. As that owner, looking at slide 1 alone: cover_works is true when it makes you stop AND leaves you wanting slide 2: a
   question you want answered, a promise of something useful, something odd or funny. Tidy or on brand is not a reason.
2. Then swipe. swipes_to_end is true when you would probably reach the last slide. If not, give the slide you would stop
   at and why: the same slide again with other words, a point already made, too much to read, an advert too early, an
   order that makes no sense. A list may be a list: it holds when each item is worth having and looks different.
3. As a designer: list in unreadable every text too small, too faint or too crowded to read on a phone; and in bumps
   every place where separate things run into each other by accident or something is cut off at an edge by mistake. A
   drawing that runs on into the next slide is meant to be cut there.
4. As someone checking the facts below: list in misleads anything that makes the product look like something it is not.
   A phone call drawn as text messages is the usual one. certain=true only when most owners would leave believing
   something the facts contradict. Our rule is that callers and clients have no names: never ask for one.
For each problem give the slide's number (the name above its picture, never a number printed on it) and the
smallest change that would fix it, one sentence each. You are not
judging taste or brand rules, and it need not be the best carousel you saw today."""

SWIPE_SCHEMA = {
    "type": "object",
    "properties": {
        "cover_works": {"type": "boolean"},
        "cover_fix": {"type": "string", "description": "what is missing and the smallest change, or empty"},
        "swipes_to_end": {"type": "boolean"},
        "stops_at": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "why": {"type": "array", "items": {"type": "string"}},
        "unreadable": {"type": "array", "items": {"type": "string"}},
        "bumps": {"type": "array", "items": {"type": "string"}},
        "misleads": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"believes": {"type": "string"}, "certain": {"type": "boolean"}, "fix": {"type": "string"}},
                "required": ["believes", "certain", "fix"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["cover_works", "cover_fix", "swipes_to_end", "stops_at", "why", "unreadable", "bumps", "misleads"],
    "additionalProperties": False,
}


def looked_before(before: list[str] | None) -> str:
    """For a second look, after a fix: what the first found. Without it every look starts a new list of small things."""
    if not before:
        return ""
    return ("\n\nYou looked at this post before it was changed and found:\n" + "\n".join(f"- {p}" for p in before)
            + "\n\nFirst say which of these are still there. Add something new only when it would make an owner leave, when they "
            "could not read it, when the change broke it, or when it misleads: always say what misleads.")


def swipe_test(claude, kb: KnowledgeBase, pictures: list[bytes], count: int, idea: Idea | None, message: str,
               before: list[str] | None = None) -> list[str]:
    """The whole set as an owner meets it: does the cover stop them, do they swipe on, can they read it, is it true."""
    if len(pictures) != count or not count:
        return [f"slides: {len(pictures)} of {count} slides could be pictured to judge them"]
    kind = f"It is meant to be {KIND_WORDS[idea.kind].lower()}. " if idea is not None and idea.kind in KIND_WORDS else ""
    verdict = claude.structured(
        step="content.brag-swipe", model=OPUS, system=SWIPE_SYSTEM, schema=SWIPE_SCHEMA, effort="medium", max_tokens=8000,
        prompt=f"{kind}The {count} slides are above, in order. What the post means to say: {message or 'not written down'}\n\n"
               f"What the product does today:\n{_section(kb, 'Features')}\n\nNever shown or said:\n{_section(kb, 'Do Not Say')}"
               + looked_before(before),
        images=[(f"Slide {n}", jpg) for n, jpg in enumerate(pictures, 1)])

    def listed(key: str) -> list[str]:
        return [str(x).strip() for x in verdict.get(key) or [] if str(x).strip()]

    problems = [f"{'misleads' if m.get('certain') is True else 'swipe'}: a viewer may believe: {m.get('believes')} Fix: {m.get('fix')}"
                for m in verdict.get("misleads") or []]
    problems += [f"unreadable: {x}" for x in listed("unreadable")] + [f"clash: {x}" for x in listed("bumps")]
    if verdict.get("cover_works") is not True:
        problems.append("swipe: the cover gives no reason to swipe; "
                        + (str(verdict.get("cover_fix") or "").strip() or "leave a question open"))
    if verdict.get("swipes_to_end") is not True:
        at = verdict.get("stops_at")
        problems.append(f"swipe: an owner stops {f'at slide {at}' if isinstance(at, int) else 'before the end'}; "
                        + (" ".join(listed("why")) or "nothing new is coming"))
    return problems
