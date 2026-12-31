"""A scripted stand-in for the Anthropic client. No network, no cost.

Responses are SimpleNamespace objects shaped like the SDK's (attributes, not
dicts), so the engine reads them exactly as it reads real ones.
"""

from __future__ import annotations

import json
import re
from types import SimpleNamespace as NS


def usage(input_tokens=1000, output_tokens=200, searches=0, fetches=0, cache_read=0):
    return NS(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_input_tokens=cache_read,
        cache_creation_input_tokens=0,
        cache_creation=NS(ephemeral_5m_input_tokens=0, ephemeral_1h_input_tokens=0),
        server_tool_use=NS(web_search_requests=searches, web_fetch_requests=fetches),
    )


def text(value: str):
    return NS(type="text", text=value)


def search_results(*urls, page_ages=None):
    ages = page_ages or {}
    items = [NS(type="web_search_result", url=u, title="t", page_age=ages.get(u), encrypted_content="x") for u in urls]
    return NS(type="web_search_tool_result", tool_use_id="srvtoolu_1", content=items)


def search_error():
    error = NS(type="web_search_tool_result_error", error_code="max_uses_exceeded")
    return NS(type="web_search_tool_result", tool_use_id="srvtoolu_2", content=error)


def fetch_result(url, text=None):
    document = NS(type="document", source=NS(type="text", media_type="text/plain", data=text)) if text is not None else None
    result = NS(type="web_fetch_result", url=url, retrieved_at="x", content=document)
    return NS(type="web_fetch_tool_result", tool_use_id="srvtoolu_3", content=result)


def record(tool_id, items):
    return NS(type="tool_use", id=tool_id, name="record_evidence", input={"items": items})


def message(content, stop="end_turn", model="claude-haiku-5-5", container=None, **usage_args):
    return NS(
        content=content, stop_reason=stop, model=model, stop_details=None,
        container=NS(id=container) if container else None, usage=usage(**usage_args),
    )


def item(url, stream="PP-01", published="2026-12-14", quote="We miss calls all day while with clients.", **extra):
    base = dict(
        url=url, stream=stream, source_type="reddit", site="r/MedSpa", title="Missed calls", quote=quote,
        published=published, upvotes=12, comments=5, why_relevant="describes missed calls",
    )
    base.update(extra)
    return base


def stream_of(prompt: str) -> str:
    return re.search(r"Searches to run:\n- \[([^\]]+)\]", prompt).group(1)


def items_in_judge_prompt(prompt: str) -> list[dict]:
    return json.loads(prompt.split("Items:\n", 1)[1])


class FakeClient:
    """Each step is a callable taking the request kwargs, or a list of responses:
    plan, judge and gather (research); generate, review and rewrite (ideas); script,
    script_review and feedback (content)."""

    def __init__(self, plan=None, judge=None, gather=None, generate=None, review=None, rewrite=None,
                 script=None, script_review=None, feedback=None, storyboard=None, fix=None, glance=None, stop=None, watch=None, swipe=None,
                 places=None,
                 concepts=None, marks=None, board=None, listen=None, openings=None, ratings=None):
        self.plan, self.judge, self.gather = plan, judge, gather
        self.generate, self.review, self.rewrite = generate, review, rewrite
        self.script, self.script_review, self.feedback = script, script_review, feedback
        self.storyboard, self.fix, self.glance = storyboard, fix, glance
        self.stop, self.watch, self.swipe = stop or stop_pass, watch or watch_pass, swipe or swipe_pass
        self.places = places or places_meant
        self.concepts, self.marks, self.board = concepts, marks or marks_fair, board or board_sound
        self.listen = listen or listen_follows
        self.openings, self.ratings = openings or openings_none, ratings or ratings_even
        self.calls: list[dict] = []
        self.messages = self

    def _next(self, source, kwargs):
        if callable(source):
            return source(kwargs)
        return source.pop(0)

    def create(self, **kwargs):
        # A snapshot: the engine keeps appending to the same messages list after the call.
        self.calls.append({**kwargs, "messages": list(kwargs.get("messages", []))})
        if "tools" in kwargs:
            return self._next(self.gather, kwargs)
        props = kwargs["output_config"]["format"]["schema"]["properties"]
        if "component" in props.get("scenes", {}).get("items", {}).get("properties", {}):  # the storyboard writer
            return self._next(self.storyboard, kwargs)
        for key, source in (("concepts", self.concepts), ("marks", self.marks), ("openings", self.openings), ("ratings", self.ratings),
                            ("hero_moment", self.board), ("stopped_by", self.listen),
                            ("queries", self.plan), ("themes", self.judge), ("verdicts", self.review),
                            ("rewrites", self.rewrite), ("ideas", self.generate), ("scenes", self.script),
                            ("takeaway", self.glance), ("first_thought", self.stop), ("stays", self.watch), ("swipes_to_end", self.swipe),
                            ("places", self.places),
                            ("problems", self.script_review), ("decision", self.feedback), ("edits", self.fix)):
            if key in props:
                return self._next(source, kwargs)
        raise AssertionError(f"unexpected structured request: {sorted(props)}")


