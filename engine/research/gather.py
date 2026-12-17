"""Gathering: Claude searches the web and records evidence (PLAN.md, Topic 2, steps 2 and 3).

Claude runs web_search and web_fetch on Anthropic's side and reports what it
found through the strict record_evidence tool. Every recorded item is then
checked in code:
  - its URL must have come back from one of this conversation's searches or
    fetches, so a made-up source can never get through;
  - its date must be readable ("unknown" is fine) and within 30 days, and the
    search result's own date (page_age), when there is one, must agree;
  - when the page was fetched, the quote must appear on it word for word
    (quote_verified); a quote that is not on the fetched page is refused;
  - usernames are removed from every text field;
  - the same page twice counts once.

Limits per conversation: MAX_SEARCHES searches and MAX_TURNS requests, both
checked before every request, and the caller's cost ceiling. The tool list is
the same on every request of a conversation (max_uses is a fixed per-request
allowance): Claude's thinking from earlier turns is bound to the exact tool
list it was made with, and the API refuses a later request whose tools differ.
So a request may take at most SEARCHES_PER_REQUEST searches and
FETCHES_PER_REQUEST fetches, and the loop stops once MAX_SEARCHES is reached:
one conversation makes at most MAX_SEARCHES + SEARCHES_PER_REQUEST - 1
searches. Whatever was recorded before a
limit, an error or the spend cap is kept: the error is returned, not raised.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from ..llm import DEFAULT_MAX_TOKENS, Claude, Refused, _field

MAX_TURNS = 8  # requests per gather conversation, pause_turn resumes included
MAX_SEARCHES = 8  # per gather conversation, checked before each request
SEARCHES_PER_REQUEST = 4  # max_uses of web_search, the same on every request
FETCHES_PER_REQUEST = 3  # max_uses of web_fetch (a fetch has no fee, only tokens; the cost ceiling still applies)
MAX_FETCH_TOKENS = 6000  # a fetched page is cut to about this many tokens
MAX_DAYS_OLD = 30
MAX_QUOTE = 500
MAX_URL = 1000  # bytes; longer URLs are refused (Postgres index entries are limited to about 2,700 bytes)
MIN_QUOTE_PART = 12  # quote fragments shorter than this are not checked on their own

CEILING = "the run's cost ceiling was reached"


def web_tools() -> list[dict]:
    """The same list on every request of a conversation: changing it, even max_uses, makes the API
    refuse the earlier turns' thinking ("the tools list differs from the one this block was created with")."""
    return [
        {
            "type": "web_search_20260318",
            "name": "web_search",
            "max_uses": SEARCHES_PER_REQUEST,
            "user_location": {"type": "approximate", "country": "US"},
        },
        {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": FETCHES_PER_REQUEST, "max_content_tokens": MAX_FETCH_TOKENS},
    ]


def normalise_url(url: str) -> str | None:
    """One spelling per page, so a recorded URL matches the search result it came from."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        return None
    host = parts.netloc.lower()
    for prefix in ("www.", "old.", "m."):
        if host.startswith(prefix):
            host = host[len(prefix):]
            break
    path = parts.path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, parts.query, ""))


@dataclass
class Seen:
    """What this conversation's searches and fetches actually returned."""

    page_ages: dict[str, str | None] = field(default_factory=dict)  # url -> the search result's page_age
    pages: dict[str, str] = field(default_factory=dict)  # url -> fetched text

    @property
    def urls(self) -> set[str]:
        return set(self.page_ages) | set(self.pages)


def scan(content: list[Any], seen: Seen) -> None:
    for block in content or []:
        kind = _field(block, "type")
        result = _field(block, "content")
        if kind == "web_search_tool_result" and isinstance(result, list):
            for item in result:
                if _field(item, "type") == "web_search_result" and (url := normalise_url(_field(item, "url", ""))):
                    seen.page_ages.setdefault(url, _field(item, "page_age"))
        elif kind == "web_fetch_tool_result" and _field(result, "type") == "web_fetch_result":
            if url := normalise_url(_field(result, "url", "")):
                source = _field(_field(result, "content"), "source")
                text = _field(source, "data") if _field(source, "type") == "text" else None
                seen.pages[url] = text if isinstance(text, str) else ""  # "" means fetched but not checkable (a PDF)


def urls_seen(content: list[Any]) -> set[str]:
    seen = Seen()
    scan(content, seen)
    return seen.urls


@dataclass
class GatherResult:
    items: list[dict] = field(default_factory=list)  # checked and cleaned
    rejected: dict[str, int] = field(default_factory=dict)  # reason -> count
    stopped: str | None = None  # why the loop ended early, if it did
    hit_ceiling: bool = False
    error: Exception | None = None  # what ended it, if something failed; items so far are still here
    requests: int = 0  # answered requests: 0 means the stream was never actually searched

    @property
    def rejected_total(self) -> int:
        return sum(self.rejected.values())


def gather(
    claude: Claude,
    *,
    step: str,
    model: str,
    effort: str,
    system: str,
    prompt: str,
    record_tool: dict,
    streams: set[str],
    today: date,
    over_budget: Callable[[], bool],
) -> GatherResult:
    messages: list[dict] = [{"role": "user", "content": prompt}]
    container: str | None = None
    seen = Seen()
    recorded: list[dict] = []
    result = GatherResult()
    searches_at_start = claude.searches
    tools = [*web_tools(), record_tool]  # one list for the whole conversation: see the module notes

    try:
        for _turn in range(MAX_TURNS):
            if over_budget():
                result.stopped, result.hit_ceiling = CEILING, True
                break
            if claude.searches - searches_at_start >= MAX_SEARCHES:
                result.stopped = f"the {MAX_SEARCHES}-search limit was reached"
                break
            request: dict[str, Any] = dict(
                model=model, max_tokens=DEFAULT_MAX_TOKENS, system=system, messages=messages,
                tools=tools, output_config={"effort": effort},
                cache_control={"type": "ephemeral"},  # the conversation grows each turn: re-read it from cache
            )
            if container:
                request["container"] = container  # resumed turns keep the search filter's sandbox
            response = claude.create(step=step, **request)
            result.requests += 1
            if (box := _field(response, "container")) is not None and _field(box, "id"):
                container = _field(box, "id")
            content = _field(response, "content", []) or []
            scan(content, seen)
            reason = _field(response, "stop_reason")
            if reason == "refusal":
                raise Refused(f"{step}: Claude declined.")
            messages.append({"role": "assistant", "content": content})

            tool_results = []
            for block in content:
                if _field(block, "type") == "tool_use" and _field(block, "name") == "record_evidence":
                    items = (_field(block, "input", {}) or {}).get("items", [])
                    recorded.extend(item for item in items if isinstance(item, dict))
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": _field(block, "id"),
                        "content": f"Recorded {len(items)}. Keep searching, or reply with one short line when you are done.",
                    })
            if tool_results:  # every record_evidence call needs its result before anything else
                messages.append({"role": "user", "content": tool_results})
                continue
            if reason == "pause_turn":
                continue  # resend as is: the server resumes its own search loop
            if reason == "max_tokens":
                result.stopped = "an answer was cut off at max_tokens"
            break
        else:
            result.stopped = f"the {MAX_TURNS}-turn limit was reached"
    except Exception as exc:  # the spend cap, a refusal, an API error: keep what was recorded
        result.error = exc

    result.items = _check(recorded, seen, streams, today, result.rejected)
    return result


