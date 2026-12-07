"""The automatic half of the compliance gate.

These checks are certain and cheap, so they run first on every idea, script
and caption. The LLM review (Phase 2) runs after them for what a pattern
cannot judge. Every rule comes from the knowledge base's Brand and Do Not Say
sections; when those change, change this list and its tests.

Some rules allow a negated statement, because the brand voice says plainly
what the product does not do ("It does not replace your front desk", "Not
booked until you approve it"). A rule is waived only when a negation word is
within the 3 words before the match, in the same clause, so "No waiting and
you're booked" is still refused. Run these checks only on text that will be
published (hooks, scripts, captions, on-screen text), not on research quotes.

A failed check sends the piece back for a rewrite, never to marketing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_I = re.IGNORECASE

# Special characters by code point, so no editor or tool can turn them into the
# characters themselves in this file (the repo bans literal em dashes).
EM_DASH, BAR, TWO_EM, THREE_EM, EN_DASH = chr(0x2014), chr(0x2015), chr(0x2E3A), chr(0x2E3B), chr(0x2013)
HYPHENS = "".join(chr(c) for c in (0x2010, 0x2011)) + "-"  # hyphen, non-breaking hyphen, hyphen-minus
_H = f"[\\s{HYPHENS}]+"  # a space or any hyphen between two words
_NUM = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|a\s+few|few)"


@dataclass(frozen=True)
class Rule:
    id: str
    pattern: re.Pattern[str]
    message: str
    negatable: bool = False  # waived when a negation word comes just before


def _rule(rule_id: str, pattern: str, message: str, flags: int = 0, negatable: bool = False) -> Rule:
    return Rule(rule_id, re.compile(pattern, flags), message, negatable)


RULES: tuple[Rule, ...] = (
    _rule(
        "em-dash",
        f"[{EM_DASH}{BAR}{TWO_EM}{THREE_EM}]|-{{2,}}|\\s{EN_DASH}\\s",
        "No em dashes (or stand-ins like -- or a spaced en dash). Use a comma, colon or full stop.",
    ),
    _rule(
        "ai-word",
        r"(?<![A-Za-z])(?:[Aa]\.[Ii]\.?|AIs?|Ais?|ais?)(?![a-z])"  # AI, Ai, ai, A.I., AIs (alone or before a capital)
        r"|(?<=[a-z])AI|(?<=[a-z])Ai(?![a-z])"  # GenAI, #MedSpaAI, #medspaAI, medspaAi
        r"|(?<![A-Za-z])AI(?=[a-z])"  # AIpowered, #AIassistant
        r"|(?i:artificial\s+intelligence)",
        'Never "AI". Say "virtual assistant".',
    ),
    _rule(
        "booked-confirmed",
        r"\b(?:booked|confirmed)\b",
        'Never "booked" or "confirmed": the practice approves every appointment. Say it offers a time and the practice approves it.',
        _I,
        negatable=True,
    ),
    _rule(
        "books-appointments",
        r"\b(?:book|books|booking|confirm|confirms|confirming)\s+(?:the\s+|your\s+|every\s+|new\s+|all\s+|more\s+)?"
        r"(?:appointments?|bookings?|visits?|consults?|consultations?)\b",
        "It does not book or confirm appointments by itself. It offers a time and holds it; the practice approves.",
        _I,
        negatable=True,
    ),
    _rule(
        "24-7-booking",
        r"\b24\s*[/-]\s*7\b[^.;!?\n]{0,30}?\bbook|\bbook\w*[^.;!?\n]{0,30}?\b24\s*[/-]\s*7\b",
        'No "24/7 booking" in any wording.',
        _I,
    ),
    _rule(
        "replaces-staff",
        rf"\breplac(?:e|es|ed|ing|ement\s+for)\s+(?:your\s+|the\s+|a\s+|an\s+)?"
        rf"(?:front{_H}desk|receptionists?|staff|team|providers?|injectors?|nurses?|people|humans?|employees?)\b",
        'It backs the front desk up; it never "replaces" anyone.',
        _I,
        negatable=True,
    ),
    _rule(
        "hipaa",
        rf"\bHIPAA[\s{HYPHENS}]*(?:compliant|compliance|certified|approved)\b|\bcompliant\s+with\s+HIPAA\b",
        'No HIPAA claims ("HIPAA compliant" or similar) until there is approved wording.',
        _I,
    ),
    _rule(
        "guaranteed",
        r"\bguarantee(?:d|s)?\b(?!\s+nothing)",
        "No guarantees (revenue, results or otherwise).",
        _I,
        negatable=True,
    ),
    _rule(
        "untraced-stat",
        r"\b79\s*(?:%|percent\b)[^.;!?\n]{0,60}?\b(?:book\w*|elsewhere|callers?|calls?|competitors?|another)\b",
        'The "79% book elsewhere" figure has no traceable source. Do not use it.',
        _I,
    ),
    _rule("struck-price", r"~~|<s>|<del>|<strike>", "No struck-through prices."),
    _rule(
        "places-left",
        rf"\b{_NUM}\s+(?:introductory\s+)?(?:places|spots|seats)\s+(?:are\s+)?(?:left|remaining)\b"
        rf"|\bonly\s+{_NUM}\s+(?:introductory\s+)?(?:places|spots|seats)\b",
        "Never give a count of introductory places remaining.",
        _I,
    ),
)

# Two prices side by side: the introductory and standard prices never appear together.
_PRICE_79 = re.compile(r"\$\s*79\b")
_PRICE_99 = re.compile(r"\$\s*99\b")

_APOSTROPHE = chr(0x2019)
_NEGATIONS = {"not", "never", "no", "nothing", "nobody", "none", "without", "cannot"}
_CLAUSE_END = re.compile(r"[.;:!?,\n]")
_WORD = re.compile(r"[\w'" + _APOSTROPHE + r"]+")


def _negated(text: str, start: int) -> bool:
    """True when one of the 3 words before position start, in the same clause, is a negation."""
    clause = _CLAUSE_END.split(text[max(0, start - 80):start])[-1]
    for word in _WORD.findall(clause)[-3:]:
        lowered = word.lower()
        if lowered in _NEGATIONS or lowered.endswith(("n't", "n" + _APOSTROPHE + "t")):
            return True
    return False


@dataclass(frozen=True)
class Violation:
    rule: str
    message: str
    excerpt: str  # the text around the match, so a rewrite knows where to look


def _excerpt(text: str, start: int, end: int, margin: int = 30) -> str:
    left, right = max(0, start - margin), min(len(text), end + margin)
    return ("..." if left else "") + text[left:right].replace("\n", " ") + ("..." if right < len(text) else "")


def check_text(text: str) -> list[Violation]:
    """Every rule the text breaks, in order of appearance. Empty means it passes."""
    found: list[tuple[int, Violation]] = []
    for rule in RULES:
        for match in rule.pattern.finditer(text):
            if rule.negatable and _negated(text, match.start()):
                continue
            found.append((match.start(), Violation(rule.id, rule.message, _excerpt(text, match.start(), match.end()))))
    low, high = _PRICE_79.search(text), _PRICE_99.search(text)
    if low and high:
        first = min(low.start(), high.start())
        found.append((first, Violation("two-prices", "Never show $79 and $99 together.", _excerpt(text, first, first + 3))))
    return [violation for _, violation in sorted(found, key=lambda pair: pair[0])]


def passes(text: str) -> bool:
    return not check_text(text)
