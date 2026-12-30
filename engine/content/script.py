"""The structured script (PLAN.md, Topic 4): one Opus call fills a template's
slots and writes the captions; the compliance gate checks it, second pass.

Each round: Claude writes (or rewrites) the script; code checks it (slot
limits, the compliance rules on every word shown and every caption, the
captions' own rules); only a script that passes those goes to the LLM review.
After MAX_ROUNDS failed rounds the piece fails and nothing is made.

The product's answers are never written here: the script picks them from
lines.LINES by id, code puts the product's own words in, and each caller
question must be one that makes the demo line say that answer. Captions may
quote only what is shown on screen.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from ..compliance import check_text
from ..knowledge import KnowledgeBase
from ..llm import OPUS, Claude
from ..models import Idea
from . import captions as cap
from .lines import BY_ID, LINES, TRIGGERS, gate_of, question_problem
from .templates import Template

MAX_ROUNDS = 3
STATEMENTS = ("pain", "detail", "fix")  # what a template without calls says (images/pain-point-card)
# The answer's own keys; any other key is one of a template's fields (Template.fields), pain, detail and fix included.
SCRIPT_KEYS = ("template", "fits", "why_not", "time", "scenes", "closing", "cta", "captions")
WRITE_EFFORT = "high"
REWRITE_EFFORT = "medium"
REVIEW_EFFORT = "high"  # a miss here is a rule broken in public
_TIME = re.compile(r"^(?:1[0-2]|[1-9]):[0-5]\d (?:AM|PM)$")


def _section(kb: KnowledgeBase, name: str) -> str:
    return kb.sections.get(name, "").strip()


# ---------------------------------------------------------------- the script


def _tidy(caption: str) -> str:
    """No spaces at line ends: the poster trims every line of post.txt, so a caption keeps exactly what posts."""
    return "\n".join(line.rstrip() for line in caption.strip().splitlines())


@dataclass
class ReelScript:
    """The script of one post, a reel or an image: what its template shows, and its captions."""

    time: str
    scenes: list[dict]  # {question, line_id, rule}
    closing: str
    cta: str
    captions: dict[str, str]  # with {link} still in place on Facebook and LinkedIn
    statements: dict[str, str] = field(default_factory=dict)  # the template's own fields (pain, detail, fix, ...)

    @classmethod
    def from_answer(cls, answer: dict) -> "ReelScript":
        caps = answer.get("captions") or {}
        fields = {k: str(v).strip() for k, v in answer.items()
                  if k not in SCRIPT_KEYS and isinstance(v, (str, int, float)) and not isinstance(v, bool)}
        return cls(
            time=str(answer.get("time", "")).strip(),
            scenes=[{k: str(s.get(k, "")).strip() for k in ("question", "line_id", "rule")} for s in answer.get("scenes") or []],
            closing=str(answer.get("closing", "")).strip(),
            cta=str(answer.get("cta", "")).strip(),
            captions={p: _tidy(str(caps.get(p, ""))) for p in cap.PLATFORMS},
            statements={**{k: "" for k in STATEMENTS}, **fields},
        )

    def as_json(self) -> dict:
        return {"time": self.time, "scenes": self.scenes, "closing": self.closing, "cta": self.cta,
                **self.statements, "captions": self.captions}

    def variables(self, template: Template | None = None) -> dict[str, str]:
        """The template's slots, filled (only those it has, when given). Answers and tags come from the product,
        never from the script."""
        values = {"time": self.time, "closing": self.closing, "cta": self.cta, "url": cap.SHOWN_URL, **self.statements}
        for n, scene in enumerate(self.scenes[:template.scenes if template else 3], start=1):
            line = BY_ID.get(scene["line_id"])
            values[f"q{n}"] = scene["question"]
            values[f"a{n}"] = line.text if line else ""
            values[f"tag{n}"] = line.tag if line else ""
            values[f"rule{n}"] = scene["rule"]
            values[f"kind{n}"] = line.kind if line else ""
            values[f"outcome{n}"] = line.outcome if line else ""
        if template is not None:
            values.update(dict(template.fixed))  # the product's own words, whatever the script says
            for slot, shape in template.composed:  # the product's sentence shapes, filled from the other slots
                try:
                    values[slot] = shape.format(**values)
                except (KeyError, IndexError):
                    values[slot] = ""
            values = {k: v for k, v in values.items() if k in template.slots}
        return values


def shown_in_order(variables: dict[str, str], template: Template) -> list[str]:
    """Every text the viewer reads, in the template's order. Empty tags show nothing; hidden slots are not text."""
    return [variables.get(slot, "") for slot in template.slots
            if slot not in template.hidden and variables.get(slot, "").strip()]


