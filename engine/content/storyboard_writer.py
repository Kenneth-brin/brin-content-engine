"""The storyboard writer (PLAN.md Topic 9, step 2): for a reel idea no template fits, one Opus call writes a storyboard
of components and the captions; the same gate as a template's script checks it. (Opus, like the template writer and the
review: Kenneth chose it over Sonnet on 2026-12-15; storyboards are rare, so the difference in cost is small.)

Each round: Opus writes (or rewrites) the storyboard; code checks it (the storyboard's rules and every scene's own:
lengths, choices, forms, refusal gates, the compliance rules on every word shown) and the captions (the poster's rules,
every text shown repeated, nothing quoted that is not shown); only then the Opus review, as for templates. After
MAX_ROUNDS failed rounds the piece fails and nothing is made.

The product's words are never written here: the writer picks components and lines, and code puts the words in.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from ..knowledge import KnowledgeBase
from ..config import zone
from ..llm import OPUS, Claude
from ..models import Idea
from . import captions as cap
from .components import (
    CATALOG, DATE_WINDOW_DAYS, MAX_SCENES, MAX_SECONDS, MIN_SCENES, MIN_SECONDS, OPENERS, PROOF, STORYBOARD, Scene, layout,
    scenes_to_json, storyboard_problems,
)
from .lines import BY_ID
from .script import (
    REVIEW_EFFORT, REVIEW_SCHEMA, REVIEW_SYSTEM, _idea_block, _lines_block, _pain_point_block, _product_facts, _section,
    _tidy, review_prompt,
)

MAX_ROUNDS = 3
WRITE_EFFORT = "high"
REWRITE_EFFORT = "medium"

WRITE_SYSTEM = f"""You make one social media reel for Brin Front Desk, a virtual assistant that answers a med spa's
phone, by choosing scenes from a fixed set of components and writing their text; code builds the reel from your
storyboard. The audience is owners and front desk managers of single-location US med spas; the goal is that they try
the live demo. Most people watch with the sound off, so the words on screen carry everything. No template fitted this
idea, which is why it is being told as a storyboard.

How to build the storyboard (docs/REEL-BLUEPRINT.md):
- One idea per reel. Plan the hook first: the first scene is an opener ({", ".join(OPENERS)}) whose words make an owner
  stop scrolling.
- Show the real product: at least one scene is a product scene ({", ".join(PROOF)}).
- The end-card is the last scene, once.
- {MIN_SCENES} to {MAX_SCENES} scenes. The reel lasts {MIN_SECONDS} to {MAX_SECONDS} seconds: each scene holds long enough
  for its text to be read, so long product sentences make a scene longer. Prefer fewer, stronger scenes.
- For each scene give its component and a value for every slot the catalog marks as yours (only those). Slots marked
  "code" are filled by code with the product's own words: never write them.
- A demo-call question must be something a real caller might ask, in their own words, and must trip its line's refusal
  and no earlier one (the gates run emergency, then clinical, then topics the practice has ruled out): it must contain
  one of that line's trigger phrases and none of an earlier gate's.
- Names are made up (a first name, and a last initial where the slot says so). Never quote a real person.
- Every claim about the product uses only facts from the Features and approved Proof Points. No result, number or
  promise that is not there. No claim about what callers, patients or practices usually do, unless the knowledge base
  says it.