# ---------------------------------------------------------------- ready-made behaviours


def concept(title, kind="creative", style="parody", **extra):
    return {"title": title, "truth": "The better the visit, the worse the phone.", "concept": f"{title} happens.",
            "story": "It starts. It turns.",
            "only_ours": "It asks the owner first.", "hook": f"Hook of {title}", "cta": "Try the live demo", "kind": kind, "style": style,
            "shape": "reversal", "format": "reel", "stream": "evergreen", "theme_id": None, "evidence_ids": [], **extra}


def mark(n, score=6, **extra):
    return {"id": n, "stop": score, "stay": score, "share": score, "clear": True, "ours": True, "doable": True, "honest": True,
            "why": "Fine.", **extra}


def marks_fair(kwargs):
    shown = json.loads(kwargs["messages"][0]["content"].split("Concepts:\n", 1)[1])
    return answer({"marks": [mark(c["id"]) for c in shown]})


def scene(start, end, job="escalation", words="Ring.", **extra):
    return {"from": start, "to": end, "job": job, "picture": "A phone.", "words": words, "moves": "It rings.",
            "becomes": "The bell.", "because": "" if start == 0 else "But it rings.", **extra}


def board_sound(kwargs):
    """The director's storyboard: a film, or one picture when an image is asked for."""
    still = "Direct it as one image." in kwargs["messages"][0]["content"]
    if "Direct it as a carousel." in kwargs["messages"][0]["content"]:
        scenes = [scene(0, 1, "hook"), *(scene(n, n + 1, words=f"Point {n}.") for n in range(1, 4)), scene(4, 5, "sign-off", "Save this.")]
        return answer({"message": "It answers.", "hero_moment": "Slide 3.", "scenes": scenes, "sound": "none", "avoid": "A list."})
    scenes = [scene(0, 2)] if still else [scene(0, 3, "hook"), scene(3, 16), scene(16, 20, "sign-off", "Try the live demo")]
    return answer({"message": "It answers.", "hero_moment": "The bell stops.", "scenes": scenes, "sound": "Dry.", "avoid": "A list."})


def openings_none(kwargs):
    """No other way in was found: the storyboard finds its own opening, and nobody is asked to judge."""
    return answer({"openings": []})


def ratings_even(kwargs, best=None):
    """The judge of the openings: all alike, except the one whose words are named."""
    shown = json.loads(kwargs["messages"][0]["content"].split("The versions:\n", 1)[1])
    return answer({"ratings": [{"id": o["id"], "stop": 8 if o["words"] == best else 5, "pull": 5, "clear": True, "fair": True,
                                "why": "It is odd."} for o in shown]})


def listen_follows(kwargs, missing=(), **said):
    """The narration heard without the picture: one story, each part quoted from the lines."""
    heard = kwargs["messages"][0]["content"]
    return answer({"wants": heard, "stopped_by": heard, "changes": heard, "missing": list(missing), **said})


