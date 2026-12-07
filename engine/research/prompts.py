"""Prompts and JSON schemas for the three research steps: plan, gather, judge.

Everything here is internal research; nothing is published, so the
compliance gate does not run on it. The gatherer's rules (real pages only,
verbatim quotes, no usernames) are also enforced in code (gather.py).
"""

from __future__ import annotations

import json
from datetime import date

from ..knowledge import KnowledgeBase, PainPoint
from .rotation import COMPETITOR, INDUSTRY_NEWS

SOURCE_TYPES = ("reddit", "forum", "review_site", "news", "blog", "youtube", "social", "other")


def stream_descriptions(kb: KnowledgeBase, pain_points: list[PainPoint]) -> dict[str, str]:
    competitors = _competitor_names(kb)
    descriptions = {pp.id: pp.title for pp in pain_points}
    descriptions[INDUSTRY_NEWS] = (
        "US med spa industry news a marketer could react to this week: regulation, staffing, patient demand, "
        "front desk and phone practices, industry reports (for example from AmSpa)."
    )
    descriptions[COMPETITOR] = (
        "Complaints from US med spa or small clinic owners and staff about answering services and med spa phone "
        f"or booking tools such as {competitors}. Research input only: competitors are never named in content."
    )
    return descriptions


def _competitor_names(kb: KnowledgeBase) -> str:
    names = []
    for line in kb.sections.get("Alternatives", "").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[1].lower().startswith("competitor"):
            names.append(cells[0])
    return "; ".join(names) or "answering services and med spa software"


def _product_summary(kb: KnowledgeBase) -> str:
    overview = kb.sections.get("Overview", "")
    keep = [line for line in overview.splitlines() if line.startswith(("- **One-liner", "- **Description", "- **Category"))]
    return "\n".join(keep)


# ---------------------------------------------------------------- plan

PLAN_SYSTEM = """You plan web searches for Brin's daily marketing research.

Brin Front Desk is a virtual assistant that answers the phone calls a US med spa cannot take. The research looks for
recent posts where real med spa owners and front desk staff describe problems the product solves, plus industry news
and complaints about competing tools.

Write searches that find first-hand posts and reviews (Reddit, forums, review sites, YouTube comments, trade press),
in the words customers actually use. Site filters such as site:reddit.com are fine. US and English only.
Give 2 to 4 searches per pain point and 1 or 2 each for industry news and competitors, at most 12 in total."""


def plan_prompt(kb: KnowledgeBase, pain_points: list[PainPoint], streams: list[str], today: date) -> tuple[str, dict]:
    descriptions = stream_descriptions(kb, pain_points)
    sections = []
    for pp in pain_points:
        sections.append(
            f"{pp.id}: {pp.title}\n"
            f"  Who feels it: {pp.fields.get('Who feels it', '')}\n"
            f"  Phrases people might use: {'; '.join(pp.search_phrases)}\n"
            f"  Where it gets discussed: {'; '.join(pp.discussed_in)}"
        )
    sections.append(f"{INDUSTRY_NEWS}: {descriptions[INDUSTRY_NEWS]}")
    sections.append(f"{COMPETITOR}: {descriptions[COMPETITOR]}")
    prompt = (
        f"Today is {today.isoformat()}. Prefer posts from the last 7 days; up to 30 days old is acceptable.\n\n"
        "Streams to research today:\n\n" + "\n\n".join(sections)
    )
    schema = {
        "type": "object",
        "properties": {
            "queries": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "stream": {"type": "string", "enum": list(streams)},
                        "query": {"type": "string"},
                        "intent": {"type": "string"},
                    },
                    "required": ["stream", "query", "intent"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["queries"],
        "additionalProperties": False,
    }
    return prompt, schema


# ---------------------------------------------------------------- gather

GATHER_SYSTEM = """You gather evidence for Brin's marketing research. You search the web and record real posts.

How to work:
- Run the searches you are given with web_search (adjust the wording if results are poor). Open promising threads,
  reviews and articles with web_fetch to read what people actually wrote.
- Record every relevant post with the record_evidence tool, in batches as you go. When you have finished, reply with
  one short line.

Rules, all of them strict:
- Only pages that appeared in your search results or that you fetched. Never invent a URL, quote, date or number.
- The quote is the person's own words, copied exactly: the sentence or two that show the problem, about 300 characters
  at most.
- Never record usernames or the names of private people, in any field.
- Prefer posts from the last 7 days. Up to 30 days old is acceptable. Skip anything older when its date is known.
- published is the post's date as YYYY-MM-DD when you can see it, otherwise "unknown".
- upvotes and comments are numbers when the page shows them, otherwise null.
- US practices, English only.
- Be inclusive. If you are unsure whether a post is relevant, record it: a later step judges relevance and fit. Your
  job is to find real evidence, not to decide what is useful."""


def gather_prompt(queries: list[dict], descriptions: dict[str, str], today: date) -> str:
    lines = [f"Today is {today.isoformat()}.", "", "Streams:"]
    for stream in sorted({q["stream"] for q in queries}):
        lines.append(f"- {stream}: {descriptions[stream]}")
    lines += ["", "Searches to run:"]
    lines += [f"- [{q['stream']}] {q['query']}" for q in queries]
    return "\n".join(lines)


def record_tool(streams: list[str]) -> dict:
    nullable_int = {"anyOf": [{"type": "integer"}, {"type": "null"}]}
    return {
        "name": "record_evidence",
        "description": (
            "Record real posts or pages found by your searches, with a verbatim quote showing the problem. "
            "Call it as often as needed; each call adds to the record."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "url": {"type": "string"},
                            "stream": {"type": "string", "enum": list(streams)},
                            "source_type": {"type": "string", "enum": list(SOURCE_TYPES)},
                            "site": {"type": "string", "description": "for example r/MedSpa, Capterra, a publication name"},
                            "title": {"type": "string"},
                            "quote": {"type": "string"},
                            "published": {"type": "string", "description": "YYYY-MM-DD or unknown"},
                            "upvotes": nullable_int,
                            "comments": nullable_int,
                            "why_relevant": {"type": "string"},
                        },
                        "required": [
                            "url", "stream", "source_type", "site", "title", "quote", "published", "upvotes", "comments",
                            "why_relevant",
                        ],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["items"],
            "additionalProperties": False,
        },
    }