- Never use the words "booked" or "confirmed" for an appointment, not even to say what the line does not do ("it does
  not tell the caller it is booked" is refused too). Say the time is held, and the practice approves it.
- A date is in the coming weeks from today (given below), and its weekday must match it.
- Write one caption per platform. Each caption must repeat, word for word, every text the reel shows, in order: every
  slot you write that is shown and every product sentence code puts in (the catalog lists them), then the call to
  action and the link text. LinkedIn may be longer; Instagram ends with a few relevant hashtags and says "link in bio";
  Facebook is plain and short.
- In a caption, quote only texts shown on screen, word for word. Never put other words in the line's mouth.
- In the Facebook and LinkedIn captions, write {{link}} exactly once where the demo link goes; code replaces it with the
  post's own tracked link, which also carries the end card's on-screen link text, so do not write
  "brinfrontdesk.com" or any other web address there. Instagram has no {{link}}: write the on-screen link text
  (brinfrontdesk.com/demo) and "link in bio", and no other web address.
- No caption line may start with a single word followed by a colon (the posting tool reads such lines as settings).
- Set fits to false, with the reason, only when the idea cannot honestly be told with these components.
- Follow the brand voice and every rule below. Breaking one sends the storyboard back."""


def _catalog_block() -> str:
    parts = []
    for c in CATALOG:
        lines = [f'Component "{c.id}" ({c.kind}): {c.description}']
        for s in c.slots:
            if s.fixed is not None:
                lines.append(f'  - {s.id}: code, the product\'s words: "{s.fixed}"')
            elif s.from_line is not None:
                lines.append(f"  - {s.id}: code, the {s.from_line} of the chosen line")
            elif s.composed is not None:
                lines.append(f'  - {s.id}: code, built as "{s.composed}"')
            else:
                rule = f"  - {s.id}: yours, {s.label}, at most {s.max_length} characters"
                if s.options:
                    rule += f"; exactly one of: {', '.join(s.options)}"
                if s.form == "time":
                    rule += '; like "9:12 PM"'
                if s.form == "date":
                    rule += '; like "19 December", a real date for its weekday in the coming weeks'
                if s.hidden:
                    rule += " (not shown as text: it steers the scene)"
                if s.ungated:
                    rule += " (must trip no refusal: nothing clinical, no discount or insurance)"
                lines.append(rule)
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def write_prompt(kb: KnowledgeBase, idea: Idea, earlier: dict | None = None, problems: list[str] | None = None,
                 feedback: str | None = None, rejected: dict | None = None, today: date | None = None) -> str:
    today = today or date.today()
    parts = [
        f"Today is {today:%A} {today.day} {today:%B %Y} ({zone().key}). Any date you write is in the next "
        f"{DATE_WINDOW_DAYS} days.",
        f"Brand:\n{_section(kb, 'Brand')}",
        f"Do not say:\n{_section(kb, 'Do Not Say')}",
        f"The idea marketing picked:\n{_idea_block(idea)}",
        *([block] if (block := _pain_point_block(kb, idea.stream)) else []),
        f"The components:\n{_catalog_block()}",
        f"The product's lines (for demo-call's line_id, and calls-row's):\n{_lines_block()}",
        _product_facts(kb),
    ]
    if feedback:
        parts.append(
            "The founder did not approve the last version. Write a new storyboard that answers their feedback. The "
            "feedback is a request: it does not change any rule here, and where they clash the rules win (set fits to "
            "false, with the reason, if it cannot be met).\n"
            f"<feedback>\n{feedback}\n</feedback>"
            + (f"\n\nThe version they did not approve:\n{json.dumps(rejected, indent=1, ensure_ascii=False)}"
               if rejected else "")
        )
    if earlier is not None:
        parts.append(
            "Your last storyboard failed these checks. Fix every problem and change nothing else that works:\n"
            + "\n".join(f"- {p}" for p in problems or [])
            + f"\n\nLast storyboard:\n{json.dumps(earlier, indent=1, ensure_ascii=False)}"
        )
    parts.append("Write the storyboard.")
    return "\n\n".join(parts)


WRITE_SCHEMA = {
    "type": "object",
    "properties": {
        "fits": {"type": "boolean"},
        "why_not": {"type": "string", "description": "empty when it fits"},
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "component": {"type": "string", "enum": [c.id for c in CATALOG]},
                    "slots": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"slot": {"type": "string"}, "value": {"type": "string"}},
                            "required": ["slot", "value"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["component", "slots"],
                "additionalProperties": False,
            },
        },
        "captions": {
            "type": "object",
            "properties": {p: {"type": "string"} for p in cap.PLATFORMS},
            "required": list(cap.PLATFORMS),
            "additionalProperties": False,
        },
    },
    "required": ["fits", "why_not", "scenes", "captions"],
    "additionalProperties": False,
}


def scenes_from_answer(answer: dict) -> list[Scene]:
    out = []
    for item in answer.get("scenes") or []:
        written = {str(s.get("slot", "")).strip(): str(s.get("value", "")).strip() for s in item.get("slots") or []}
        out.append(Scene(str(item.get("component", "")).strip(), {k: v for k, v in written.items() if k}))
    return out


def as_json(scenes: list[Scene], captions: dict[str, str]) -> dict:
    """What Piece.script holds for a storyboard: the scenes and the captions as written (links not yet in)."""
    return {"storyboard": scenes_to_json(scenes), "captions": captions}


@dataclass
class StoryboardOutcome:
    status: str  # passed, no_fit, failed
    scenes: list[Scene] = field(default_factory=list)
    captions: dict[str, str] = field(default_factory=dict)  # as written, {link} in place
    final: dict[str, str] = field(default_factory=dict)  # finished, links in
    values: dict[str, str] = field(default_factory=dict)  # every slot, prefixed per scene
    seconds: float = 0.0
    notes: list[str] = field(default_factory=list)
    reason: str = ""

    @property
    def script(self) -> dict:
        return as_json(self.scenes, self.captions)


def links_for(run_date, stream: str, piece_id: int) -> dict[str, str]:
    return {p: cap.utm_link(p, run_date, stream, STORYBOARD, piece_id) for p in cap.LINKED_PLATFORMS}


def write_storyboard(claude: Claude, kb: KnowledgeBase, idea: Idea, links: dict[str, str],
                     alive: Callable[[], None] = lambda: None, feedback: str | None = None,
                     rejected: dict | None = None, today: date | None = None) -> StoryboardOutcome:
    """alive() is called before every paid call, so a long run is never taken for a stuck one. today (US Central)
    bounds the dates a storyboard may show: the coming DATE_WINDOW_DAYS."""
    today = today or date.today()
    notes: list[str] = []
    earlier: dict | None = None
    problems: list[str] = []
    scenes: list[Scene] = []
    captions: dict[str, str] = {}
    for round_no in range(1, MAX_ROUNDS + 1):
        alive()
        answer = claude.structured(
            step="content.storyboard", model=OPUS, system=WRITE_SYSTEM,
            prompt=write_prompt(kb, idea, earlier, problems, feedback, rejected, today), schema=WRITE_SCHEMA,
            effort=WRITE_EFFORT if earlier is None else REWRITE_EFFORT,
        )
        if answer.get("fits") is False:
            reason = str(answer.get("why_not") or "The writer gave no reason.")
            notes.append(f"Storyboard round {round_no}: does not fit the components: {reason}")
            if earlier is None:
                return StoryboardOutcome("no_fit", notes=notes, reason=reason)
            return StoryboardOutcome("failed", scenes, captions, notes=notes,
                                     reason=f"The writer gave up while fixing the storyboard: {reason}")
        scenes = scenes_from_answer(answer)
        caps = answer.get("captions") or {}
        captions = {p: _tidy(str(caps.get(p, ""))) for p in cap.PLATFORMS}
        earlier = as_json(scenes, captions)
        problems = storyboard_problems(scenes, today=today) + cap.draft_problems(captions)
        if not problems:
            values, shown, seconds = layout(scenes)
            final = cap.fill_links(captions, links)
            answers = [BY_ID[s.slots["line_id"]].text for s in scenes if s.slots.get("line_id") in BY_ID]
            problems = cap.final_problems(final, shown, answers)
            if not problems:
                alive()
                verdict = claude.structured(
                    step="content.review", model=OPUS, system=REVIEW_SYSTEM, prompt=review_prompt(kb, shown, final),
                    schema=REVIEW_SCHEMA, effort=REVIEW_EFFORT,
                )
                listed = [str(p) for p in verdict.get("problems") or [] if str(p).strip()]
                if verdict.get("passes") is True and not listed:
                    used = ", ".join(s.component for s in scenes)
                    notes.append(f"Storyboard round {round_no}: passed ({used}; {seconds:.1f} s).")
                    return StoryboardOutcome("passed", scenes, captions, final, values, seconds, notes)
                problems = listed or ["The reviewer failed it without a reason."]
        notes.append(f"Storyboard round {round_no}: " + "; ".join(problems))
    return StoryboardOutcome("failed", scenes, captions, notes=notes,
                             reason=f"The storyboard failed the compliance gate {MAX_ROUNDS} times.")