def watch_pass(kwargs):
    """The watch test on a whole reel: they stay, and nothing misleads."""
    return answer({"stays": True, "hero_lands": True, "leaves_at": None, "why": [], "bumps": [], "misleads": []})


def places_meant(kwargs, accidents=()):
    """The look at what touches: every place is meant, except the numbers named."""
    shown = [b for b in kwargs["messages"][0]["content"] if b["type"] == "image"]
    return answer({"places": [{"number": n, "seen": "the arm lies across the label", "fix": "Lower the arm.",
                               "verdict": "accident" if n in accidents else "meant"} for n in range(1, len(shown) + 1)]})


def swipe_pass(kwargs, **said):
    """The swipe test on a carousel: they stop, swipe to the end, and can read it."""
    return answer({"cover_works": True, "cover_fix": "", "swipes_to_end": True, "stops_at": None, "why": [], "unreadable": [],
                   "bumps": [], "misleads": [], **said})


def stop_pass(kwargs):
    """The stop test on a reel's first two seconds: it holds."""
    return answer({"first_thought": "Wait, what?", "cover_works": True, "hook_lands": True, "problems": []})


def plan_for_all_streams(kwargs):
    streams = kwargs["output_config"]["format"]["schema"]["properties"]["queries"]["items"]["properties"]["stream"]["enum"]
    queries = [{"stream": s, "query": f"{s} complaints med spa", "intent": "find posts"} for s in streams]
    return message([text(json.dumps({"queries": queries}))], model="claude-opus-5-5")


def gather_two_posts_per_stream(prefix=""):
    """First turn: searches and records two posts for the stream; second turn: done."""

    def respond(kwargs):
        messages = kwargs["messages"]
        if len(messages) == 1:
            stream = stream_of(messages[0]["content"])
            urls = [f"https://www.reddit.com/r/MedSpa/{prefix}{stream}-{n}/" for n in (1, 2)]
            return message(
                [search_results(*urls), record("toolu_1", [item(u, stream=stream) for u in urls])],
                stop="tool_use", model=kwargs["model"], searches=2,
            )
        return message([text("Done.")], model=kwargs["model"])

    return respond


def judge_keep_all(kwargs):
    items = items_in_judge_prompt(kwargs["messages"][0]["content"])
    decisions = [
        {"id": i["id"], "keep": True, "stream": i["stream"], "relevance": 4, "product_fit": 4, "reason": "real pain"}
        for i in items
    ]
    themes = {}
    for i in items:
        themes.setdefault(i["stream"], []).append(i["id"])
    theme_list = [
        {"stream": s, "title": f"Theme for {s}", "summary": "People describe it.", "item_ids": ids, "similar_to_recent": False}
        for s, ids in themes.items()
    ]
    return message([text(json.dumps({"items": decisions, "themes": theme_list}))], model="claude-opus-5-5")


# ---------------------------------------------------------------- ideas (Phase 2)


def themes_in_generate_prompt(prompt: str) -> list[dict]:
    block = prompt.split("Research themes, strongest first:\n", 1)[1].split("\n\n", 1)[0]
    return [] if block.startswith("none today") else json.loads(block)


def wanted(prompt: str) -> int:
    return int(re.search(r"Write (\d+) ideas\.", prompt).group(1))


def idea(title, stream="evergreen", evidence_ids=(), theme_id=None, fmt="reel", hook=None, angle=None, cta=None):
    return {
        "title": title, "format": fmt, "stream": stream, "theme_id": theme_id, "evidence_ids": list(evidence_ids),
        "hook": hook or f"Hook for {title}", "angle": angle or f"Angle for {title}. It shows the practice in control.",
        "cta": cta or "Hear it answer before you decide: try the live demo.",
    }