# ---------------------------------------------------------------- checking what was recorded

_HANDLE = re.compile(
    r"(?:https?://)?(?:www\.|old\.)?reddit\.com/u(?:ser)?/[a-z0-9_-]+/?"  # profile links
    r"|(?<![\w/])/?u/[a-z0-9_-]{2,}"  # u/name and /u/name
    r"|(?<![\w/])@[a-z0-9_.]{2,}",  # @handle (an email address is left alone)
    re.IGNORECASE,
)


def scrub_handles(text: str) -> str:
    """No usernames are kept: Reddit names, profile links and @handles become [user]."""
    return _HANDLE.sub("[user]", text).strip()


_RELATIVE = re.compile(r"^(\d+|an?)\s+(minute|hour|day|week|month|year)s?\s+ago$", re.IGNORECASE)
_DAYS = {"minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}


def parse_page_age(value: Any, today: date) -> date | None:
    """A search result's page_age ("April 30, 2025", "3 days ago", "2025-04-30") as a date, if readable."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if match := _RELATIVE.match(text):
        count = 1 if match.group(1).lower() in ("a", "an") else int(match.group(1))
        return today - timedelta(days=count * _DAYS[match.group(2).lower()])
    try:
        return date.fromisoformat(text[:10])  # also covers ISO date-times such as 2026-12-01T10:00:00Z
    except ValueError:
        pass
    text = re.sub(r"\bSept\b", "Sep", text)
    for fmt in ("%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(text[:20], fmt).date()
        except ValueError:
            continue
    return None


_PROFILE = re.compile(r"^https://reddit\.com/(?:u|user)/", re.IGNORECASE)
_NOT_WORD = re.compile(r"[^0-9a-z]+")
_ELLIPSIS = re.compile(r"\.\.\.|" + chr(0x2026))


def _plain(text: str) -> str:
    return " ".join(_NOT_WORD.sub(" ", text.lower()).split())


def quote_on_page(quote: str, page: str) -> bool:
    """True when every part of the quote (split at ellipses) appears on the page,
    ignoring case, punctuation and spacing. Short parts must match whole words,
    so an invented "$40k" between two real sentences is caught."""
    plain_page = f" {_plain(page)} "
    parts = [_plain(p) for p in _ELLIPSIS.split(quote)]
    parts = [p for p in parts if p]
    if not parts:
        return False
    for part in parts:
        needle = part if len(part) >= MIN_QUOTE_PART else f" {part} "
        if needle not in plain_page:
            return False
    return True


def _count(rejected: dict[str, int], reason: str) -> None:
    rejected[reason] = rejected.get(reason, 0) + 1


MAX_COUNT = 2_147_483_647  # the database column's limit; a bigger "upvote" count is a misread view count


def _whole_or_none(value: Any) -> int | None:
    ok = isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_COUNT
    return value if ok else None


def _check(recorded: list[dict], seen: Seen, streams: set[str], today: date, rejected: dict[str, int]) -> list[dict]:
    kept: list[dict] = []
    urls: set[str] = set()
    oldest = today - timedelta(days=MAX_DAYS_OLD)
    latest = today + timedelta(days=1)  # a day's leeway: a post can carry tomorrow's date in another time zone
    for item in recorded:
        url = normalise_url(str(item.get("url", "")))
        if url is None or len(url.encode("utf-8")) > MAX_URL:  # bytes: the database index has a byte limit
            _count(rejected, "bad URL")
            continue
        if url not in seen.urls:
            _count(rejected, "URL not in its search results")
            continue
        if _PROFILE.search(url):
            _count(rejected, "a person's profile page, not a post")
            continue
        if url in urls:
            _count(rejected, "duplicate")
            continue
        raw_quote = " ".join(str(item.get("quote", "")).split())
        if not raw_quote:
            _count(rejected, "no quote")
            continue
        if item.get("stream") not in streams:
            _count(rejected, "unknown stream")
            continue
        claimed = str(item.get("published", "")).strip()
        published = None
        if claimed and claimed.lower() != "unknown":
            try:
                published = date.fromisoformat(claimed[:10])
            except ValueError:
                _count(rejected, "unreadable date")
                continue
        if published is not None and published > latest:
            published = None  # a future date is a misreading, not a date
        listed = parse_page_age(seen.page_ages.get(url), today)
        if listed is not None and listed > latest:
            listed = None
        if (published is not None and published < oldest) or (listed is not None and listed < oldest):
            _count(rejected, "older than 30 days")
            continue
        if published is None:
            published = listed  # the search result's own date, when the post's is unknown
        verified = False
        if url in seen.pages and seen.pages[url]:
            if not quote_on_page(raw_quote, seen.pages[url]):
                _count(rejected, "quote not on the fetched page")
                continue
            verified = True
        urls.add(url)
        kept.append({
            "url": url,
            "stream": item["stream"],
            "source_type": str(item.get("source_type") or "other")[:32],
            "site": scrub_handles(str(item.get("site") or urlsplit(url).netloc))[:200],
            "title": scrub_handles(str(item.get("title") or ""))[:500],
            "quote": scrub_handles(raw_quote)[:MAX_QUOTE],
            "quote_verified": verified,
            "published_on": published,
            "upvotes": _whole_or_none(item.get("upvotes")),
            "comments": _whole_or_none(item.get("comments")),
            "why_relevant": scrub_handles(str(item.get("why_relevant") or ""))[:1000],
        })
    return kept