# ---------------------------------------------------------------- judge

JUDGE_SYSTEM = """You judge research evidence for Brin Front Desk's marketing.

For each item decide:
- keep: true when it is a real instance of its stream: a med spa or similar small aesthetic or medical practice
  describing the problem, a timely piece of industry news a marketer could react to, or a complaint about a competing
  answering service or phone tool. US context. Drop spam, ads, vendor marketing, off-topic and non-US items.
- stream: correct it if the item belongs to a different stream in the list.
- relevance: 0 to 5, how clearly it shows the stream's problem.
- product_fit: 0 to 5, how directly Brin Front Desk addresses it, judged only by what the product summary says it
  does. Never assume features it does not list.
- reason: one short sentence.

Then group the kept items into themes. Each theme: a title in the customer's own words (one sentence), a one or two
sentence summary, the item ids, and similar_to_recent: true when it is essentially the same as one of the recent
themes listed. Every kept item belongs to exactly one theme. Never invent facts that are not in the items."""


def judge_prompt(kb: KnowledgeBase, descriptions: dict[str, str], items: list[dict], recent_themes: list[str]) -> str:
    recent = "\n".join(f"- {title}" for title in recent_themes) or "- none yet"
    streams = "\n".join(f"- {sid}: {text}" for sid, text in descriptions.items())
    return (
        f"Product summary:\n{_product_summary(kb)}\n\n"
        f"Streams:\n{streams}\n\n"
        f"Recent themes (last 30 days):\n{recent}\n\n"
        f"Items:\n{json.dumps(items, indent=1, sort_keys=True, ensure_ascii=False)}"
    )


def judge_schema(streams: list[str]) -> dict:
    score = {"type": "integer", "enum": [0, 1, 2, 3, 4, 5]}
    return {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "keep": {"type": "boolean"},
                        "stream": {"type": "string", "enum": list(streams)},
                        "relevance": score,
                        "product_fit": score,
                        "reason": {"type": "string"},
                    },
                    "required": ["id", "keep", "stream", "relevance", "product_fit", "reason"],
                    "additionalProperties": False,
                },
            },
            "themes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "stream": {"type": "string", "enum": list(streams)},
                        "title": {"type": "string"},
                        "summary": {"type": "string"},
                        "item_ids": {"type": "array", "items": {"type": "integer"}},
                        "similar_to_recent": {"type": "boolean"},
                    },
                    "required": ["stream", "title", "summary", "item_ids", "similar_to_recent"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["items", "themes"],
        "additionalProperties": False,
    }