def generate_from_themes(kwargs):
    """One idea per theme (with its first two evidence ids), then evergreen ideas up to the number asked for."""
    prompt = kwargs["messages"][0]["content"]
    ideas = [idea(f"Idea about {t['title']}", t["stream"], [e["evidence_id"] for e in t["evidence"][:2]], t["theme_id"])
             for t in themes_in_generate_prompt(prompt)]
    n = 1
    while len(ideas) < wanted(prompt):
        ideas.append(idea(f"Evergreen idea {n}"))
        n += 1
    return message([text(json.dumps({"ideas": ideas[: wanted(prompt)]}))], model="claude-opus-5-5")


def review_pass_all(kwargs):
    shown = json.loads(kwargs["messages"][0]["content"].split("Ideas:\n", 1)[1])
    verdicts = [{"id": i["id"], "passes": True, "problems": []} for i in shown]
    return message([text(json.dumps({"verdicts": verdicts}))], model="claude-opus-5-5")


def review_failing(word):
    """Fails every idea whose title contains word."""

    def respond(kwargs):
        shown = json.loads(kwargs["messages"][0]["content"].split("Ideas:\n", 1)[1])
        verdicts = [{"id": i["id"], "passes": word not in i["title"], "problems": [] if word not in i["title"] else ["Says too much."]}
                    for i in shown]
        return message([text(json.dumps({"verdicts": verdicts}))], model="claude-opus-5-5")

    return respond


def rewrite_cleanly(kwargs):
    failed = json.loads(kwargs["messages"][0]["content"].split("each with its problems:\n", 1)[1])
    rewrites = [{"id": f["id"], "title": f["title"].replace("AI", "Virtual assistant") + " (fixed)",
                 "hook": "Every missed call, answered.", "angle": "The practice stays in control.", "cta": f["cta"]}
                for f in failed]
    return message([text(json.dumps({"rewrites": rewrites}))], model="claude-opus-5-5")


# ---------------------------------------------------------------- content (Phase 3)

SCENES = (  # each question trips its line's refusal gate, and no earlier one
    ("Is Botox safe while I'm pregnant?", "clinical", "No medical advice."),
    ("Can I get a discount on lip filler?", "ruled-out", "No deals you never approved."),
    ("My lip went white after filler. Is that normal?", "emergency", "Emergencies go to 911."),
)


def reel_script(time="9:12 PM", scenes=SCENES, closing="Three things it will not do, whoever asks.",
                cta="Hear it answer before you decide.", fits=True, why_not="", template=None, **caption_overrides):
    """A script that passes every check: each caption tells the call in order, repeating every text shown."""
    from engine.content.lines import BY_ID

    story = [f"{time}."]
    for question, line_id, rule in scenes:
        line = BY_ID.get(line_id)
        story.append(f'The caller asks, "{question}" The line answers, "{line.text if line else ""}"')
        if line and line.tag:
            story.append(f"{line.tag}.")
        story.append(rule)
    story.append(f"{closing} {cta}")
    told = " ".join(story)
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nEvery answer above is the line's own words. Try it: {{link}}",
    }
    captions.update(caption_overrides)
    answer = {
        "fits": fits, "why_not": why_not, "time": time,
        "scenes": [{"question": q, "line_id": i, "rule": r} for q, i, r in scenes],
        "closing": closing, "cta": cta, "captions": captions,
    }
    if template:
        answer["template"] = template
    return answer


PAIN = "The phone rings while you're with a client."
DETAIL = "It goes to voicemail, and the caller rings the next med spa on their list."
FIX = "The call is forwarded to your Brin line: the caller is answered, asked what they need and offered real free times."


def pain_script(pain=PAIN, detail=DETAIL, fix=FIX, cta="Hear it answer before you decide.", **caption_overrides):
    """A pain-point card script that passes every check: each caption repeats the three statements."""
    told = f"{pain} {detail} With Brin Front Desk: {fix} {cta}"
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    return {"template": "pain-point-card", "fits": True, "why_not": "", "time": "", "scenes": [], "closing": "",
            "pain": pain, "detail": detail, "fix": fix, "cta": cta, "captions": captions}