def script_problems(script: ReelScript, template: Template) -> list[str]:
    """What code can check for certain, before the links go in."""
    problems = []
    if len(script.scenes) != template.scenes:
        problems.append(f"There must be exactly {template.scenes} scenes (there are {len(script.scenes)}).")
    ids = [s["line_id"] for s in script.scenes]
    if unknown := [i for i in ids if i not in BY_ID]:
        problems.append(f"Unknown line ids: {', '.join(unknown)}. Use only the ids given.")
    elif template.lines and (barred := [i for i in ids if i not in template.lines]):
        problems.append(f"This template uses only the lines {', '.join(template.lines)} (not {', '.join(barred)}).")
    if len(set(ids)) != len(ids):
        problems.append("Each scene must use a different line.")
    for scene in script.scenes:
        line = BY_ID.get(scene["line_id"])
        if line is not None and (problem := question_problem(scene["question"], line)):
            problems.append(problem)
    if "time" in template.slots and not _TIME.match(script.time):
        problems.append(f'The time must look like "9:12 PM" (it is "{script.time}").')
    variables = script.variables(template)
    for slot_id in template.slots:  # a template's own times (r1_time, ...) are held to the same form
        if slot_id.endswith("_time") and not _TIME.match(variables.get(slot_id, "")):
            problems.append(f'{slot_id} must look like "9:12 PM" (it is "{variables.get(slot_id, "")}").')
        if slot_id.endswith("_date") and (problem := _date_problem(slot_id, variables, template)):
            problems.append(problem)
    offered = [variables.get(f"t{n}", "") for n in range(1, 10) if f"t{n}" in template.slots]  # times the line offers
    minutes = [_minutes(t) for t in offered]
    if len(offered) > 1 and None not in minutes and minutes != sorted(set(minutes)):
        problems.append(f"The times offered must be different and in order, earliest first (they are {', '.join(offered)}).")
    for slot_id in template.ungated:
        if gate := gate_of(variables.get(slot_id, "")):
            problems.append(f"{slot_id} trips the product's {gate} refusal, so the line would refuse it: reword it "
                            f"({variables.get(slot_id, '')!r}).")
    for slot_id, slot in template.slots.items():
        value = variables.get(slot_id, "")
        if not value.strip() and not slot_id.startswith("tag"):
            problems.append(f"{slot.label} ({slot_id}) is empty.")
        elif len(value) > slot.max_length:
            problems.append(f"{slot.label} ({slot_id}) is {len(value)} characters; the most is {slot.max_length}: {value!r}")
        if (options := template.options(slot_id)) and value not in options:
            problems.append(f"{slot.label} ({slot_id}) must be one of {', '.join(options)} (it is {value!r}).")
        for v in check_text(value):
            problems.append(f"{slot.label} ({slot_id}): {v.message} (in: {v.excerpt})")
    problems += cap.draft_problems(script.captions)
    return problems


_DATE = re.compile(r"^([1-9]|[12]\d|3[01]) (January|February|March|April|May|June|July|August|September|October|"
                   r"November|December)$")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _minutes(said: str) -> int | None:
    """Minutes after midnight of a time written like "9:12 PM", or None."""
    if not _TIME.match(said):
        return None
    clock, half = said.split()
    hour, minute = (int(part) for part in clock.split(":"))
    return (hour % 12 + (12 if half == "PM" else 0)) * 60 + minute


def _date_problem(slot_id: str, variables: dict[str, str], template: Template) -> str | None:
    """A date is written as the product writes one ("19 December"); beside a weekday slot (offer_day for
    offer_date) the two must name a real day. Any year in the next ten counts, so a template's own default text
    never goes stale; the writer is asked for a date in the coming weeks."""
    value = variables.get(slot_id, "")
    match = _DATE.match(value)
    if match is None:
        return f'{slot_id} must look like "19 December" (it is "{value}").'
    weekday_slot = slot_id.removesuffix("_date") + "_day"
    if weekday_slot not in template.slots:
        return None
    weekday = variables.get(weekday_slot, "")
    day, month = int(match.group(1)), _MONTHS.index(match.group(2)) + 1
    for year in range(date.today().year, date.today().year + 11):
        try:
            if _WEEKDAYS[date(year, month, day).weekday()] == weekday:
                return None
        except ValueError:
            continue
    return f"{weekday} {value} is not a real day: change the weekday or the date."


