"""Components and the composer (docs/PLAN.md, Topic 9; docs/REEL-BLUEPRINT.md).

A component is one full-screen scene of a reel, built once: reels/components/<id>.html holds its styles, its markup and
its timeline, with the scene's prefix (__P__), its start frame (__S__), the frame it starts to leave (__E__) and any
cue frames (__C_name__) left for the composer. This module knows each component's slots, the product words code puts
in, how long each scene must hold for its text to be read, and its sound.

A storyboard is an ordered list of scenes, each a component and its slot text. The composer checks it, works out every
scene's timing from its text (the blueprint's reading floors), and writes one page from reels/components/base.html: an
ordinary engine template for that one piece, so the renderer, its QA and the hand-off are reused unchanged.

Scenes never share the screen (each starts as the one before begins to leave), so any order is safe for layout.
"""

from __future__ import annotations

import html
import json
import math
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from ..compliance import check_text
from . import captions as cap
from .lines import ACCEPTED_SHAPE, BY_ID, LINES, OFFER_SHAPE, SAID_BY_ID, gate_of, question_problem
from .templates import GUARD_LINE, OFFER_TIMES, OPEN_DAYS, SERVICES, WEEKDAYS, Template

COMPONENTS_DIR = Path(__file__).resolve().parents[2] / "reels" / "components"
FPS = 30
MIN_SECONDS, MAX_SECONDS = 15, 30
MIN_SCENES, MAX_SCENES = 3, 6
DATE_WINDOW_DAYS = 60  # a storyboard written for today shows dates in the coming weeks, never a past one
_TIME = re.compile(r"^(?:1[0-2]|[1-9]):[0-5]\d (?:AM|PM)$")
_DATE = re.compile(r"^([1-9]|[12]\d|3[01]) (January|February|March|April|May|June|July|August|September|October|"
                   r"November|December)$")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")