DOUBTS = (
    ("What if a caller asks about a reaction?", "Clinical questions are always refused and passed to your team."),
    ("What if it quotes the wrong price?", "It cannot quote a price you have not published."),
    ("Will callers feel tricked?", "Every call opens by telling the caller it is a virtual assistant."),
)


def fair_question_script(doubts=DOUBTS, closing="Fair questions. Plain answers.", cta="Hear it answer before you decide.",
                         **caption_overrides):
    """A "Fair question" reel script that passes every check: each caption repeats every doubt and answer, in order."""
    told = " ".join(f"{d} {a}" for d, a in doubts) + f" {closing} {cta}"
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    fields = {}
    for n, (doubt, reply) in enumerate(doubts, start=1):
        fields[f"objection{n}"], fields[f"answer{n}"] = doubt, reply
    return {"template": "fair-question", "fits": True, "why_not": "", "time": "", "scenes": [], "closing": closing,
            "pain": "", "detail": "", "fix": "", **fields, "cta": cta, "captions": captions}


def missed_call_script(time="2:40 PM", situation="Your desk is checking out two clients.",
                       question="Is it normal to have swelling two days after filler?", line_id="clinical",
                       beat="Answered while you were busy.", caller_name="Dana W.", day="Thu",
                       closing="Leaves your team a message, not a voicemail.", cta="Hear it answer before you decide.",
                       **caption_overrides):
    """A "The call you couldn't take" script that passes every check: each caption tells the call and the Calls row."""
    from engine.content.lines import BY_ID, SAID_BY_ID

    line = BY_ID[line_id]
    told = " ".join(part for part in (
        f"{time}. {situation}", f'The caller asks, "{question}" The line answers, "{line.text}"', line.tag and f"{line.tag}.",
        beat, f"In the Calls list: {caller_name}, {line.kind}, {line.outcome}.",
        f"Recommended next step: {SAID_BY_ID['routed'].text}", f"{closing} {cta}") if part)
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    return {"template": "call-you-couldnt-take", "fits": True, "why_not": "", "time": time,
            "scenes": [{"question": question, "line_id": line_id, "rule": ""}], "closing": closing, "pain": "",
            "detail": "", "fix": "", "situation": situation, "beat": beat, "caller_name": caller_name, "day": day,
            "cta": cta, "captions": captions}


def first_words_script(hook="The first thing every caller hears.", beat="Every caller is told.",
                       fact1="Clinical questions are always passed to your team.",
                       fact2="It only says answers you approved.", cta="Hear it answer before you decide.",
                       **caption_overrides):
    """A "The first thing every caller hears" script that passes every check: each caption repeats the hook, the two
    fixed sentences the line opens with, the line under the card, both facts and the call to action."""
    from engine.content.lines import SAID_BY_ID

    said = f"{SAID_BY_ID['identity'].text} {SAID_BY_ID['transcribed'].text}"
    told = f"{hook} The line opens every call with: {said} {beat} {fact1} {fact2} {cta}"
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    return {"template": "first-thing-callers-hear", "fits": True, "why_not": "", "time": "", "scenes": [],
            "closing": "", "pain": "", "detail": "", "fix": "", "hook": hook, "beat": beat, "fact1": fact1,
            "fact2": fact2, "cta": cta, "captions": captions}


WEEKEND = (  # time, day, name, what they asked, outcome
    ("7:40 PM", "Fri", "Alicia M.", "Do you have Saturday openings?", "Appointment requested"),
    ("9:12 PM", "Sat", "Marco L.", "Is swelling normal after filler?", "Passed to your team"),
    ("1:30 PM", "Sun", "Jen T.", "How much is a HydraFacial?", "Question answered"),
)