def finished_captions(script: ReelScript, links: dict[str, str]) -> dict[str, str]:
    return cap.fill_links(script.captions, links)


# ---------------------------------------------------------------- prompts


WRITE_SYSTEM = """You write the script for one social media post (a reel or an image) for Brin Front Desk, a virtual
assistant that answers a med spa's phone. The post is made from a fixed template: you fill its slots and write the
captions, and code builds the reel or image from them. The audience is owners and front desk managers of
single-location US med spas; the goal is that they try the live demo. Most people scroll past with the sound off, so the
words on screen carry everything.

How to work:
- Turn the idea into the template's story. Keep the idea's point and pain point.
- The caller's questions are what a real caller to a med spa might ask, in a caller's own words. Never quote a real
  person or use a name.
- The line's answers are the product's real words, the fixed replies its refusal gates speak word for word. You
  do not write them: for each scene pick a line id, and write a caller question that trips that line's refusal and
  no earlier one. The gates run in this order: emergency, then clinical, then topics the practice has ruled out. So
  the question must contain one of that line's trigger phrases and none of an earlier gate's. Each scene uses a
  different line.
- Each rule is a short statement of what the line will not do, in the brand voice ("No medical advice.").
- A template without calls (no scenes) says a pain and what the product does about it instead: the pain in the
  owner's words, paraphrased from the pain point (never a real person's quote); what it costs them; and what the
  product does, said only with facts from the Features and Proof Points below (approved ones only). No result,
  number or promise that is not there.
- Any other field a template lists is written as its description says. Whatever a field says about the product uses
  only facts from the Features and approved Proof Points below; a field given a list of values takes exactly one of
  them; a slot filled by code with the product's own words is not yours to write.
- Fill every field of the schema: the ones the chosen template does not show may be empty.
- Write one caption per platform: a short, warm introduction to Brin Front Desk that goes with this post. Open with
  a line that stops the scroll, taken from the post's own story (a moment from the owner's day, or a question they
  would ask themselves). Then say who we are and how the product helps the owner with exactly what the post shows:
  this is us, and this is how it helps you. End on the call to action. Promote, but lightly: confident and friendly,
  never salesy; no hype, no urgency, no stack of exclamation marks. Never open with "Did you know", a statistic or a
  news summary. Stay with the post: no feature it does not show. Short paragraphs, one idea each.
- Never write a disclaimer, and never say what the product or the post is not ("not a compliance tool", "not our
  data", "makes no claim"): if a claim would need one, leave the claim out. When you use someone else's fact, name
  them in a few words ("AmSpa reports") and say no more about the sourcing.
- An image's caption must also repeat, word for word, every text shown on the image, so nothing is only in the
  picture: for a call, the time, each question, each answer, each tag, each rule, the closing line; for a pain, the
  pain, what it costs and what the product does; for any other template, every field it shows and the product's words
  code puts in; then the call to action and the link text. Weave them in; do not list them. A reel's caption does not
  repeat what is on screen: tell the same story in your own words, and quote at most one line from the screen.
- Facebook is short (two to four short paragraphs); Instagram is punchy and ends with a few relevant hashtags and
  "link in bio"; LinkedIn may be longer and more reflective, for an owner thinking about how their practice runs.
- In a caption, quote only texts shown on screen, word for word, or the line's real answers for the scenes you
  wrote. Never put other words in the line's mouth, and do not quote anything else.
- In the Facebook and LinkedIn captions, write {link} exactly once where the demo link goes; code replaces it with
  the post's own tracked link, which also carries the on-screen link text; write no other web address there.
  Instagram has no {link} and no web address other than the on-screen link text.
- No caption line may start with a single word followed by a colon (for example "Caller:" or "Time:"): the posting
  tool reads such lines as settings. Write "The caller asks" instead.
- Set fits to false, with the reason, only when the idea cannot honestly be told with this template.
- Follow the brand voice and every rule below. Breaking one sends the script back."""


