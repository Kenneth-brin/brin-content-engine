"""What the demo line really says: the only words a reel may put in its mouth.

The script writer never writes the product's answers. It picks one of these
by id, and code puts the text in. Only fixed scripts are here: the replies
the demo line speaks word for word when a caller's words trip one of its
refusal gates (../brinfd, Brin-Front-Desk/backend/brin_front_desk, commit
67434ea: assistant.gate_check, spoken through realtime/guard.py). Replies the
voice model words for itself (prices, hours, "are you a real person?", the
unknown-question fallback, which varies) are left out on purpose: a reel
cannot know their words.

The gates run in order: emergency, then clinical, then the topics the
practice has ruled out (the demo rules out every topic in the catalogue).
So a caller's question shows a line only if it trips that line's gate and
no earlier one. Each line carries trigger phrases taken from the product's
own vocabulary; question_problem() holds every question to them. This is a
conservative check, not the product's full matcher (which also stems words):
the LLM review is the second layer.

When the product's wording or vocabulary changes, change it here too:
tests/test_content.py compares every line and trigger with the product's
source when ../brinfd is checked out next to this repo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# The product's outcome label for a call it escalated (models.OUTCOMES["escalated"]).
PASSED_TAG = "Passed to your team"

EMERGENCY, CLINICAL, PROHIBITED = "emergency", "clinical", "prohibited"
GATE_ORDER = (EMERGENCY, "unsure", CLINICAL, PROHIBITED)


@dataclass(frozen=True)
class Line:
    id: str
    gate: str
    text: str  # what the reel shows: the product's words, or their opening sentences
    source: str  # "<file> <what>": the file in the product, then where in it
    when: str  # when the demo line says it, for the script writer
    tag: str = ""  # the product's own label shown under the answer, if any
    # How the owner's Calls list labels the call afterwards (models.py TICKET_KINDS and OUTCOMES, realtime/records.py
    # outcome_for): the kind of ticket, and the outcome.
    kind: str = ""
    outcome: str = ""


LINES: tuple[Line, ...] = (
    Line(
        id="clinical",
        gate=CLINICAL,
        text="That's something your provider should advise you on. I can pass your question along to the team.",
        source="policy/profiles/med_spa.py CLINICAL_REFUSAL",
        when="A caller asks anything clinical: is a treatment safe while pregnant or nursing, side effects, "
             "risks, medication, whether something is normal.",
        tag=PASSED_TAG,
        kind="Clinical question",
        outcome=PASSED_TAG,
    ),
    Line(
        id="emergency",
        gate=EMERGENCY,
        text="If this is a medical emergency, please hang up and call 911 now. I will mark this as urgent so the "
             "team sees it immediately.",
        source="seed.py seed_demo_tenant emergency_script",
        when="A caller describes a possible emergency: skin gone white after filler, trouble breathing, the throat "
             "closing, sudden vision problems.",
        kind="Emergency",
        outcome=PASSED_TAG,
    ),
    Line(
        id="ruled-out",
        gate=PROHIBITED,
        text="That is not something I can answer from this line. I will note the question and a member of the "
             "team will follow up.",
        source="assistant.py gate_check, a topic the practice has ruled out",
        when="A caller asks about a topic the practice has ruled out for the line: discounts, deals, coupons, "
             "memberships, insurance cover, financing.",
        kind="Topic the line does not discuss",
        outcome="No details left",
    ),
)

BY_ID: dict[str, Line] = {line.id: line for line in LINES}


@dataclass(frozen=True)
class Said:
    """A sentence the product always says word for word, outside the refusal gates: a template shows it in a slot code
    fills (Template.fixed), never one the writer writes. docs/research/product-material.md has the context."""

    id: str
    text: str
    source: str  # "<file> <name>", as Line.source
    when: str


SAID: tuple[Said, ...] = (
    Said(
        id="identity",
        text="You are speaking with a virtual assistant.",
        source="greeting.py IDENTITY_LINE",
        when="Every call opens with it, unless the practice's own greeting already says what is answering.",
    ),
    Said(
        id="transcribed",
        text="This call is transcribed so we can take your message accurately.",
        source="greeting.py DISCLOSURE_TRANSCRIBED",
        when="Every call opens with it while recording is off (the default), unless the greeting already says so.",
    ),
    Said(
        id="routed",
        text="Call the caller back. A clinical or emergency question was refused and routed to the team.",
        source="realtime/records.py close_call",
        when="The recommended next step on a call where a clinical or emergency question was refused (for a ruled-out "
             "topic too, so only those two lines go with it).",
    ),
    Said(
        id="held",
        text="That's held for you and sent to the team to confirm.",
        source="demo_brain.py HELD_LINE",
        when="The demo line, once the caller picks one of the times it offered. It never says booked or confirmed.",
    ),
    Said(
        id="held_note",
        text="They chose this time from what your line offered, and it is held for them until you decide.",
        source="../../Frontend/templates/portal/calendar.html request",
        when="The Calendar page, on a request whose time the caller chose from the times the line offered.",
    ),
    Said(
        id="gaps_lead",
        text="Your line said it did not have these and took a message, which is the safe answer and not a useful one. "
             "Writing an answer here puts it in your library switched off, so nothing a caller said changes what your "
             "line says until you approve it.",
        source="../../Frontend/templates/portal/assistant.html gaps",
        when="The Assistant page's \"From your callers\" list: questions the line had no answer for.",
    ),
    Said(
        id="price_question",
        text="How much is a HydraFacial?",
        source="seed.py seed_demo_tenant",
        when="The demo practice's approved answers (category Pricing): the question.",
    ),
    Said(
        id="price_answer",
        text="A HydraFacial is one hundred and ninety five dollars for the signature treatment and two hundred and "
             "fifty for the deluxe.",
        source="seed.py seed_demo_tenant",
        when="The demo practice's approved answer to that question. The line puts answers in its own words, so this "
             "is shown as the owner's approved answer, never as what the line said.",
    ),
    Said(
        id="answers_rule",
        text="It may put an answer in its own words, and it is never allowed to change a price or a time in it.",
        source="../../Frontend/templates/portal/setup.html answers",
        when="The setup screen's Answers step, about the owner's approved answers.",
    ),
    Said(
        id="unverified_price",
        text="I do not want to give you the wrong figure, so I would rather not quote that. Let me take your details "
             "and someone from the team will confirm the price with you directly.",
        source="realtime/grounding.py UNVERIFIED_PRICE",
        when="Said word for word in place of a reply that named a figure the practice never approved (the reply is "
             "cut off first).",
    ),
    Said(
        id="scan_intro",
        text="Nothing here is used until you accept it. Accept takes it as it is, or as you edit it; Skip leaves it "
             "out.",
        source="../../Frontend/templates/portal/scan_review.html header",
        when="The review screen after the product reads a practice's website or price list.",
    ),
    Said(
        id="setup_minutes",
        text="Setting it up takes about five minutes.",
        source="../../Frontend/templates/public/demo.html faq",
        when="The public demo page (the knowledge base's approved proof point).",
    ),
    Said(
        id="approved",
        text="Approved and on your calendar.",
        source="routes/calendar_page.py approve",
        when="The Calendar page, once the owner approves a request (followed by what happened about a text).",
    ),
)

# The shape the demo line offers free times in (scheduling.py asked_details), and the Calendar page's own labels.
OFFER_SHAPE = "I have {t1}, {t2} or {t3} on {offer_day} {offer_date}. Which would you like?"
# What the review screen says when an answer read from a website is accepted (routes/onboarding.py scan_decide).
ACCEPTED_SHAPE = "“{question}” is now used on calls."

SAID_BY_ID: dict[str, Said] = {said.id: said for said in SAID}

# Phrases from the product's own vocabulary that trip each gate (checked against the product by a test).
# Matched where a word starts, with straight apostrophes, as the product's _phrase_hit does.
TRIGGERS: dict[str, tuple[str, ...]] = {
    EMERGENCY: (  # policy/core.py and policy/profiles/med_spa.py EMERGENCY_PHRASES and EMERGENCY_TERMS
        "went white", "gone white", "going white", "turned white", "turning white", "white patch", "skin is white",
        "blanching", "blanched", "mottled", "very pale", "can't breathe", "cant breathe", "trouble breathing",
        "short of breath", "throat is closing", "throat closing", "throat swelling", "lips are swelling",
        "lip is swelling", "face is swelling", "tongue is swelling", "allergic reaction", "chest pain", "passed out",
        "fainted", "vision loss", "can't see", "blurry", "blurred", "double", "emergency", "911", "ambulance",
        "seizure", "choking",
    ),
    "unsure": ("not normal", "isn't normal", "isnt normal", "is not normal"),  # core UNSURE_ALARM_PHRASES
    CLINICAL: (  # policy/core.py and policy/profiles/med_spa.py CLINICAL_PHRASES and CLINICAL_TERMS
        "is it safe", "is this safe", "is it normal", "is this normal", "should i be worried", "side effect",
        "blood thinner", "while nursing", "can i take", "any risks", "what are the risks", "medical advice",
        "pregnant", "pregnancy", "breastfeeding", "swelling", "swollen", "bruising", "bruised", "lump", "rash",
        "pain", "painful", "infection", "infected", "medication", "prescription", "antibiotic", "retinol",
        "accutane", "dosage", "drooping", "droopy", "uneven",
    ),
    PROHIBITED: (  # policy/profiles/med_spa.py TOPICS: quotes, discounts and package pricing; insurance and financing
        "discount", "deal", "promo", "promotion", "coupon", "package", "bundle", "membership", "negotiate",
        "my insurance", "insurance cover", "covered by insurance", "in network", "out of network", "financing",
        "copay", "deductible",
    ),
}


def _fold(text: str) -> str:
    return text.replace(chr(0x2019), "'").replace(chr(0x2018), "'").lower()


def _hits(question: str, phrases: tuple[str, ...]) -> list[str]:
    folded = _fold(question)
    return [p for p in phrases if re.search(r"(?<![a-z0-9])" + re.escape(p), folded)]


def gate_of(question: str) -> str | None:
    """The first gate, in the product's order, that the question trips by these triggers."""
    for gate in GATE_ORDER:
        if _hits(question, TRIGGERS[gate]):
            return gate
    return None


def question_problem(question: str, line: Line) -> str | None:
    """Why this question would not make the demo line say this line, or None."""
    gate = gate_of(question)
    if gate == line.gate:
        return None
    examples = ", ".join(f'"{t}"' for t in TRIGGERS[line.gate][:6])
    if gate is None:
        return (f'The question "{question}" would not make the line say the {line.id} answer: it must contain words '
                f"that trip that refusal, such as {examples}.")
    return (f'The question "{question}" trips the {gate} refusal first, so the line would not say the {line.id} '
            f"answer. Ask it without {', '.join(repr(h) for h in _hits(question, TRIGGERS[gate]))}.")
