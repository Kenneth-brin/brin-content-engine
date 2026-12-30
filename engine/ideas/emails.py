"""The ideas emails, in plain words, as text and as simple HTML (PLAN.md, Topic 3).

Every value from research or the model is escaped in the HTML. The buttons are
links to pages; nothing happens until the page's own button is pressed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from html import escape

from ..config import zone_words
from ..content.director import style_name
from ..content.variety import KIND_WORDS
from ..models import EVERGREEN, Idea
from .trail import age_phrase

PAPER, INK, ACCENT, MUTED = "#faf7f1", "#1e1810", "#4356c9", "#6b6257"
LABELS = {"fresh": "Fresh evidence", EVERGREEN: "Evergreen / knowledge base angle"}
FORMAT_NAMES = {"reel": "Reel (9:16)", "image": "Image (4:5)"}


@dataclass
class Rendered:
    subject: str
    text: str
    html: str


def _day(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def _sources(idea: Idea) -> list[dict]:
    try:
        return json.loads(idea.sources or "[]")
    except ValueError:
        return []


def _trail(idea: Idea, day: date) -> str:
    """The stored summary plus the evidence's age on the day this email goes out."""
    if not _sources(idea):
        return idea.evidence_summary
    return f"{idea.evidence_summary} {age_phrase(idea.newest_evidence_on, day)}"


def _what(idea: Idea) -> str:
    """The kind, the style and the format: "Super creative, Drawn story, Reel (9:16)"."""
    return ", ".join(x for x in (KIND_WORDS.get(idea.kind or ""), style_name(idea.style), FORMAT_NAMES.get(idea.format, idea.format)) if x)


def _idea_text(n: int, idea: Idea, pick_url: str, day: date) -> str:
    lines = [
        f"{n}. {idea.title}",
        f"   {_what(idea)} | {LABELS.get(idea.label, idea.label)}",
        f"   Hook: {idea.hook}",
        f"   Angle: {idea.angle}",
        f"   Call to action: {idea.cta}",
        f"   {_trail(idea, day)}",
    ]
    for s in _sources(idea):
        when = s.get("published") or "undated"
        lines.append(f"   - {s.get('site')} ({when}): \"{s.get('quote')}\" {s.get('url')}")
    lines.append(f"   Create this: {pick_url}")
    return "\n".join(lines)


def _idea_html(n: int, idea: Idea, pick_url: str, day: date) -> str:
    sources = "".join(
        f'<li style="margin:4px 0;color:{MUTED}">{escape(str(s.get("site")))} ({escape(str(s.get("published") or "undated"))}): '
        f'&ldquo;{escape(str(s.get("quote")))}&rdquo; '
        f'<a href="{escape(str(s.get("url")), quote=True)}" style="color:{ACCENT}">source</a></li>'
        for s in _sources(idea)
    )
    return (
        f'<div style="background:#ffffff;border:1px solid #e8e1d6;border-radius:14px;padding:18px 20px;margin:0 0 16px">'
        f'<div style="font-size:12px;color:{MUTED}">{n}. {escape(_what(idea))} &middot; '
        f'{escape(LABELS.get(idea.label, idea.label))}</div>'
        f'<h2 style="font-size:18px;margin:6px 0 10px;color:{INK}">{escape(idea.title)}</h2>'
        f'<p style="margin:6px 0"><b>Hook:</b> {escape(idea.hook)}</p>'
        f'<p style="margin:6px 0"><b>Angle:</b> {escape(idea.angle)}</p>'
        f'<p style="margin:6px 0"><b>Call to action:</b> {escape(idea.cta)}</p>'
        f'<p style="margin:10px 0 4px;font-size:13px;color:{MUTED}">{escape(_trail(idea, day))}</p>'
        f'<ul style="margin:0 0 12px;padding-left:18px;font-size:13px">{sources}</ul>'
        f'<a href="{escape(pick_url, quote=True)}" style="display:inline-block;background:{ACCENT};color:#ffffff;'
        f'text-decoration:none;padding:10px 18px;border-radius:999px;font-weight:600">Create this</a>'
        f"</div>"
    )