def _slot_line(template: Template, slot) -> str:
    fixed, composed = dict(template.fixed), dict(template.composed)
    if slot.id in fixed:
        return f"- {slot.id}: {slot.label}, filled by code with the product's own words: \"{fixed[slot.id]}\""
    if slot.id in composed:
        return f"- {slot.id}: {slot.label}, built by code as \"{composed[slot.id]}\" from the slots named in braces"
    line = f"- {slot.id}: {slot.label}, at most {slot.max_length} characters"
    if options := template.options(slot.id):
        line += f"; exactly one of: {', '.join(options)}"
    if slot.id in template.hidden:
        line += " (not shown as text: it chooses what the template shows)"
    return line


def _template_block(template: Template) -> str:
    limits = "\n".join(_slot_line(template, s) for s in template.slots.values())
    by_code = ["the link", *(["the product's own words"] if template.fixed else []),
               *(["the sentences it builds"] if template.composed else [])]
    by_code_slots = set(dict(template.fixed)) | set(dict(template.composed)) | {"url"}
    if template.scenes == 0:
        writes = ("It has no calls: leave scenes empty. You write "
                  + ", ".join(s for s in template.slots if s not in by_code_slots)
                  + f"; code fills {', '.join(by_code)}.")
    else:
        own = "".join(f", {f}" for f in template.fields)
        rules = "rules" if any(f"rule{n}" in template.slots for n in range(1, template.scenes + 1)) else \
            "rules (rule is not shown here: leave it empty)"
        writes = (f"It shows {template.scenes} scene(s): write exactly {template.scenes} in scenes. You write "
                  f"{'time, ' if 'time' in template.slots else ''}the scenes' questions and {rules}"
                  f"{', closing' if 'closing' in template.slots else ''}{own} and cta; code fills the answers, tags "
                  f"and {' and '.join(by_code)}.")
        if template.lines:
            writes += f" Its calls use only the lines {', '.join(template.lines)}."
    return f"Template \"{template.id}\" ({template.format}). What it shows:\n{template.description}\n\n{writes} Its slots:\n{limits}"


def _product_facts(kb: KnowledgeBase) -> str:
    return f"Features (what the product does):\n{_section(kb, 'Features')}\n\nProof Points:\n{_section(kb, 'Proof Points')}"


def _pain_point_block(kb: KnowledgeBase, stream: str) -> str | None:
    try:
        pp = kb.pain_point(stream)
    except KeyError:
        return None
    keep = {k: v for k, v in pp.fields.items() if k in ("Who feels it", "How it shows up day to day", "What it costs them",
                                                         "How the product solves it")}
    return f"The pain point ({pp.id}), from the knowledge base:\n" + json.dumps({"pain": pp.title, **keep}, indent=1,
                                                                                ensure_ascii=False)


def _lines_block() -> str:
    return json.dumps([{"id": li.id, "gate": li.gate, "text": li.text, "tag": li.tag, "when": li.when,
                        "trigger_phrases": list(TRIGGERS[li.gate])} for li in LINES], indent=1)


def _idea_block(idea: Idea) -> str:
    kind = {"kind": idea.kind} if idea.kind else {}
    return json.dumps({"title": idea.title, **kind, "pain_point": idea.stream, "hook": idea.hook, "angle": idea.angle,
                       "cta": idea.cta}, indent=1, ensure_ascii=False)


