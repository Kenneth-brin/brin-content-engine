"""Captions: one per platform, each checked against the poster's own rules.

- Facebook and LinkedIn carry the post's own UTM-tagged demo link (PLAN.md,
  Topic 1). The script writer puts {link} where it goes; code puts the link in.
- Instagram cannot carry a clickable link, so it says "link in bio".
- Every piece of text shown on screen is repeated in every caption (the brand
  rule: no text in an image that is not also said in the copy).
- The social poster's limits and post.txt rules (../brin-social-poster,
  poster/postfile.py) are checked here, before anything is uploaded: an engine
  post landing in Needs fixing would be an engine bug.
"""

from __future__ import annotations

import difflib
import re
from datetime import date
from urllib.parse import urlencode

from ..compliance import check_text

PLATFORMS = ("facebook", "instagram", "linkedin")
LINKED_PLATFORMS = ("facebook", "linkedin")
LINK = "{link}"
DEMO_URL = "https://brinfrontdesk.com/demo"  # the knowledge base's primary call to action
SHOWN_URL = "brinfrontdesk.com/demo"  # how the link is written on screen
LINK_IN_BIO = "link in bio"

# From the poster (poster/postfile.py). Keep in step with it.
CAPTION_LIMITS = {"facebook": 63206, "instagram": 2200, "linkedin": 3000}
INSTAGRAM_HASHTAG_LIMIT = 30
POSTER_KEYS = ("caption", "caption_facebook", "caption_instagram", "caption_linkedin", "platforms", "time")
_KEY_LINE = re.compile(r"^\s*([A-Za-z_]+)\s*:(.*)$")
_HASHTAG = re.compile(r"#\w+")
_ADDRESS = re.compile(r"https?://|\bwww\.", re.IGNORECASE)


def utm_link(platform: str, run_date: date, stream: str, template_id: str, piece_id: int) -> str:
    """The post's own link: which day, which pain point, which template and which piece brought the visit."""
    query = urlencode({
        "utm_source": platform,
        "utm_medium": "social",
        "utm_campaign": f"{run_date.isoformat()}-{stream.lower()}",
        "utm_content": f"{template_id}-{piece_id}",
    })
    return f"{DEMO_URL}?{query}"


def fill_links(captions: dict[str, str], links: dict[str, str]) -> dict[str, str]:
    return {p: captions[p].replace(LINK, links[p]) if p in links else captions[p] for p in PLATFORMS}


def _normal(text: str) -> str:
    text = text.replace(chr(0x2019), "'").replace(chr(0x2018), "'").replace(chr(0x201C), '"').replace(chr(0x201D), '"')
    return " ".join(text.split()).casefold()


def missing_shown_text(caption: str, shown: list[str]) -> list[str]:
    """The on-screen texts the caption does not repeat (case, spacing, curly quotes and a final full stop aside)."""
    have = _normal(caption)
    return [s for s in shown if s.strip() and _normal(s).rstrip(".") not in have]


_QUOTED = re.compile(r'"([^"]+)"')


def invented_quotes(caption: str, shown: list[str]) -> list[str]:
    """Quoted words in the caption that are not a text shown on screen: words put in someone's mouth."""
    allowed = {_normal(s).rstrip(".!?,") for s in shown if s.strip()}
    folded = caption.replace(chr(0x201C), '"').replace(chr(0x201D), '"')
    return [q for q in _QUOTED.findall(folded) if _normal(q).rstrip(".!?,") not in allowed]


def _poster_lines(text: str) -> list[str]:
    """Split as the poster does (postfile.parse_post_text): only on \\r\\n, \\r and \\n."""
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def poster_key_lines(caption: str) -> list[str]:
    """Lines the poster would read as a post.txt setting, or refuse as a mistyped one, instead of caption text."""
    found = []
    for line in _poster_lines(caption):
        match = _KEY_LINE.match(line)
        if match:
            word = match.group(1).lower()
            if word in POSTER_KEYS or difflib.get_close_matches(word, POSTER_KEYS, n=1, cutoff=0.75):
                found.append(line.strip())
    return found


def draft_problems(captions: dict[str, str]) -> list[str]:
    """Problems with the captions as written, before the links go in."""
    problems = []
    for platform in LINKED_PLATFORMS:
        count = captions[platform].count(LINK)
        if count != 1:
            problems.append(f"The {platform} caption must contain {LINK} exactly once (it has {count}).")
        if _ADDRESS.search(captions[platform]) or "brinfrontdesk.com" in captions[platform].casefold():
            problems.append(f"The {platform} caption may carry no web address but {LINK}: every visit must be tracked.")
    instagram = captions["instagram"]
    if LINK in instagram or _ADDRESS.search(instagram):
        problems.append("The instagram caption must not carry a link: Instagram links are not clickable.")
    if LINK_IN_BIO not in instagram.casefold():
        problems.append(f'The instagram caption must say "{LINK_IN_BIO}".')
    return problems


def final_problems(captions: dict[str, str], shown: list[str], quotable: list[str] | None = None,
                   require_shown: bool = True) -> list[str]:
    """Problems with the finished captions, links in. Every shown text must be repeated; quotes may be shown texts or
    quotable ones (the product's real answers the script uses, which a still may not show)."""
    problems = []
    for platform in PLATFORMS:
        caption = captions[platform]
        name = platform.capitalize()
        if not caption.strip():
            problems.append(f"The {name} caption is empty.")
            continue
        if len(caption) > CAPTION_LIMITS[platform]:
            problems.append(f"The {name} caption is {len(caption)} characters; the most is {CAPTION_LIMITS[platform]}.")
        if platform == "instagram" and len(_HASHTAG.findall(caption)) > INSTAGRAM_HASHTAG_LIMIT:
            problems.append(f"The Instagram caption has more than {INSTAGRAM_HASHTAG_LIMIT} hashtags.")
        for line in poster_key_lines(caption):
            problems.append(f'The {name} caption has a line starting "{line[:30]}", which the poster reads as a setting. Reword it.')
        if invented := invented_quotes(caption, shown + (quotable or [])):
            problems.append(f"The {name} caption quotes words not shown on screen. Quote only what is shown, word for "
                            "word: " + "; ".join(f'"{q}"' for q in invented))
        if require_shown and (missing := missing_shown_text(caption, shown)):  # images only: the brand rule
            problems.append(f"The {name} caption must repeat every text shown on screen, word for word. Missing: "
                            + "; ".join(f'"{m}"' for m in missing))
        for v in check_text(caption):
            problems.append(f"{name} caption: {v.message} (in: {v.excerpt})")
    return problems