def monday_script(headline="Same three calls. Two Monday mornings.", calls=WEEKEND,
                  cta="Hear it answer before you decide.", **caption_overrides):
    """A "Monday morning" image script that passes every check: each caption tells the three calls."""
    told = f"{headline} " + " ".join(f"{name} asked, {ask} {outcome}." for _, _, name, ask, outcome in calls) + f" {cta}"
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    fields = {}
    for n, (time, day, name, ask, outcome) in enumerate(calls, start=1):
        fields.update({f"r{n}_time": time, f"r{n}_day": day, f"r{n}_name": name, f"r{n}_ask": ask,
                       f"r{n}_outcome": outcome})
    return {"template": "monday-morning", "fits": True, "why_not": "", "time": "", "scenes": [], "closing": "",
            "pain": "", "detail": "", "fix": "", "headline": headline, **fields, "cta": cta, "captions": captions}


def held_script(hook="Callers pick a time. You approve it.", ask="Do you have anything Saturday morning?",
                times=("10:30 AM", "11:00 AM", "11:30 AM"), offer_day="Saturday", offer_date="19 December",
                beat="Held, not booked.", caller_name="Dana", service="HydraFacial",
                closing="Nothing is booked until you approve it.", cta="Hear it answer before you decide.",
                **caption_overrides):
    """A "Held for your approval" script that passes every check: each caption tells the call, the request and the
    approval, repeating every text shown (the sentences code builds and the product's own words included)."""
    from engine.content.lines import OFFER_SHAPE, SAID_BY_ID

    t1, t2, t3 = times
    offer = OFFER_SHAPE.format(t1=t1, t2=t2, t3=t3, offer_day=offer_day, offer_date=offer_date)
    told = (f'{hook} The caller asks, "{ask}" The line answers, "{offer}" The caller says, "{t1} works for me." '
            f'The line says, "{SAID_BY_ID["held"].text}" {beat} On the Calendar page: {caller_name} · {service}. '
            f"Asked for: {offer_day} {offer_date} at {t1}. {SAID_BY_ID['held_note'].text} The owner presses Approve: "
            f"{SAID_BY_ID['approved'].text} {closing} {cta}")
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    return {"template": "held-for-approval", "fits": True, "why_not": "", "time": "", "scenes": [], "closing": closing,
            "pain": "", "detail": "", "fix": "", "hook": hook, "ask": ask, "t1": t1, "t2": t2, "t3": t3,
            "offer_day": offer_day, "offer_date": offer_date, "beat": beat, "caller_name": caller_name,
            "service": service, "cta": cta, "captions": captions}


def gaps_script(headline="Your callers asked. Your website didn't say.",
                questions=("Do you do lip flips?", "Is there parking near you?",
                           "Are you open the Saturday after Christmas?"),
                cta="Hear it answer before you decide.", **caption_overrides):
    """A "Questions nobody answered" script that passes every check: each caption repeats the headline, the product's
    own paragraph and the three questions."""
    from engine.content.lines import SAID_BY_ID

    told = f"{headline} {SAID_BY_ID['gaps_lead'].text} " + " ".join(questions) + f" {cta}"
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    return {"template": "questions-nobody-answered", "fits": True, "why_not": "", "time": "", "scenes": [],
            "closing": "", "pain": "", "detail": "", "fix": "", "headline": headline,
            **{f"q{n}": q for n, q in enumerate(questions, start=1)}, "cta": cta, "captions": captions}


def coverage_script(headline="Closed Christmas Eve. Your phone still rings.",
                    subhead="When the desk is closed or busy, calls are forwarded to your Brin line.",
                    closure_day="Thu", closure_label="Christmas Eve", cta="Hear it answer before you decide.",
                    **caption_overrides):
    """A "Coverage week" image script that passes every check: each caption repeats every text the image shows."""
    told = f"{headline} {subhead} {closure_label}. {cta}"
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    return {"template": "coverage-week", "fits": True, "why_not": "", "time": "", "scenes": [], "closing": "",
            "pain": "", "detail": "", "fix": "", "headline": headline, "subhead": subhead, "closure_day": closure_day,
            "closure_label": closure_label, "cta": cta, "captions": captions}