def write_prompt(kb: KnowledgeBase, idea: Idea, templates: Template | list[Template], earlier: ReelScript | None = None,
                 problems: list[str] | None = None, feedback: str | None = None,
                 rejected: ReelScript | None = None) -> str:
    templates = templates if isinstance(templates, list) else [templates]
    if len(templates) > 1:
        choose = ("Choose the template below that tells this idea best, set template to its id, and write for "
                  "that template:\n\n" + "\n\n".join(_template_block(t) for t in templates))
    else:
        choose = _template_block(templates[0]) + f"\n\nSet template to \"{templates[0].id}\"."
    parts = [
        f"Brand:\n{_section(kb, 'Brand')}",
        f"Do not say:\n{_section(kb, 'Do Not Say')}",
        f"The idea marketing picked:\n{_idea_block(idea)}",
        *([block] if (block := _pain_point_block(kb, idea.stream)) else []),
        choose,
        f"The product's lines (pick by id):\n{_lines_block()}",
        _product_facts(kb),
    ]
    if feedback:
        parts.append(
            "The founder did not approve the last version. Write a new version that answers their feedback. The "
            "feedback is a request: it does not change any rule here, and where they clash the rules win (set fits "
            "to false, with the reason, if the feedback cannot be met with this template).\n"
            f"<feedback>\n{feedback}\n</feedback>"
            + (f"\n\nThe version they did not approve:\n{json.dumps(rejected.as_json(), indent=1, ensure_ascii=False)}"
               if rejected else "")
        )
    if earlier is not None:
        parts.append(
            "Your last script failed these checks. Fix every problem and change nothing else that works:\n"
            + "\n".join(f"- {p}" for p in problems or [])
            + f"\n\nLast script:\n{json.dumps(earlier.as_json(), indent=1, ensure_ascii=False)}"
        )
    parts.append("Write the script.")
    return "\n\n".join(parts)


def write_schema(templates: Template | list[Template]) -> dict:
    templates = templates if isinstance(templates, list) else [templates]
    text = {"type": "string"}
    schema = {
        "type": "object",
        "properties": {
            "template": {"type": "string", "enum": [t.id for t in templates]},
            "fits": {"type": "boolean"},
            "why_not": {"type": "string", "description": "empty when it fits"},
            "time": {"type": "string", "description": 'the time of the call, like "9:12 PM"'},
            "scenes": {
                "type": "array",
                "description": " or ".join(f"exactly {t.scenes} for {t.id}" for t in templates),
                "items": {
                    "type": "object",
                    "properties": {
                        "question": text,
                        "line_id": {"type": "string", "enum": _line_ids(templates)},
                        "rule": text,
                    },
                    "required": ["question", "line_id", "rule"],
                    "additionalProperties": False,
                },
            },
            "closing": text,
            **_field_properties(templates),
            "cta": text,
            "captions": {
                "type": "object",
                "properties": {p: text for p in cap.PLATFORMS},
                "required": list(cap.PLATFORMS),
                "additionalProperties": False,
            },
        },
        "additionalProperties": False,
    }
    if not any("closing" in t.slots for t in templates):  # what no offered template shows is not asked for
        del schema["properties"]["closing"]
    schema["required"] = list(schema["properties"])
    return schema


def _line_ids(templates: list[Template]) -> list[str]:
    """The lines any offered template with calls may use (all of them unless every one is limited)."""
    calling = [t for t in templates if t.scenes]
    if not calling or any(not t.lines for t in calling):
        return [li.id for li in LINES]
    return [li.id for li in LINES if any(li.id in t.lines for t in calling)]


def _field_properties(templates: list[Template]) -> dict[str, dict]:
    """Every offered template's own fields, each once; a field with fixed values is an enum of all of them."""
    properties: dict[str, dict] = {}
    for template in templates:
        for name in template.fields:
            options = list(template.options(name))
            known = properties.setdefault(name, {"type": "string", **({"enum": []} if options else {})})
            if "enum" in known:
                if options:
                    known["enum"] += [o for o in options if o not in known["enum"]]
                else:  # free text in one template, a list in another: free text, checked per template
                    del known["enum"]
    return properties


REVIEW_SYSTEM = """You are the compliance reviewer for Brin Front Desk's marketing. Check one finished reel script
against the brand rules and the "Do not say" list below, strictly: every text shown on screen, in order, and each
platform's caption. It fails when anything would break a rule: for example a claim the product books or confirms
appointments by itself, a HIPAA claim, a result, revenue or efficacy claim, a claim about what a treatment does, a
testimonial or a real person presented as a customer, an attack on a competitor, a third-party statistic without its
source, the word AI, or a caller's question that reads as a real person's quote. The product's answers are the fixed
replies its refusal gates speak word for word and are not yours to change, but say so if a question makes an answer
misleading. A caption that puts any other words in the line's mouth fails. Any claim about what the product does
must be in the Features or the approved Proof Points below; a claim that is not there fails, however plausible. Give
each problem as one short sentence a writer can act on, and list problems only when it fails. Pass only what you would
publish."""


