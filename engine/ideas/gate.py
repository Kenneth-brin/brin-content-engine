"""The compliance gate for ideas (PLAN.md, section 0).

Each round: the automatic checks (engine/compliance.py) on the idea's title,
hook, angle and call to action; then the LLM review of whatever passed them.
Ideas that fail either are rewritten by the LLM and checked again. After
MAX_ROUNDS failed rounds an idea is dropped, never sent to marketing.

An idea the founder already turned down, or one close to it, is dropped at once
and never rewritten: rewording it until it slips through would defeat the point.
Same title: dropped before any call. Close: the LLM review says so.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..compliance import check_text
from ..knowledge import KnowledgeBase
from ..llm import OPUS, Claude
from . import prompts

MAX_ROUNDS = 3
REVIEW_EFFORT = "high"  # a miss here is a rule broken in public
REWRITE_EFFORT = "medium"


@dataclass
class Draft:
    title: str
    format: str
    stream: str
    hook: str
    angle: str
    cta: str
    theme_id: int | None = None
    evidence_ids: list[int] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # what the gate said, round by round
    banked_from_id: int | None = None  # offered again from the bank: kept on the saved row, passed or dropped
    kind: str | None = None  # creative, educational or selling
    style: str | None = None  # the director's video style
    shape: str | None = None  # and story shape

    def text(self) -> str:
        return "\n".join((self.title, self.hook, self.angle, self.cta))

    def shown(self, n: int) -> dict:
        return {"id": n, "format": self.format, "kind": self.kind, "title": self.title,
                "hook": self.hook, "angle": self.angle, "cta": self.cta}


def automatic_problems(draft: Draft) -> list[str]:
    return [f"{v.message} (in: {v.excerpt})" for v in check_text(draft.text())]


def _same_title(title: str) -> str:
    return " ".join("".join(c for c in title.casefold() if c.isalnum() or c.isspace()).split())


def run_gate(claude: Claude, kb: KnowledgeBase, drafts: list[Draft],
             turned_down: list[tuple[str, str]] | None = None) -> tuple[list[Draft], list[Draft]]:
    """(passed, dropped). Passed ideas keep their original order. turned_down: (title, the founder's
    words) of ideas the founder said not to post."""
    turned_down = list(turned_down or [])
    refused_titles = {_same_title(title) for title, _ in turned_down}
    passed: set[int] = set()
    refused: set[int] = set()
    pending = list(range(len(drafts)))
    for round_no in range(1, MAX_ROUNDS + 1):
        for n in pending:  # every round: a rewrite could land on a turned-down title
            if _same_title(drafts[n].title) in refused_titles:
                drafts[n].notes.append(f"Round {round_no}: dropped, the founder turned down an idea with this title.")
                refused.add(n)
        pending = [n for n in pending if n not in refused]
        if not pending:
            break
        problems: dict[int, list[str]] = {}
        for n in pending:
            if found := automatic_problems(drafts[n]):
                problems[n] = found
        to_review = [n for n in pending if n not in problems]
        if to_review:
            verdict = claude.structured(
                step="ideas.review", model=OPUS, system=prompts.REVIEW_SYSTEM,
                prompt=prompts.review_prompt(kb, [drafts[n].shown(n) for n in to_review], turned_down),
                schema=prompts.REVIEW_SCHEMA, effort=REVIEW_EFFORT,
            )
            verdicts = {v["id"]: v for v in verdict.get("verdicts", []) if isinstance(v.get("id"), int)}
            for n in to_review:
                v = verdicts.get(n)
                if v is None:  # no verdict is not a pass
                    problems[n] = ["The reviewer gave no verdict."]
                elif v.get("repeats_turned_down") is True:
                    drafts[n].notes.append(f"Round {round_no}: dropped, too close to an idea the founder turned down. "
                                           + "; ".join(str(p) for p in v.get("problems", [])))
                    refused.add(n)
                elif not v.get("passes"):
                    problems[n] = [str(p) for p in v.get("problems", [])] or ["The reviewer failed it without a reason."]
        pending = [n for n in pending if n not in refused]
        for n in pending:
            if n not in problems:
                passed.add(n)
            else:
                drafts[n].notes.append(f"Round {round_no}: " + "; ".join(problems[n]))
        pending = [n for n in pending if n in problems]
        if not pending or round_no == MAX_ROUNDS:
            break
        answer = claude.structured(
            step="ideas.rewrite", model=OPUS, system=prompts.REWRITE_SYSTEM,
            prompt=prompts.rewrite_prompt(kb, [{**drafts[n].shown(n), "problems": problems[n]} for n in pending]),
            schema=prompts.REWRITE_SCHEMA, effort=REWRITE_EFFORT,
        )
        for r in answer.get("rewrites", []):
            n = r.get("id")
            if n in pending:
                d = drafts[n]
                d.title, d.hook, d.angle, d.cta = (str(r.get(k) or getattr(d, k)) for k in ("title", "hook", "angle", "cta"))
    dropped = set(pending) | refused
    return [drafts[n] for n in range(len(drafts)) if n in passed], [drafts[n] for n in range(len(drafts)) if n in dropped]
