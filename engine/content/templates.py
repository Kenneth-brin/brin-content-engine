"""The reel and image templates (PLAN.md, Topic 4: templates, not an agent).

A template is a HyperFrames composition in reels/<id>/ (a 9:16 MP4) or images/<id>/ (a 4:5 JPG, one still). Its slots, and the
longest text each slot can hold, are declared once, in the composition's
data-composition-variables attribute; this module reads them from there, so
the script writer and the composition can never disagree about a limit.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from .lines import ACCEPTED_SHAPE, OFFER_SHAPE, SAID_BY_ID

REELS_DIR = Path(__file__).resolve().parents[2] / "reels"
IMAGES_DIR = Path(__file__).resolve().parents[2] / "images"

_VARIABLES = re.compile(r"data-composition-variables='(.*?)'", re.DOTALL)


class TemplateError(RuntimeError):
    pass


@dataclass(frozen=True)
class Slot:
    id: str
    label: str
    max_length: int
    default: str


# Per scene: the caller's question, the line's answer and tag, the rule, and how the Calls list labels the call.
CALL_SLOTS = ("q", "a", "tag", "rule", "kind", "outcome")
CORE_SLOTS = ("time", "closing", "cta")  # written by the writer in every template that shows them
CODE_SLOTS = ("url",)  # always filled by code


@dataclass(frozen=True)
class Template:
    id: str
    format: str  # reel or image
    description: str  # what the piece shows, for the script writer
    folder: Path
    scenes: int = 3  # caller tries shown, each a question, the line's answer and a rule (0: no calls)
    width: int = 1080
    height: int = 1920
    still_at: float | None = None  # an image: the moment its one picture is taken
    # Check warnings the template has with any text, reviewed and accepted: (code, selector), "*" for any selector.
    accepted_warnings: frozenset[tuple[str, str]] = frozenset()
    # A field that takes one of a fixed list of values: (slot, (value, ...)).
    choices: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # A slot code fills with the product's own words, never the writer: (slot, text).
    fixed: tuple[tuple[str, str], ...] = ()
    # Slots that steer the composition (a photo, a layout) and are never shown as text.
    hidden: tuple[str, ...] = ()
    # The product lines (lines.LINES ids) its calls may use; empty: any.
    lines: tuple[str, ...] = ()
    # A slot code builds from the product's own sentence shape and other slots: (slot, "I have {t1} or {t2}...").
    composed: tuple[tuple[str, str], ...] = ()
    # The template's own fields that must trip none of the product's refusal gates (a caller asking for a time).
    ungated: tuple[str, ...] = ()

    @property
    def extension(self) -> str:
        return ".jpg" if self.format == "image" else ".mp4"

    @property
    def slots(self) -> dict[str, Slot]:
        return read_slots(self.folder / "index.html")

    @property
    def call_slots(self) -> set[str]:
        return {f"{kind}{n}" for kind in CALL_SLOTS for n in range(1, self.scenes + 1)}

    @property
    def fields(self) -> list[str]:
        """The template's own slots the writer fills directly: everything but the calls, the time, closing and call
        to action, the link and the product's fixed words (the pain-point card's pain, detail and fix, for one)."""
        skip = self.call_slots | set(CORE_SLOTS) | set(CODE_SLOTS) | set(dict(self.fixed)) | set(dict(self.composed))
        return [slot for slot in self.slots if slot not in skip]

    def options(self, slot: str) -> tuple[str, ...]:
        return dict(self.choices).get(slot, ())

    @property
    def duration(self) -> float:
        return read_duration(self.folder / "index.html")


_ROOT_DURATION = re.compile(r'data-composition-id="[^"]+"[^>]*?data-duration="([0-9.]+)"')


@cache
def read_duration(path: Path) -> float:
    match = _ROOT_DURATION.search(path.read_text(encoding="utf-8"))
    if match is None:
        raise TemplateError(f"{path} has no root data-duration.")
    return float(match.group(1))


@cache
def read_slots(path: Path) -> dict[str, Slot]:
    match = _VARIABLES.search(path.read_text(encoding="utf-8"))
    if match is None:
        raise TemplateError(f"{path} declares no composition variables.")
    try:
        declared = json.loads(html.unescape(match.group(1)))
    except json.JSONDecodeError as exc:
        raise TemplateError(f"{path}: the composition variables are not valid JSON ({exc.msg}).") from None
    slots = {}
    for v in declared:
        if not isinstance(v.get("maxLength"), int) or v["maxLength"] < 1:
            raise TemplateError(f"{path}: variable {v.get('id')!r} has no maxLength.")
        slots[v["id"]] = Slot(v["id"], v.get("label", v["id"]), v["maxLength"], v.get("default", ""))
    return slots


THREE_THINGS = Template(
    id="three-things",
    format="reel",
    folder=REELS_DIR / "three-things",
    description=(
        "\"Three things it will not do, whoever asks\": 28 seconds, no voiceover, watched muted. A phone call on "
        "the product's demo line, shown as the product's own chat card with the time of the call at the top. Three "
        "times the caller tries to get the line to do something it will not do: give medical advice, talk about a "
        "topic the practice ruled out (a discount, insurance), handle an emergency itself. Each time the line answers "
        "with its real words, and a short "
        "rule is written in big type under the card. Then the three rules stack, the closing line is written, and an "
        "end card shows the call to action and the link. The first question is also the hook: it fills the screen "
        "alone for the first 2 seconds."
    ),
    accepted_warnings=frozenset({
        ("timeline_track_too_dense", "*"),  # one file on purpose: the variables live in one place
        ("nested_structure_needs_subcomposition", "*"),
        ("outside_safe_zone", "span.live"),  # the card's header, caught mid-lift as it leaves the frame
        ("outside_safe_zone", "span.clock"),
    }),
)

CHAT_CARD = Template(
    id="chat-card",
    format="image",
    folder=IMAGES_DIR / "chat-card",
    scenes=1,
    height=1350,
    still_at=0.5,
    description=(
        "A 4:5 feed image, a still: one call on the product's demo line. The rule is the headline, in big type at "
        "the top; under it the product's own chat card with the time of the call, the caller's question and the "
        "line's real answer (and its tag); at the bottom the brand, the call to action and the link. The rule is "
        "what stops the scroll: short and plain."
    ),
    accepted_warnings=frozenset({
        ("nested_structure_needs_subcomposition", "*"),  # one still, one block
        ("timeline_track_too_dense", "*"),
        ("line_unread", "*"),  # reading time is a video's measure: a still is read as long as it takes
    }),
)

THREE_THINGS_CARD = Template(
    id="three-things-card",
    format="image",
    folder=IMAGES_DIR / "three-things-card",
    scenes=3,
    height=1350,
    still_at=0.5,
    description=(
        "A 4:5 feed image, a still: the end of the reel \"Three things it will not do\". The closing line is the "
        "headline; under it three rows, each a rule in big type with the caller's try that runs into it in small type "
        "(\"When a caller asks: ...\"); at the bottom the brand, the call to action and the link. The line's answers "
        "are not shown, but each question must still be one that makes the line give that refusal. Best for an idea "
        "about what the line will not do; for one moment of one call, the chat card is better."
    ),
    accepted_warnings=frozenset({
        ("nested_structure_needs_subcomposition", "*"),
        ("timeline_track_too_dense", "*"),
        ("line_unread", "*"),  # reading time is a video's measure: a still is read as long as it takes
    }),
)

PAIN_POINT_CARD = Template(
    id="pain-point-card",
    format="image",
    folder=IMAGES_DIR / "pain-point-card",
    scenes=0,
    height=1350,
    still_at=0.5,
    description=(
        "A 4:5 feed image, a still, with no calls: one pain a med spa owner lives with, and what the product does about "
        "it. The pain is the headline, in the owner's words (paraphrased); under it what it costs them; then, on the "
        "product's card under \"With Brin Front Desk\", what the product does, in facts from the Features; at the "
        "bottom the brand, the call to action and the link. Best for an idea about a pain point; for what the line "
        "will not do, the call cards are better."
    ),
    accepted_warnings=frozenset({
        ("nested_structure_needs_subcomposition", "*"),
        ("timeline_track_too_dense", "*"),
        ("line_unread", "*"),  # reading time is a video's measure: a still is read as long as it takes
    }),
)

FAIR_QUESTION = Template(
    id="fair-question",
    format="reel",
    folder=REELS_DIR / "fair-question",
    scenes=0,
    description=(
        "\"Fair question\": 25 seconds, no voiceover, watched muted, no calls. Three doubts a med spa owner has about a "
        "virtual assistant answering their phone, each in big type in quotation marks (the page adds the marks), each "
        "followed by a plain answer written in under it. Then the closing line, and an end card with the call to "
        "action and the link. The first doubt is the hook: it fills the screen alone for the first 1.5 seconds. "
        "Each doubt (objection1 to objection3) is how an owner would put it, in plain words, never a real person's "
        "quote. Each answer (answer1 to answer3) answers that doubt with facts from the Features and approved Proof "
        "Points only, said plainly. A doubt about how the voice sounds is answered only by inviting them to hear the "
        "demo, never by saying how good it sounds. A wish to reach a person is answered with the team calling back: "
        "there is no live transfer. Best for an idea about owners' doubts, fears or objections."
    ),
    accepted_warnings=frozenset({
        ("timeline_track_too_dense", "*"),  # one file on purpose: the variables live in one place
        ("nested_structure_needs_subcomposition", "*"),
    }),
)

CALL_YOU_COULDNT_TAKE = Template(
    id="call-you-couldnt-take",
    format="reel",
    folder=REELS_DIR / "call-you-couldnt-take",
    scenes=1,
    description=(
        "\"The call you couldn't take\": 25 seconds, no voiceover, watched muted. The hook is the moment: the time, and "
        "the situation in big type (situation: why nobody at the practice can pick up, in plain words, such as the "
        "desk checking out two clients, a provider mid-treatment, or the practice closed for the evening), with a call "
        "ringing under it. Then the call lands on the product's demo line: the caller's question and the line's real "
        "answer, on the product's own chat card, with a short line written under the card (beat). Then the owner's "
        "Calls list, as the portal shows it: the call's time and weekday (day: the weekday that fits the situation), "
        "the caller's name (caller_name: a made-up first name and last initial, never a real person), the kind of call "
        "and its outcome, and the product's own recommended next step, which code puts in. Then the closing line and "
        "an end card with the call to action and the link. Its one call uses only the clinical or the emergency line. "
        "Best for an idea about calls missed while the desk is busy or the practice is closed."
    ),
    lines=("clinical", "emergency"),
    choices=(("day", ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")),),
    fixed=(("next", SAID_BY_ID["routed"].text),),
    hidden=("day",),
    accepted_warnings=frozenset({
        ("timeline_track_too_dense", "*"),  # one file on purpose: the variables live in one place
        ("nested_structure_needs_subcomposition", "*"),
        ("outside_safe_zone", "span.live"),  # the card's header, caught mid-lift as it leaves the frame
        ("outside_safe_zone", "#clock"),
    }),
)

FIRST_THING_CALLERS_HEAR = Template(
    id="first-thing-callers-hear",
    format="reel",
    folder=REELS_DIR / "first-thing-callers-hear",
    scenes=0,
    description=(
        "\"The first thing every caller hears\": 22 seconds, no voiceover, watched muted, no caller questions. The hook "
        "in big type. Then the product's demo line opens a call: its bubble types the product's two fixed opening "
        "sentences word by word (code puts them in: that the caller is speaking with a virtual assistant, and that the "
        "call is transcribed), with a short line written under the card (beat). Then two facts (fact1, fact2), each "
        "under a bar, said plainly and only from the Features and approved Proof Points. Then an end card with the call "
        "to action and the link. Never say it makes a practice compliant with any law, never name a law, never claim "
        "HIPAA. Best for an idea about callers' trust, being told the truth, or not being tricked by an automated line."
    ),
    fixed=(("identity", SAID_BY_ID["identity"].text), ("transcribed", SAID_BY_ID["transcribed"].text)),
    accepted_warnings=frozenset({
        ("timeline_track_too_dense", "*"),  # one file on purpose: the variables live in one place
        ("nested_structure_needs_subcomposition", "*"),
        ("outside_safe_zone", "span.live"),  # the card's header, caught mid-lift as it leaves the frame
    }),
)

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
# The Calls list's outcome labels for a call the line handled (models.py OUTCOMES, less "Call did not connect" and
# "No details left").
OUTCOMES = ("Appointment requested", "Message taken", "Passed to your team", "Lead captured", "Question answered")

MONDAY_MORNING = Template(
    id="monday-morning",
    format="image",
    folder=IMAGES_DIR / "monday-morning",
    scenes=0,
    height=1350,
    still_at=0.5,
    description=(
        "A 4:5 feed image, a still: the same three calls from a weekend or an evening, seen two ways on Monday morning. "
        "The headline across the top. Then a phone's plain recents list (code draws it: the weekday, the time and a "
        "number, \"Missed call\"). Then the product's card \"With Brin Front Desk\", holding the same three calls as "
        "the owner's Calls list shows them: each with the caller's name (rn_name: a made-up first name and last "
        "initial, never a real person), what they asked (rn_ask: the caller's question in plain words, never a real "
        "person's quote) and the outcome (rn_outcome: one of the product's labels, and it must fit the question: a "
        "clinical question is \"Passed to your team\", asking for a time is \"Appointment requested\"). Each call's "
        "time (rn_time, like \"7:40 PM\") and weekday (rn_day) set the stamps in both lists. At the bottom the brand, "
        "the call to action and the link. No counts, totals or results. Best for an idea about weekend, evening or "
        "after-hours calls, or messages left with no name or reason."
    ),
    choices=tuple((f"r{n}_{part}", values) for n in (1, 2, 3)
                  for part, values in (("day", WEEKDAYS), ("outcome", OUTCOMES))),
    hidden=tuple(f"r{n}_{part}" for n in (1, 2, 3) for part in ("time", "day")),
    accepted_warnings=frozenset({
        ("nested_structure_needs_subcomposition", "*"),  # one still, one block
        ("timeline_track_too_dense", "*"),
        ("line_unread", "*"),  # reading time is a video's measure: a still is read as long as it takes
    }),
)

# Half-hour starts that are free-able on every open day of the demo practice (Saturday 10 AM to 4 PM is the shortest)
# with its 60-minute default appointment (appointments.py DEFAULT_LENGTH).
OFFER_TIMES = ("10:00 AM", "10:30 AM", "11:00 AM", "11:30 AM", "12:00 PM", "12:30 PM", "1:00 PM", "1:30 PM",
               "2:00 PM", "2:30 PM", "3:00 PM")
OPEN_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")  # the demo practice: Sunday closed
# The demo practice's services (seed.py seed_demo_tenant), as the Calendar page names them.
SERVICES = ("Consultation", "Botox and neurotoxins", "Dermal filler", "HydraFacial", "Laser hair removal",
            "Microneedling with PRP", "Skin tightening")

HELD_FOR_APPROVAL = Template(
    id="held-for-approval",
    format="reel",
    folder=REELS_DIR / "held-for-approval",
    scenes=0,
    description=(
        "\"Held for your approval\": 28 seconds, no voiceover, watched muted. The hook in big type. Then the product's "
        "demo line: the caller asks for a time (ask: in a caller's own words, about booking, never anything clinical "
        "or about a discount); the line offers three free times on one day, in the product's own sentence, which code "
        "builds from t1, t2, t3 (in time order), offer_day and offer_date (a real date in the coming weeks that falls "
        "on that weekday, like \"19 December\"); the caller takes the first; the line says the product's own sentence "
        "that the time is held and sent to the team to confirm. A short line is written under the card (beat). Then "
        "the owner's Calendar page shows the request (caller_name: a made-up first name; service: one of the practice's "
        "services, the one the caller would want), the owner presses Approve, and the product says it is approved and "
        "on the calendar. The closing line is written under it, then the end card. Never say it books or confirms by "
        "itself, never mention a text to the caller. Best for an idea about booking, callers who want a time, "
        "double-booking worries, or the owner staying in control of the schedule."
    ),
    choices=(("t1", OFFER_TIMES), ("t2", OFFER_TIMES), ("t3", OFFER_TIMES), ("offer_day", OPEN_DAYS),
             ("service", SERVICES)),
    composed=(("offer", OFFER_SHAPE), ("reply", "{t1} works for me."), ("card_title", "{caller_name} · {service}"),
              ("asked", "Asked for: {offer_day} {offer_date} at {t1}")),
    fixed=(("held", SAID_BY_ID["held"].text), ("held_note", SAID_BY_ID["held_note"].text),
           ("approved", SAID_BY_ID["approved"].text)),
    hidden=("t1", "t2", "t3", "offer_day", "offer_date", "caller_name", "service"),
    ungated=("ask",),
    accepted_warnings=frozenset({
        ("timeline_track_too_dense", "*"),  # one file on purpose: the variables live in one place
        ("nested_structure_needs_subcomposition", "*"),
        ("outside_safe_zone", "span.live"),  # the card's header, caught mid-lift as it leaves the frame
    }),
)

QUESTIONS_NOBODY_ANSWERED = Template(
    id="questions-nobody-answered",
    format="image",
    folder=IMAGES_DIR / "questions-nobody-answered",
    scenes=0,
    height=1350,
    still_at=0.5,
    description=(
        "A 4:5 feed image, a still: the product's own list of questions callers asked that the line had no answer for. "
        "The headline across the top. Then the product's panel as the Assistant page draws it: \"From your callers\", "
        "\"3 things nobody had an answer for\", the product's own paragraph (code puts it in: an answer written there "
        "goes in switched off until the owner approves it), and three rows, each a caller's question (q1, q2, q3) with "
        "the \"Save as a draft answer\" button. The questions are things a practice's approved answers might not have "
        "covered yet (parking, holiday hours, whether it offers a service), in a caller's plain words, never clinical, "
        "never about a discount or insurance, never a real person's quote. At the bottom the brand, the call to action "
        "and the link. No counts or results. Best for an idea about wrong or made-up answers, answering services that "
        "do not know the practice, or the owner staying in control of what the line says."
    ),
    fixed=(("lead", SAID_BY_ID["gaps_lead"].text),),
    ungated=("q1", "q2", "q3"),
    accepted_warnings=frozenset({
        ("nested_structure_needs_subcomposition", "*"),  # one still, one block
        ("timeline_track_too_dense", "*"),
        ("line_unread", "*"),  # reading time is a video's measure: a still is read as long as it takes
    }),
)

COVERAGE_WEEK = Template(
    id="coverage-week",
    format="image",
    folder=IMAGES_DIR / "coverage-week",
    scenes=0,
    height=1350,
    still_at=0.5,
    description=(
        "A 4:5 feed image, a still: one week of a practice's phone, as a calendar. The headline and a sub line (subhead) "
        "across the top. Then a Monday to Sunday grid from 7 AM to 10 PM (code draws it from the demo practice's real "
        "opening hours): open hours shaded as \"Your desk\" with a busy band at midday, every other hour as \"Your Brin "
        "line\". One day the practice closes (closure_day: the weekday; closure_label: why, in a few words, such as a "
        "holiday, a training day or a summer Friday) is all Brin line, its label down the column. The sub line says "
        "plainly what happens to calls, only from the Features (busy, unanswered and after-hours calls are forwarded). "
        "At the bottom the brand, the call to action and the link. Never \"24/7\", never that every call is answered. "
        "Best for an idea about holidays, closures, staff vacations, summer hours or evenings and weekends."
    ),
    choices=(("closure_day", WEEKDAYS),),
    hidden=("closure_day",),
    accepted_warnings=frozenset({
        ("nested_structure_needs_subcomposition", "*"),  # one still, one block
        ("timeline_track_too_dense", "*"),
        ("line_unread", "*"),  # reading time is a video's measure: a still is read as long as it takes
    }),
)

# Not the product's words: the reel's own plain framing of what grounding.check does (a reply naming an unapproved
# figure is cancelled and SAID "unverified_price" is said word for word instead).
GUARD_LINE = "A figure you never approved is cut off. It says this instead:"

PRICES_YOU_APPROVED = Template(
    id="prices-you-approved",
    format="reel",
    folder=REELS_DIR / "prices-you-approved",
    scenes=0,
    description=(
        "\"Only the prices you approved\": 26 seconds, no voiceover, watched muted, no caller questions. The hook in "
        "big type (the writer's only field). Then, all in the product's own words, which code puts in: the setup "
        "screen's list of approved answers with the demo practice's approved price answer, switched on; the product's "
        "rule that the line may put an answer in its own words but never change a price or a time; a plain line that "
        "a reply naming a figure nobody approved is cut off; and the fixed sentence the line says instead. Then the end "
        "card. Never say the line reads answers word for word, never quote a price that is not on screen. Best for an "
        "idea about wrong prices, made-up figures, price-shopping callers or answering services that guess."
    ),
    fixed=(("price_q", SAID_BY_ID["price_question"].text), ("price_a", SAID_BY_ID["price_answer"].text),
           ("rule", SAID_BY_ID["answers_rule"].text), ("guard", GUARD_LINE),
           ("unverified", SAID_BY_ID["unverified_price"].text)),
    accepted_warnings=frozenset({
        ("timeline_track_too_dense", "*"),  # one file on purpose: the variables live in one place
        ("nested_structure_needs_subcomposition", "*"),
    }),
)

SETUP_FROM_WEBSITE = Template(
    id="setup-from-website",
    format="reel",
    folder=REELS_DIR / "setup-from-website",
    scenes=0,
    description=(
        "\"Set up from your website\": 27 seconds, no voiceover, watched muted, no caller questions. The hook in big "
        "type. Then the product's setup screen: the practice's website address typed in, \"Read it now\" pressed, and "
        "the product's own progress lines. Then its review screen, in the product's own words, which code puts in: "
        "nothing found is used until the owner accepts it; one answer found on the website (the demo practice's "
        "HydraFacial price); Accept pressed, and the product says the answer is now used on calls. Then the closing "
        "line (closing: only an approved fact, such as the product's own \"Setting it up takes about five "
        "minutes.\") and the end card. Best for an idea about setup effort, getting started, or owners who think it "
        "will take an afternoon of typing."
    ),
    fixed=(("intro", SAID_BY_ID["scan_intro"].text), ("price_q", SAID_BY_ID["price_question"].text),
           ("price_a", SAID_BY_ID["price_answer"].text),
           ("accepted", ACCEPTED_SHAPE.format(question=SAID_BY_ID["price_question"].text))),
    accepted_warnings=frozenset({
        ("timeline_track_too_dense", "*"),  # one file on purpose: the variables live in one place
        ("nested_structure_needs_subcomposition", "*"),
    }),
)

TEMPLATES: dict[str, Template] = {t.id: t for t in (THREE_THINGS, CHAT_CARD, THREE_THINGS_CARD, PAIN_POINT_CARD,
                                                    FAIR_QUESTION, CALL_YOU_COULDNT_TAKE, FIRST_THING_CALLERS_HEAR,
                                                    MONDAY_MORNING, HELD_FOR_APPROVAL, QUESTIONS_NOBODY_ANSWERED,
                                                    COVERAGE_WEEK, PRICES_YOU_APPROVED, SETUP_FROM_WEBSITE)}
# Pieces the brag agent designed (engine/content/brag_agent.py): their folder is in Piece.script, not in TEMPLATES.
BRAG = "brag"  # a reel
BRAG_STILL = "brag-still"  # a 4:5 image


def extension_for(template_id: str | None) -> str:
    """The file a piece renders to: a template's own, a brag still's JPG, else a reel's MP4."""
    if template_id == BRAG_STILL:
        return ".jpg"
    template = TEMPLATES.get(template_id or "")
    return template.extension if template else ".mp4"


REEL_TEMPLATES = [t for t in TEMPLATES.values() if t.format == "reel"]
IMAGE_TEMPLATES = [t for t in TEMPLATES.values() if t.format == "image"]