def _wrap(intro_html: str, cards: str, suggest_url: str | None) -> str:
    footer = (
        f'<p style="margin:20px 0 0">None fit? <a href="{escape(suggest_url, quote=True)}" style="color:{ACCENT}">'
        f"Suggest something</a> and you will get a new set.</p>"
        if suggest_url else ""
    )
    return (
        f'<div style="background:{PAPER};padding:24px;font-family:Geist,Helvetica,Arial,sans-serif;color:{INK};'
        f'font-size:15px;line-height:1.5"><div style="max-width:640px;margin:0 auto">{intro_html}{cards}{footer}'
        f'<p style="margin:24px 0 0;font-size:12px;color:{MUTED}">Pick by 3 PM {zone_words()}. If nobody picks, the engine '
        "chooses the top idea from the newest email. Every finished post still goes to the founder for approval "
        "before anything is published.</p>"
        f"</div></div>"
    )


def ideas_email(day: date, ideas: list[Idea], pick_urls: list[str], suggest_url: str | None, suggestion: str | None = None) -> Rendered:
    n = len(ideas)
    if suggestion:
        subject = f"{n} new content ideas from your suggestion ({_day(day)})"
        intro = f"New ideas from your suggestion: \"{suggestion}\". Pick one, or the earlier ideas still stand."
    else:
        subject = f"{n} content ideas for {_day(day)}"
        intro = f"Today's {n} content ideas, the engine's first choice on top. Pick the one to make."
    text = "\n\n".join([intro, *(_idea_text(i + 1, idea, url, day) for i, (idea, url) in enumerate(zip(ideas, pick_urls, strict=True)))])
    if suggest_url:
        text += f"\n\nNone fit? Suggest something: {suggest_url}"
    text += (f"\n\nPick by 3 PM {zone_words()}. If nobody picks, the engine chooses the top idea from the newest email. "
             "Every finished post still goes to the founder for approval.")
    cards = "".join(_idea_html(i + 1, idea, url, day) for i, (idea, url) in enumerate(zip(ideas, pick_urls, strict=True)))
    html = _wrap(f'<p style="margin:0 0 16px">{escape(intro)}</p>', cards, suggest_url)
    return Rendered(subject, text, html)


def reminder_email(day: date, ideas: list[Idea], pick_urls: list[str], suggest_url: str | None) -> Rendered:
    r = ideas_email(day, ideas, pick_urls, suggest_url)
    intro = f"Nobody has picked today's idea yet. Pick by 3 PM {zone_words()}, or the engine chooses the top idea from the newest email."
    cards = "".join(_idea_html(i + 1, idea, url, day) for i, (idea, url) in enumerate(zip(ideas, pick_urls, strict=True)))
    return Rendered(
        f"Reminder: pick today's content idea by 3 PM ({_day(day)})",
        intro + "\n\n" + r.text.split("\n\n", 1)[1],
        _wrap(f'<p style="margin:0 0 16px">{escape(intro)}</p>', cards, suggest_url),
    )


def auto_pick_email(day: date, idea: Idea) -> Rendered:
    text = (
        f"Nobody picked a content idea by 3 PM, so the engine chose its top idea for {_day(day)}:\n\n"
        f"{idea.title}\nHook: {idea.hook}\n\nThe other ideas are saved and may be offered again."
    )
    html = _wrap(
        f'<p style="margin:0 0 12px">Nobody picked a content idea by 3 PM, so the engine chose its top idea:</p>'
        f'<h2 style="font-size:18px;margin:6px 0">{escape(idea.title)}</h2><p>{escape(idea.hook)}</p>'
        f'<p style="color:{MUTED}">The other ideas are saved and may be offered again.</p>',
        "", None,
    )
    return Rendered(f"Today's content idea was chosen automatically ({_day(day)})", text, html)


def suggestion_failed_email(day: date, suggestion: str) -> Rendered:
    text = (
        f"Your suggestion could not be turned into new ideas ({_day(day)}):\n\n\"{suggestion}\"\n\n"
        "Either none passed the brand and compliance checks or something went wrong. The ideas already sent still "
        "stand, and you can suggest something else."
    )
    html = _wrap(
        f'<p style="margin:0 0 12px">Your suggestion could not be turned into new ideas:</p>'
        f'<p style="color:{MUTED}">&ldquo;{escape(suggestion)}&rdquo;</p>'
        "<p>Either none passed the brand and compliance checks or something went wrong. The ideas already sent "
        "still stand, and you can suggest something else.</p>",
        "", None,
    )
    return Rendered(f"Your suggestion did not produce new ideas ({_day(day)})", text, html)