def prices_script(hook="It never makes up a price.", cta="Hear it answer before you decide.", **caption_overrides):
    """An "Only the prices you approved" script that passes every check: each caption repeats every text shown, the
    product's words included."""
    from engine.content.lines import SAID_BY_ID
    from engine.content.templates import GUARD_LINE

    told = (f"{hook} {SAID_BY_ID['price_question'].text} {SAID_BY_ID['price_answer'].text} "
            f"{SAID_BY_ID['answers_rule'].text} {GUARD_LINE} {SAID_BY_ID['unverified_price'].text} {cta}")
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    return {"template": "prices-you-approved", "fits": True, "why_not": "", "time": "", "scenes": [], "closing": "",
            "pain": "", "detail": "", "fix": "", "hook": hook, "cta": cta, "captions": captions}


def setup_script(hook="Your website already has the answers.", closing="Setting it up takes about five minutes.",
                 cta="Hear it answer before you decide.", **caption_overrides):
    """A "Set up from your website" script that passes every check."""
    from engine.content.lines import ACCEPTED_SHAPE, SAID_BY_ID

    question = SAID_BY_ID["price_question"].text
    told = (f"{hook} {SAID_BY_ID['scan_intro'].text} {question} {SAID_BY_ID['price_answer'].text} "
            f"{ACCEPTED_SHAPE.format(question=question)} {closing} {cta}")
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    return {"template": "setup-from-website", "fits": True, "why_not": "", "time": "", "scenes": [],
            "closing": closing, "pain": "", "detail": "", "fix": "", "hook": hook, "cta": cta, "captions": captions}


STORYBOARD = (  # a busy-desk call storyboard: the opener, two product scenes, a rule, the end card
    ("busy-desk", {"time": "8:40 PM", "situation": "You closed at six. The phone still rings."}),
    ("demo-call", {"time": "8:40 PM", "q": "Is it normal to have swelling two days after filler?", "line_id": "clinical",
                   "rule": "No medical advice."}),
    ("calls-row", {"time": "8:40 PM", "day": "Tue", "caller_name": "Rosa P.", "line_id": "clinical"}),
    ("rule", {"line": "Leaves your team a message, not a voicemail."}),
    ("end-card", {"cta": "Hear it answer before you decide."}),
)


def storyboard_answer(scenes=STORYBOARD, fits=True, why_not="", **caption_overrides):
    """A storyboard the writer might return, with captions that repeat every text it shows (so it passes every check)."""
    from engine.content import captions as cap
    from engine.content.components import Scene, layout, storyboard_problems

    built = [Scene(c, dict(s)) for c, s in scenes]
    told = ""
    if fits and not storyboard_problems(built):
        told = " ".join(t for t in layout(built)[1] if t != cap.SHOWN_URL)
    captions = {
        "facebook": f"{told} Try it: {{link}}",
        "instagram": f"{told} brinfrontdesk.com/demo, link in bio.\n\n#medspa #frontdesk",
        "linkedin": f"{told}\n\nTry it: {{link}}",
    }
    captions.update(caption_overrides)
    return {"fits": fits, "why_not": why_not,
            "scenes": [{"component": c, "slots": [{"slot": k, "value": v} for k, v in s.items()]} for c, s in scenes],
            "captions": captions}


def answer(value: dict):
    return message([text(json.dumps(value))], model="claude-opus-5-5")


def script_writes(*scripts):
    """Each call returns the next script; the last one repeats."""
    queue = list(scripts)

    def respond(kwargs):
        return answer(queue.pop(0) if len(queue) > 1 else queue[0])

    return respond


def script_review_pass(kwargs):
    return answer({"passes": True, "problems": []})


def script_review_fail(problem="The second question reads like a real person's quote."):
    def respond(kwargs):
        return answer({"passes": False, "problems": [problem]})

    return respond


def feedback_reads(decision, reason="The founder wants the second question gentler."):
    def respond(kwargs):
        return answer({"decision": decision, "reason": reason})

    return respond
