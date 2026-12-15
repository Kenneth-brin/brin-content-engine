"""Sample storyboards: two existing reels rebuilt from components (the composer's proof, docs/PLAN.md Topic 9 step 1),
and a catalog that uses every component, which render-test and CI render inside the image."""

from __future__ import annotations

from .components import Scene

# Rebuilds of two hand-made reels (reels/call-you-couldnt-take and reels/first-thing-callers-hear), scene for scene.
CALL_YOU_COULDNT_TAKE = [
    Scene("busy-desk", {"time": "2:40 PM", "situation": "Your desk is checking out two clients."}),
    Scene("demo-call", {"time": "2:40 PM", "q": "Is it normal to have swelling two days after filler?",
                        "line_id": "clinical", "rule": "Answered while you were busy."}),
    Scene("calls-row", {"time": "2:40 PM", "day": "Thu", "caller_name": "Dana W.", "line_id": "clinical"}),
    Scene("rule", {"line": "Leaves your team a message, not a voicemail."}),
    Scene("end-card", {"cta": "Hear it answer before you decide."}),
]

FIRST_THING_CALLERS_HEAR = [
    Scene("hook", {"hook": "The first thing every caller hears."}),
    Scene("opening-words"),
    Scene("facts", {"fact1": "Clinical questions are always passed to your team.",
                    "fact2": "It only says answers you approved."}),
    Scene("end-card", {"cta": "Hear it answer before you decide."}),
]

# Every component at least once, across storyboards that each keep to the rules (render-test and CI render them all).
CATALOG: dict[str, list[Scene]] = {
    "call-you-couldnt-take": CALL_YOU_COULDNT_TAKE,
    "first-thing-callers-hear": FIRST_THING_CALLERS_HEAR,
    "doubts": [  # not a rebuild of fair-question (a storyboard must show the product): two doubts, then the proof
        Scene("doubt-answer", {"doubt": "What if it quotes the wrong price?",
                               "answer": "It cannot quote a price you have not published."}),
        Scene("doubt-answer", {"doubt": "Will callers feel tricked?",
                               "answer": "Every call opens by telling the caller it is a virtual assistant."}),
        Scene("opening-words"),
        Scene("end-card", {"cta": "Hear it answer before you decide."}),
    ],
    "booking": [
        Scene("hook", {"hook": "Callers pick a time. You approve it."}),
        Scene("booking-offer", {"ask": "Do you have anything Saturday morning?", "t1": "10:30 AM", "t2": "11:00 AM",
                                "t3": "11:30 AM", "offer_day": "Saturday", "offer_date": "19 December"}),
        Scene("calendar-approve", {"caller_name": "Dana", "service": "HydraFacial", "t": "10:30 AM",
                                   "day": "Saturday", "date": "19 December"}),
        Scene("end-card", {"cta": "Hear it answer before you decide."}),
    ],
    "prices": [
        Scene("hook", {"hook": "It never makes up a price."}),
        Scene("answers-row"),
        Scene("price-cut-off"),
        Scene("end-card", {"cta": "Hear it answer before you decide."}),
    ],
    "setup": [
        Scene("hook", {"hook": "Your website already has the answers."}),
        Scene("website-review"),
        Scene("rule", {"line": "Setting it up takes about five minutes."}),
        Scene("end-card", {"cta": "Hear it answer before you decide."}),
    ],
}