_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class ComposeError(RuntimeError):
    """A storyboard that cannot be composed; .problems says why, in words a writer can act on."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def read_frames(text: str) -> int:
    """Frames a line needs fully on screen to be read: 0.5 s and 0.3 s a word (the blueprint's floor), and a margin."""
    words = len(text.split())
    return math.ceil((0.5 + 0.3 * words) * FPS) + 3 if words else 0


@dataclass(frozen=True)
class CSlot:
    id: str
    label: str
    max_length: int
    fixed: str | None = None  # the product's own words, put in by code
    composed: str | None = None  # a product sentence shape filled from this scene's other slots
    from_line: str | None = None  # text, tag, kind or outcome of the scene's line_id
    options: tuple[str, ...] = ()
    hidden: bool = False  # steers the scene; never shown as text, never repeated in captions
    ungated: bool = False  # may trip none of the product's refusal gates
    form: str | None = None  # "time" ("9:12 PM") or "date" ("19 December")
    may_be_empty: bool = False

    @property
    def by_code(self) -> bool:
        return self.fixed is not None or self.composed is not None or self.from_line is not None


@dataclass(frozen=True)
class Sfx:
    file: str  # under assets/sfx/
    at: int | str  # frames after the scene starts, or a cue name
    seconds: float
    volume: float


@dataclass(frozen=True)
class Component:
    id: str
    kind: str  # opener, proof, statement or end
    description: str  # for the writer and the editor
    slots: tuple[CSlot, ...]
    # (frames after the scene starts when these texts are settled, the slots); each slot is held for its own reading
    # floor, as the check measures each element; a str is a cue name.
    readables: tuple[tuple[int | str, tuple[str, ...]], ...]
    exit_frames: int = 10
    min_frames: int = 0
    sfx: tuple[Sfx, ...] = ()
    question: str | None = None  # the slot whose words must trip the scene's line (question_problem)
    cues: Callable[[dict[str, str]], dict[str, int]] | None = None
    accepted_warnings: frozenset[tuple[str, str]] = frozenset()
    # Slots shown as one block of text (one bubble), held for their reading floor together.
    read_together: tuple[tuple[int | str, tuple[str, ...]], ...] = ()

    @property
    def file(self) -> Path:
        return COMPONENTS_DIR / f"{self.id}.html"

    @property
    def writer_slots(self) -> list[CSlot]:
        return [s for s in self.slots if not s.by_code]

    def slot(self, slot_id: str) -> CSlot:
        return next(s for s in self.slots if s.id == slot_id)

    def cue_frames(self, values: dict[str, str]) -> dict[str, int]:
        return self.cues(values) if self.cues else {}

    def frames(self, values: dict[str, str]) -> int:
        """The scene's length in frames, its exit included: long enough for every text it shows to be read."""
        cues = self.cue_frames(values)
        need = self.min_frames
        for settled, slots in self.readables:
            at = cues[settled] if isinstance(settled, str) else settled
            need = max(need, *(at + read_frames(values.get(s, "")) for s in slots))
        for settled, slots in self.read_together:
            at = cues[settled] if isinstance(settled, str) else settled
            need = max(need, at + read_frames(" ".join(values.get(s, "") for s in slots)))
        return need + self.exit_frames


def _read(values: dict[str, str], *slots: str) -> int:
    """The longest reading floor among these slots, each read as its own element."""
    return max((read_frames(values.get(s, "")) for s in slots), default=0)


_LINE_IDS = tuple(li.id for li in LINES)
_KEYS = ("keypress-004.wav", "keypress-011.wav", "keypress-019.wav", "keypress-026.wav")
_CARD_LIFT = frozenset({("outside_safe_zone", "span.live"), ("outside_safe_zone", "span.clock")})

CATALOG: tuple[Component, ...] = (
    Component(
        id="hook", kind="opener",
        description="The opener: one plain statement or an owner's question in big type, readable as a still.",
        slots=(CSlot("hook", "Hook", 48),),
        readables=((14, ("hook",)),), min_frames=81,
    ),
    Component(
        id="busy-desk", kind="opener",
        description="The opener for a missed call: the time, why nobody at the practice can pick up (situation), and "
                    "a call ringing that nobody answers.",
        slots=(CSlot("time", "Time of the call", 8, form="time"), CSlot("situation", "Why nobody can pick up", 56)),
        readables=((14, ("time", "situation")),), min_frames=90,
    ),
    Component(
        id="doubt-answer", kind="opener",
        description="An owner's doubt about a virtual assistant (in quotation marks, which the page adds), then a "
                    "plain answer made only of facts from the Features. May open a reel, or follow another scene.",
        slots=(CSlot("doubt", "Owner doubt", 56), CSlot("answer", "Answer (Features facts only)", 90)),
        readables=((26, ("doubt",)), (54, ("answer",))),
        sfx=(Sfx("keypress-011.wav", 40, 0.25, 0.5),),
    ),
    Component(
        id="demo-call", kind="proof",
        description="One exchange on the product's demo card: the caller's question in their own words, the line's "
                    "real fixed reply (code puts it in from line_id: clinical, emergency or ruled-out) and its tag, "
                    "with a short rule written under the card.",
        slots=(CSlot("time", "Time of the call", 8, form="time"), CSlot("q", "The caller asks", 60),
               CSlot("line_id", "Which refusal the question trips", 12, options=_LINE_IDS, hidden=True),
               CSlot("a", "The line answers (the product's words)", 140, from_line="text"),
               CSlot("tag", "Tag under the answer", 28, from_line="tag", may_be_empty=True),
               CSlot("rule", "Rule under the card", 32)),
        readables=((22, ("q",)), (46, ("a",)), (90, ("rule",))), exit_frames=20,
        sfx=(Sfx("drop_001.ogg", 0, 0.11, 0.55), Sfx("keypress-004.wav", 76, 0.25, 0.5)),
        question="q", accepted_warnings=_CARD_LIFT,
    ),
    Component(
        id="calls-row", kind="proof",
        description="The owner's Calls list as the portal draws a row (the call's time on a 24-hour stamp and its "
                    "weekday, a made-up caller name, the kind of call and its outcome, which code takes from line_id: "
                    "clinical or emergency), then the product's own recommended next step.",
        slots=(CSlot("time", "Time of the call", 8, form="time", hidden=True),
               CSlot("day", "Weekday", 3, options=WEEKDAYS, hidden=True),
               CSlot("caller_name", "Caller (made up: first name and initial)", 20),
               CSlot("line_id", "What the call was", 12, options=("clinical", "emergency"), hidden=True),
               CSlot("kind", "Kind of call (the product's label)", 32, from_line="kind"),
               CSlot("outcome", "Outcome (the product's label)", 28, from_line="outcome"),
               CSlot("next", "Recommended next step (the product's words)", 100, fixed=SAID_BY_ID["routed"].text)),
        readables=((36, ("caller_name", "kind", "outcome")), (68, ("next",))),
        sfx=(Sfx("drop_002.ogg", 22, 0.19, 0.55), Sfx("keypress-019.wav", 54, 0.25, 0.5)),
    ),
    Component(
        id="opening-words", kind="proof",
        description="The demo card: the line types the product's two fixed opening sentences word by word (that the "
                    "caller is speaking with a virtual assistant, and that the call is transcribed). No writer text.",
        slots=(CSlot("identity", "The line says (the product's words)", 60, fixed=SAID_BY_ID["identity"].text),
               CSlot("transcribed", "Then (the product's words)", 80, fixed=SAID_BY_ID["transcribed"].text)),
        readables=(), read_together=(("typed", ("identity", "transcribed")),), exit_frames=20,
        sfx=(Sfx("drop_001.ogg", 0, 0.11, 0.55), Sfx("keypress-004.wav", 17, 0.25, 0.45),
             Sfx("keypress-019.wav", 41, 0.25, 0.45), Sfx("keypress-026.wav", 65, 0.25, 0.45)),
        cues=lambda v: {"typed": 17 + 4 * len(f"{v.get('identity', '')} {v.get('transcribed', '')}".split())},
        accepted_warnings=_CARD_LIFT,
    ),
    Component(
        id="booking-offer", kind="proof",
        description="The demo card: the caller asks for a time (ask: about booking, never clinical or a discount); the "
                    "line offers three free times on one day in the product's own sentence, built by code from t1, t2, "
                    "t3 (in time order), offer_day and offer_date (a real date for that weekday, like \"19 December\"); "
                    "the caller takes the first; the line says the product's fixed sentence that it is held.",
        slots=(CSlot("ask", "The caller asks for a time", 60, ungated=True),
               CSlot("t1", "Free time 1 (held)", 8, options=OFFER_TIMES, hidden=True),
               CSlot("t2", "Free time 2", 8, options=OFFER_TIMES, hidden=True),
               CSlot("t3", "Free time 3", 8, options=OFFER_TIMES, hidden=True),
               CSlot("offer_day", "The day offered", 9, options=OPEN_DAYS, hidden=True),
               CSlot("offer_date", "Its date", 12, form="date", hidden=True),
               CSlot("offer", "The line offers (the product's shape)", 100, composed=OFFER_SHAPE),
               CSlot("reply", "The caller takes the first", 26, composed="{t1} works for me."),
               CSlot("held", "The line holds it (the product's words)", 60, fixed=SAID_BY_ID["held"].text)),
        readables=((22, ("ask",)), (46, ("offer",)), ("reply", ("reply",)), ("held", ("held",))), exit_frames=20,
        sfx=(Sfx("drop_001.ogg", 0, 0.11, 0.55),),
        cues=lambda v: (lambda s: {"scroll": s, "reply": s + 30, "held": s + 54})(46 + _read(v, "offer")),
        accepted_warnings=_CARD_LIFT,
    ),
    Component(
        id="calendar-approve", kind="proof",
        description="The Calendar page's request card (the caller's made-up first name and the service, \"Asked for:\" "
                    "with the day, date and time, and the product's held note); Approve is pressed and the product says "
                    "it is approved and on the calendar.",
        slots=(CSlot("caller_name", "Caller (made up: a first name)", 20, hidden=True),
               CSlot("service", "Service asked for", 24, options=SERVICES, hidden=True),
               CSlot("t", "Time held", 8, options=OFFER_TIMES, hidden=True),
               CSlot("day", "Day", 9, options=OPEN_DAYS, hidden=True),
               CSlot("date", "Date", 12, form="date", hidden=True),
               CSlot("card_title", "Request title", 48, composed="{caller_name} · {service}"),
               CSlot("asked", "Asked for", 48, composed="Asked for: {day} {date} at {t}"),
               CSlot("held_note", "Held note (the product's words)", 100, fixed=SAID_BY_ID["held_note"].text),
               CSlot("approved", "After Approve (the product's words)", 40, fixed=SAID_BY_ID["approved"].text)),
        readables=((36, ("card_title", "asked", "held_note")), ("approved", ("approved",))),
        sfx=(Sfx("drop_002.ogg", 22, 0.19, 0.55), Sfx("click_002.ogg", "press", 0.01, 0.7)),
        cues=lambda v: (lambda p: {"press": p, "approved": p + 28})(36 + _read(v, "card_title", "asked", "held_note")),
    ),
    Component(
        id="answers-row", kind="proof",
        description="\"Answers your line can give\" with the demo practice's approved price answer switched on, then "
                    "the product's rule that the line may reword an answer but never change a price or a time. Shows "
                    "the owner's approved answer, never the line's words. No writer text.",
        slots=(CSlot("price_q", "An approved question", 40, fixed=SAID_BY_ID["price_question"].text),
               CSlot("price_a", "Its approved answer", 130, fixed=SAID_BY_ID["price_answer"].text),
               CSlot("rule", "The rule (the product's words)", 110, fixed=SAID_BY_ID["answers_rule"].text)),
        readables=((34, ("price_q", "price_a")), (69, ("rule",))),
        sfx=(Sfx("drop_002.ogg", 20, 0.19, 0.55), Sfx("keypress-011.wav", 55, 0.25, 0.5)),
    ),
    Component(
        id="price-cut-off", kind="proof",
        description="A plain line that a reply naming a figure nobody approved is cut off, then the demo card with the "
                    "product's fixed sentence said instead. No writer text.",
        slots=(CSlot("guard", "Framing line", 70, fixed=GUARD_LINE),
               CSlot("unverified", "What the line says instead (the product's words)", 180,
                     fixed=SAID_BY_ID["unverified_price"].text)),
        readables=((30, ("guard",)), (48, ("unverified",))),
        sfx=(Sfx("drop_001.ogg", 28, 0.11, 0.55),),
    ),
    Component(
        id="website-review", kind="proof",
        description="The review screen after the product reads a practice's website: its intro (nothing is used until "
                    "accepted), one answer found, Accept pressed, and the product's line that it is now used on calls. "
                    "No writer text.",
        slots=(CSlot("intro", "The review screen says (the product's words)", 110, fixed=SAID_BY_ID["scan_intro"].text),
               CSlot("price_q", "A question found", 40, fixed=SAID_BY_ID["price_question"].text),
               CSlot("price_a", "Its answer", 130, fixed=SAID_BY_ID["price_answer"].text),
               CSlot("accepted", "After Accept (the product's words)", 64,
                     fixed=ACCEPTED_SHAPE.format(question=SAID_BY_ID["price_question"].text))),
        readables=((36, ("intro",)), (48, ("price_q", "price_a")), ("accepted", ("accepted",))),
        sfx=(Sfx("drop_002.ogg", 34, 0.19, 0.55), Sfx("click_002.ogg", "press", 0.01, 0.7)),
        cues=lambda v: (lambda p: {"press": p, "accepted": p + 30})(
            max(36 + _read(v, "intro"), 48 + _read(v, "price_q", "price_a"))),
    ),
    Component(
        id="facts", kind="statement",
        description="Two plain facts, each under a bar, only from the Features and approved Proof Points.",
        slots=(CSlot("fact1", "Fact 1", 80), CSlot("fact2", "Fact 2", 80)),
        readables=((36, ("fact1",)), (72, ("fact2",))),
        sfx=(Sfx("keypress-019.wav", 22, 0.25, 0.5),),
    ),
    Component(
        id="rule", kind="statement",
        description="One short line in big type under its bar: a rule the product keeps, or the closing line.",
        slots=(CSlot("line", "The line", 48),),
        readables=((30, ("line",)),), min_frames=60,
        sfx=(Sfx("keypress-026.wav", 16, 0.25, 0.5),),
    ),
    Component(
        id="end-card", kind="end",
        description="The end card: the lockup, \"Front Desk\", the \"Demo line\" header, the call to action and the "
                    "link (code). Always last.",
        slots=(CSlot("cta", "Call to action", 40), CSlot("url", "Link", 32, fixed=cap.SHOWN_URL)),
        readables=((32, ("url",)),), exit_frames=0, min_frames=94,
        sfx=(Sfx("drop_001.ogg", 0, 0.11, 0.55),),
    ),
)

BY_COMPONENT: dict[str, Component] = {c.id: c for c in CATALOG}
PROOF = tuple(c.id for c in CATALOG if c.kind == "proof")
OPENERS = tuple(c.id for c in CATALOG if c.kind == "opener")
STORYBOARD = "storyboard"  # Piece.template of a reel composed from components; the scenes are in Piece.script


# ---------------------------------------------------------------- the storyboard


@dataclass
class Scene:
    component: str
    slots: dict[str, str] = field(default_factory=dict)  # the writer's text (hidden choices included)

    @classmethod
    def from_answer(cls, answer: dict) -> "Scene":
        written = answer.get("slots") or {}
        return cls(str(answer.get("component", "")).strip(),
                   {str(k): str(v).strip() for k, v in written.items() if isinstance(v, (str, int, float))})


def resolve(component: Component, written: dict[str, str]) -> dict[str, str]:
    """Every slot's value: the writer's, then the product's words code puts in (fixed, from the line, composed)."""
    values = {s.id: written.get(s.id, "") for s in component.slots if not s.by_code}
    line = BY_ID.get(values.get("line_id", ""))
    for s in component.slots:
        if s.fixed is not None:
            values[s.id] = s.fixed
        elif s.from_line is not None:
            values[s.id] = getattr(line, s.from_line) if line else ""
    for s in component.slots:
        if s.composed is not None:
            try:
                values[s.id] = s.composed.format(**values)
            except (KeyError, IndexError):
                values[s.id] = ""
    return values


def _date_problem(value: str, weekday: str | None, today: date | None = None) -> str | None:
    """With today (a storyboard written for a post), the date must fall in the coming DATE_WINDOW_DAYS and on its
    weekday. Without it (a sample storyboard, a template's own text), any year in the next ten counts, so it never goes
    stale."""
    match = _DATE.match(value)
    if match is None:
        return f'must look like "19 December" (it is "{value}")'
    day, month = int(match.group(1)), _MONTHS.index(match.group(2)) + 1
    if today is not None:
        for year in (today.year, today.year + 1):
            try:
                when = date(year, month, day)
            except ValueError:
                continue
            if 0 <= (when - today).days <= DATE_WINDOW_DAYS:
                if weekday is not None and _DAYS[when.weekday()] != weekday:
                    return f"{value} {when.year} is a {_DAYS[when.weekday()]}, not a {weekday}"
                return None
        return f"{value} is not in the coming {DATE_WINDOW_DAYS} days (today is {today.day} {_MONTHS[today.month - 1]})"
    if weekday is None:
        return None
    for year in range(date.today().year, date.today().year + 11):
        try:
            if _DAYS[date(year, month, day).weekday()] == weekday:
                return None
        except ValueError:
            continue
    return f"{weekday} {value} is not a real day"


def scene_problems(n: int, scene: Scene, today: date | None = None) -> list[str]:
    """What code can check for certain in one scene."""
    where = f"Scene {n} ({scene.component})"
    component = BY_COMPONENT.get(scene.component)
    if component is None:
        return [f"{where}: there is no such component. Use one of: {', '.join(BY_COMPONENT)}."]
    problems = []
    if unknown := sorted(set(scene.slots) - {s.id for s in component.writer_slots}):
        problems.append(f"{where}: no slot named {', '.join(unknown)} (the writer fills only "
                        f"{', '.join(s.id for s in component.writer_slots) or 'nothing'} here).")
    values = resolve(component, scene.slots)
    for s in component.slots:
        value = values.get(s.id, "")
        if not value.strip() and not s.may_be_empty:
            problems.append(f"{where}: {s.label} ({s.id}) is empty.")
            continue
        if len(value) > s.max_length:
            problems.append(f"{where}: {s.label} ({s.id}) is {len(value)} characters; the most is {s.max_length}.")
        if s.options and value not in s.options:
            problems.append(f"{where}: {s.id} must be one of {', '.join(s.options)} (it is {value!r}).")
        if s.form == "time" and not _TIME.match(value):
            problems.append(f'{where}: {s.id} must look like "9:12 PM" (it is "{value}").')
        if s.form == "date":
            weekday = values.get("offer_day") if s.id == "offer_date" else values.get("day")
            if problem := _date_problem(value, weekday if weekday in _DAYS else None, today):
                problems.append(f"{where}: {s.id} {problem}.")
        if s.ungated and (gate := gate_of(value)):
            problems.append(f"{where}: {s.id} trips the product's {gate} refusal: reword it ({value!r}).")
        if not s.hidden:
            for v in check_text(value):
                problems.append(f"{where}: {s.label} ({s.id}): {v.message} (in: {v.excerpt})")
    if component.question:
        line = BY_ID.get(values.get("line_id", ""))
        if line is not None and (problem := question_problem(values.get(component.question, ""), line)):
            problems.append(f"{where}: {problem}")
    times = [values.get(t, "") for t in ("t1", "t2", "t3") if t in values]
    if len(times) == 3 and all(_TIME.match(t) for t in times):
        minutes = [OFFER_TIMES.index(t) if t in OFFER_TIMES else -1 for t in times]
        if minutes != sorted(set(minutes)):
            problems.append(f"{where}: the times offered must be different and in order (they are {', '.join(times)}).")
    return problems


def storyboard_problems(scenes: list[Scene], today: date | None = None) -> list[str]:
    """The storyboard's rules (docs/PLAN.md Topic 9), then every scene's own checks. today: dates must be upcoming."""
    problems = []
    kinds = [BY_COMPONENT[s.component].kind if s.component in BY_COMPONENT else "?" for s in scenes]
    if not MIN_SCENES <= len(scenes) <= MAX_SCENES:
        problems.append(f"A storyboard has {MIN_SCENES} to {MAX_SCENES} scenes (this one has {len(scenes)}).")
    if kinds and kinds[0] != "opener":
        problems.append(f"The first scene must open the reel: {', '.join(OPENERS)}.")
    if not kinds or kinds[-1] != "end" or kinds.count("end") != 1:
        problems.append("The end card comes once, as the last scene.")
    if not any(s.component in PROOF for s in scenes):
        problems.append(f"At least one scene must show the real product: {', '.join(PROOF)}.")
    for n, scene in enumerate(scenes, start=1):
        problems += scene_problems(n, scene, today)
    if not problems:
        seconds = timing(scenes)[-1][0] + timing(scenes)[-1][1]
        seconds /= FPS
        if not MIN_SECONDS <= seconds <= MAX_SECONDS:
            problems.append(f"The reel would last {seconds:.1f} s; it must be {MIN_SECONDS} to {MAX_SECONDS} s. "
                            + ("Use fewer or shorter scenes." if seconds > MAX_SECONDS else "Add a scene."))
    return problems


def scenes_to_json(scenes: list[Scene]) -> list[dict]:
    return [{"component": s.component, "slots": dict(s.slots)} for s in scenes]


def scenes_from_json(data: list[dict]) -> list[Scene]:
    return [Scene(str(d.get("component", "")), {str(k): str(v) for k, v in (d.get("slots") or {}).items()})
            for d in data or []]


def layout(scenes: list[Scene]) -> tuple[dict[str, str], list[str], float]:
    """Without writing anything: every slot's value (prefixed per scene), the texts the viewer reads in order, and the
    length in seconds. The storyboard must already have passed storyboard_problems()."""
    values, shown = {}, []
    for n, scene in enumerate(scenes, start=1):
        component = BY_COMPONENT[scene.component]
        scene_values = resolve(component, scene.slots)
        for s in component.slots:
            value = scene_values.get(s.id, "")
            values[f"s{n}_{s.id}"] = value
            if not s.hidden and value.strip():
                shown.append(value)
    schedule = timing(scenes)
    return values, shown, (schedule[-1][0] + schedule[-1][1]) / FPS


def shown_of(template_id: str | None, variables: dict[str, str], script: str | None) -> list[str]:
    """The texts a piece shows, in order, for the email to marketing and the feedback reader: a template's in its slot
    order, a storyboard's scene by scene (hidden choices left out)."""
    from .script import shown_in_order
    from .templates import TEMPLATES

    template = TEMPLATES.get(template_id or "")
    if template is not None:
        return shown_in_order(variables, template)
    if template_id == "brag" and script:  # a reel the brag agent made: read its page (Piece.script holds the folder)
        from .brag_agent import shown_texts
        try:
            return shown_texts(Path(json.loads(script)["folder"]))
        except (KeyError, ValueError, TypeError):
            pass
    if template_id == STORYBOARD and script:
        try:
            return layout(scenes_from_json(json.loads(script).get("storyboard")))[1]
        except (KeyError, ValueError, TypeError, AttributeError):
            pass
    return [v for v in variables.values() if str(v).strip()]


def timing(scenes: list[Scene]) -> list[tuple[int, int, int]]:
    """(start frame, length in frames, exit frames) for each scene: each starts as the one before begins to leave."""
    out, start = [], 0
    for scene in scenes:
        component = BY_COMPONENT[scene.component]
        length = component.frames(resolve(component, scene.slots))
        out.append((start, length, component.exit_frames))
        start += length - component.exit_frames
    return out


# ---------------------------------------------------------------- the composer


@dataclass
class Composed:
    template: Template  # an ordinary template for this one piece: the renderer, QA and hand-off take it as is
    values: dict[str, str]  # every slot, prefixed per scene (s2_q), the product's words included
    shown: list[str]  # every text the viewer reads, in order (for the captions and the review)
    seconds: float


_PART = re.compile(r'<style>\n?(.*?)</style>.*?<template data-part="body">\n?(.*?)</template>.*?'
                   r'<script data-part="timeline">\n?(.*?)</script>', re.DOTALL)


def _parts(component: Component) -> tuple[str, str, str]:
    match = _PART.search(component.file.read_text(encoding="utf-8"))
    if match is None:
        raise ComposeError([f"{component.file} is not a component file (style, body and timeline)."])
    return match.group(1), match.group(2), match.group(3)


def _fill(text: str, prefix: str, start: int, exit_at: int, cues: dict[str, int]) -> str:
    text = text.replace("__P__", prefix).replace("__S__", str(start)).replace("__E__", str(exit_at))
    for name, frames in cues.items():
        text = text.replace(f"__C_{name}__", str(frames))
    if leftover := re.search(r"__C_\w+__", text):
        raise ComposeError([f"A cue was left unfilled: {leftover.group(0)}."])
    return text


def _show(body: str, prefix: str, values: dict[str, str]) -> str:
    """The scene's text written into its elements, so the check sees exactly what will be rendered."""
    for slot, value in values.items():
        pattern = re.compile(rf'(data-var-text="{re.escape(prefix + slot)}"[^>]*>)[^<]*(<)')
        shown = html.escape(value, quote=False)
        body = pattern.sub(lambda m, v=shown: m.group(1) + v + m.group(2), body)
    return body


def compose(scenes: list[Scene], folder: Path, piece_id: str = "composed") -> Composed:
    """Write the storyboard as one HyperFrames project in folder; raise ComposeError if it breaks a rule."""
    if problems := storyboard_problems(scenes):
        raise ComposeError(problems)
    folder = Path(folder)
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(COMPONENTS_DIR / "assets", folder / "assets")
    shutil.copy2(COMPONENTS_DIR / "hyperframes.json", folder / "hyperframes.json")
    (folder / "meta.json").write_text(json.dumps({"id": piece_id, "name": piece_id}, indent=2) + "\n", encoding="utf-8")
    (folder / "package.json").write_text(json.dumps({"name": piece_id, "private": True, "type": "module"}, indent=2) + "\n",
                                         encoding="utf-8")
    styles, bodies, timelines, audio, variables = {}, [], [], [], []
    values, shown, warnings = {}, [], set()
    sfx_track = 6
    schedule = timing(scenes)
    total = schedule[-1][0] + schedule[-1][1]
    for n, (scene, (start, length, exit_frames)) in enumerate(zip(scenes, schedule, strict=True), start=1):
        component = BY_COMPONENT[scene.component]
        prefix = f"s{n}_"
        scene_values = resolve(component, scene.slots)
        cues = component.cue_frames(scene_values)
        style, body, timeline = _parts(component)
        styles[component.id] = style
        exit_at = start + length - exit_frames
        track = 2 + n % 2
        bodies.append(f'      <div id="{prefix}root" class="clip scene c-{component.id}" data-start="{start / FPS:.3f}" '
                      f'data-duration="{length / FPS:.3f}" data-track-index="{track}" data-hold>\n'
                      f"{_show(_fill(body, prefix, start, exit_at, cues), prefix, scene_values)}      </div>")
        timelines.append(f"      // Scene {n}: {component.id} (f{start} to f{start + length})\n"
                         + _fill(timeline, prefix, start, exit_at, cues))
        for s in component.slots:
            value = scene_values.get(s.id, "")
            values[prefix + s.id] = value
            variables.append({"id": prefix + s.id, "type": "string", "label": f"Scene {n} ({component.id}): {s.label}",
                              "default": value, "maxLength": s.max_length})
            if not s.hidden and value.strip():
                shown.append(value)
        for sound in component.sfx:
            at = start + (cues[sound.at] if isinstance(sound.at, str) else sound.at)
            audio.append(f'      <audio id="{prefix}sfx{sfx_track}" class="clip" src="assets/sfx/{sound.file}" '
                         f'data-start="{at / FPS:.3f}" data-duration="{sound.seconds}" data-track-index="{sfx_track}" '
                         f'data-volume="{sound.volume}"></audio>')
            sfx_track += 1
        warnings |= component.accepted_warnings
    audio.insert(0, f'      <audio id="bgm" class="clip" src="assets/bgm/track.mp3" data-start="0" '
                    f'data-duration="{total / FPS:.3f}" data-track-index="5" data-volume="0.7" data-fade-out="1.6"></audio>')
    page = (COMPONENTS_DIR / "base.html").read_text(encoding="utf-8")
    page = (page.replace("__VARIABLES__", html.escape(json.dumps(variables, ensure_ascii=False), quote=True))
                .replace("__DURATION__", f"{total / FPS:.3f}")
                .replace("__STYLES__", "\n".join(styles.values()))
                .replace("__SCENES__", "\n".join(bodies))
                .replace("__AUDIO__", "\n".join(audio))
                .replace("__TIMELINES__", "\n".join(timelines)))
    (folder / "index.html").write_text(page, encoding="utf-8")
    template = Template(
        id=piece_id, format="reel", folder=folder, scenes=0,
        description="A reel composed from components.",
        hidden=tuple(f"s{n}_{s.id}" for n, scene in enumerate(scenes, start=1)
                     for s in BY_COMPONENT[scene.component].slots if s.hidden),
        accepted_warnings=frozenset({("timeline_track_too_dense", "*"), ("nested_structure_needs_subcomposition", "*"),
                                     *warnings}),
    )
    return Composed(template, values, shown, total / FPS)