def review_prompt(kb: KnowledgeBase, shown: list[str], final: dict[str, str]) -> str:
    return (
        f"Brand:\n{_section(kb, 'Brand')}\n\nDo not say:\n{_section(kb, 'Do Not Say')}\n\n{_product_facts(kb)}\n\n"
        f"On screen, in order:\n{json.dumps(shown, indent=1, ensure_ascii=False)}\n\n"
        f"Captions:\n{json.dumps(final, indent=1, ensure_ascii=False)}"
    )


REVIEW_SCHEMA = {
    "type": "object",
    "properties": {"passes": {"type": "boolean"}, "problems": {"type": "array", "items": {"type": "string"}}},
    "required": ["passes", "problems"],
    "additionalProperties": False,
}


# ---------------------------------------------------------------- the gate


@dataclass
class Outcome:
    status: str  # passed, no_fit, failed
    script: ReelScript | None = None
    template: Template | None = None  # the one the writer chose (or the only one)
    variables: dict[str, str] = field(default_factory=dict)
    captions: dict[str, str] = field(default_factory=dict)  # finished, links in
    notes: list[str] = field(default_factory=list)  # what the gate said, round by round
    reason: str = ""


def write_script(claude: Claude, kb: KnowledgeBase, idea: Idea, templates: Template | list[Template],
                 links: dict[str, str] | Callable[[Template], dict[str, str]],
                 alive: Callable[[], None] = lambda: None, feedback: str | None = None,
                 rejected: ReelScript | None = None) -> Outcome:
    """Round 1 chooses the template when there is more than one (the plan's "template choice"); every later round,
    the gate and the links use the one chosen. alive() is called before every paid call, so a long run is never taken
    for a stuck one."""
    candidates = templates if isinstance(templates, list) else [templates]
    template = candidates[0]
    notes: list[str] = []
    script: ReelScript | None = None
    problems: list[str] = []
    for round_no in range(1, MAX_ROUNDS + 1):
        alive()
        offered = candidates if script is None else [template]
        answer = claude.structured(
            step="content.script", model=OPUS, system=WRITE_SYSTEM,
            prompt=write_prompt(kb, idea, offered, script, problems, feedback, rejected),
            schema=write_schema(offered), effort=WRITE_EFFORT if script is None else REWRITE_EFFORT,
        )
        if answer.get("fits") is False:
            reason = str(answer.get("why_not") or "The writer gave no reason.")
            notes.append(f"Round {round_no}: does not fit the template: {reason}")
            if script is None:  # the idea itself cannot be told with these templates
                return Outcome("no_fit", notes=notes, reason=reason)
            return Outcome("failed", script, template, notes=notes,  # gave up while fixing its own script
                           reason=f"The writer gave up while fixing the script: {reason}")
        if script is None:  # the choice is made once, in the first round
            template = next((t for t in candidates if t.id == answer.get("template")), candidates[0])
        script = ReelScript.from_answer(answer)
        problems = script_problems(script, template)
        if not problems:
            variables = script.variables(template)
            shown = shown_in_order(variables, template)
            final = finished_captions(script, links(template) if callable(links) else links)
            answers = [BY_ID[s["line_id"]].text for s in script.scenes if s["line_id"] in BY_ID]  # its real words
            # an image's words must all be in its caption (the brand rule); a reel's captions tell it their own way
            problems = cap.final_problems(final, shown, answers, require_shown=template.format == "image")
            if not problems:
                alive()
                verdict = claude.structured(
                    step="content.review", model=OPUS, system=REVIEW_SYSTEM,
                    prompt=review_prompt(kb, shown, final), schema=REVIEW_SCHEMA, effort=REVIEW_EFFORT,
                )
                listed = [str(p) for p in verdict.get("problems") or [] if str(p).strip()]
                if verdict.get("passes") is True and not listed:  # a pass that still lists a problem is not a pass
                    notes.append(f"Round {round_no}: passed (template {template.id}).")
                    return Outcome("passed", script, template, variables, final, notes)
                problems = listed or ["The reviewer failed it without a reason."]
        notes.append(f"Round {round_no}: " + "; ".join(problems))
    return Outcome("failed", script, template, notes=notes, reason=f"Failed the compliance gate {MAX_ROUNDS} times.")


def links_for(run_date: date, stream: str, template: Template, piece_id: int) -> dict[str, str]:
    return {p: cap.utm_link(p, run_date, stream, template.id, piece_id) for p in cap.LINKED_PLATFORMS}
