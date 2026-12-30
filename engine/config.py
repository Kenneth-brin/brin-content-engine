"""Settings, read from environment variables only.

Values are never logged or printed. Error messages name a missing setting,
never its value.

Two switches keep a laptop or a test from touching anything real:
  RUN_JOBS=1         starts the scheduled jobs (research, emails, production).
  MAIL_BACKEND=resend sends real email. The default, file, writes emails to a
                     folder and sends nothing.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Every schedule and every "today" or "this month" is in one time zone: SCHEDULE_TIMEZONE, an IANA name.
# Unset, it is US Central, as before; the team works Manila hours, so production sets Asia/Manila (22 Dec 2026).
DEFAULT_TIMEZONE = "America/Chicago"
# How each zone is named in emails and pages ("Pick by 3 PM Manila time"). Others: the city, then "time".
_ZONE_WORDS = {"America/Chicago": "Central", "Asia/Manila": "Manila time"}


def _zone_named(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo((name or DEFAULT_TIMEZONE).strip())
    except (ZoneInfoNotFoundError, ValueError):
        raise SettingsError(f"SCHEDULE_TIMEZONE must be a time zone name such as Asia/Manila (got {name!r})") from None


def _zone_from_env() -> ZoneInfo:
    try:
        return _zone_named(os.environ.get("SCHEDULE_TIMEZONE"))
    except SettingsError:  # Settings.from_env refuses to start with it; until then, the default
        return ZoneInfo(DEFAULT_TIMEZONE)


def zone() -> ZoneInfo:
    """The engine's clock: the schedule, "today", the spend month, link expiry, week boundaries."""
    return _zone


def zone_words() -> str:
    """The zone as people read it: "Central", "Manila time"."""
    return _ZONE_WORDS.get(_zone.key) or _zone.key.rsplit("/", 1)[-1].replace("_", " ") + " time"


def use_zone(name: str) -> None:
    """Set the clock from the settings (build_services does this, so every process agrees with its settings)."""
    global _zone
    _zone = _zone_named(name)


DAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# A cap above this is a typo, not a budget (the plan's cap is $150).
MAX_SPEND_CAP_USD = Decimal("10000")

# Research gatherer options (PLAN.md, Topic 5): A = Haiku gathers, B = Opus does everything.
RESEARCH_OPTION_NAMES = ("A", "B")
DEFAULT_RESEARCH_RUN_MAX_USD = Decimal("3")
# RESEARCH_MODE: daily researches every run day (the test week needs that); as_needed researches only when
# the stock of unused themes runs low (engine/research/stock.py).
DAILY, AS_NEEDED = "daily", "as_needed"
DEFAULT_RUN_DAYS = "mon,tue,wed,thu,fri"

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_KNOWLEDGE_BASE = ROOT / "docs" / "product-knowledge-base.md"

# Settings the scheduled jobs need before they may run for real.
REQUIRED_FOR_JOBS = (
    "DATABASE_URL",
    "MAIL_FROM",
    "FOUNDER_EMAIL",
    "OPS_EMAIL",
    "MONTHLY_SPEND_CAP_USD",
)


class SettingsError(RuntimeError):
    pass


_zone = _zone_from_env()  # after SettingsError, which its fallback catches


def _split_addresses(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _run_days(value: str | None) -> frozenset[int]:
    """'mon,tue,...' into weekday numbers (Monday is 0), as date.weekday() gives them."""
    names = [part.strip().lower()[:3] for part in (value or DEFAULT_RUN_DAYS).split(",") if part.strip()]
    unknown = sorted(set(names) - set(DAY_NAMES))
    if unknown:
        raise SettingsError("RUN_DAYS can only name: " + ", ".join(DAY_NAMES) + " (unknown: " + ", ".join(unknown) + ")")
    if not names:
        raise SettingsError("RUN_DAYS must name at least one day")
    return frozenset(DAY_NAMES.index(name) for name in names)


def _check_service_account_json(value: str) -> None:
    """A clear message instead of a traceback when the key was pasted wrongly. Never repeats the value."""
    hint = "paste the whole key file as one value, without quotes around it"
    try:
        info = json.loads(value)
    except ValueError:
        raise SettingsError(f"GOOGLE_SERVICE_ACCOUNT_JSON is not valid JSON: {hint}") from None
    if not isinstance(info, dict) or info.get("type") != "service_account" or not info.get("private_key"):
        raise SettingsError(f"GOOGLE_SERVICE_ACCOUNT_JSON is not a service account key: {hint}")


def _money(env: dict, name: str) -> Decimal | None:
    raw = (env.get(name) or "").strip().lstrip("$")
    if not raw:
        return None
    try:
        amount = Decimal(raw)
    except InvalidOperation:
        amount = None
    # Infinity would switch the cap off and NaN cannot be compared: both are refused.
    if amount is None or not amount.is_finite():
        raise SettingsError(f"{name} must be an amount in US dollars, for example 150")
    if amount <= 0:
        raise SettingsError(f"{name} must be above zero")
    return amount


def _research_options(value: str | None) -> tuple[str, ...]:
    """'A,B' into ('A', 'B'). Empty means research is off."""
    names = [part.strip().upper() for part in (value or "").split(",") if part.strip()]
    unknown = sorted(set(names) - set(RESEARCH_OPTION_NAMES))
    if unknown:
        raise SettingsError("RESEARCH_OPTIONS can only name A and/or B (unknown: " + ", ".join(unknown) + ")")
    return tuple(name for name in RESEARCH_OPTION_NAMES if name in names)


def _research_mode(value: str | None) -> str:
    mode = (value or DAILY).strip().lower().replace("-", "_")
    if mode not in (DAILY, AS_NEEDED):
        raise SettingsError("RESEARCH_MODE must be daily or as_needed")
    return mode


def _whole(env: dict, name: str, default: int, highest: int) -> int:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    if not raw.isdigit() or not 1 <= int(raw) <= highest:
        raise SettingsError(f"{name} must be a whole number from 1 to {highest}")
    return int(raw)


def normalise_database_url(url: str) -> str:
    """Supabase and Railway hand out postgres:// or postgresql:// URLs;
    SQLAlchemy with psycopg 3 wants postgresql+psycopg://."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def database_url_from_env(env: dict | None = None) -> str:
    env = dict(os.environ if env is None else env)
    return normalise_database_url(env.get("DATABASE_URL") or "sqlite:///engine.db")


def procrastinate_conninfo(database_url: str) -> str | None:
    """The plain libpq URL Procrastinate wants, or None for SQLite (the queue
    only runs on Postgres)."""
    if database_url.startswith("postgresql+psycopg://"):
        return "postgresql://" + database_url[len("postgresql+psycopg://"):]
    return None


@dataclass
class Settings:
    database_url: str
    run_jobs: bool
    mail_backend: str
    mail_from: str
    resend_api_key: str | None
    outbox_dir: str
    founder_emails: list[str]
    marketing_emails: list[str]
    # Kenneth, or whoever runs the engine. Alerts go to them and the founder.
    ops_emails: list[str]
    monthly_spend_cap_usd: Decimal | None
    run_days: frozenset[int] = field(default_factory=lambda: _run_days(None))
    schedule_timezone: str = DEFAULT_TIMEZONE
    knowledge_base_path: Path = DEFAULT_KNOWLEDGE_BASE
    # Research. Empty options: research is off, no paid call is made.
    research_options: tuple[str, ...] = ()
    research_pain_points_per_day: int = 2
    # The most one option's research may cost in a day; gathering stops there.
    research_run_max_usd: Decimal = DEFAULT_RESEARCH_RUN_MAX_USD
    # as_needed: skip research while at least this many unused themes are in stock, research at least every
    # research_max_gap_days, and refresh news and competitors once they are research_news_max_age_days old.
    research_mode: str = DAILY
    research_stock_min_themes: int = 10
    research_max_gap_days: int = 7
    research_news_max_age_days: int = 3
    # Ideas and the daily email (Phase 2). Off unless IDEAS_ENABLED=1.
    ideas_enabled: bool = False
    # Where the pick and suggestion pages live, e.g. the Railway domain. No trailing slash.
    public_base_url: str = "http://localhost:8000"
    # Reels and images from the picked idea (Phase 3). Off unless CONTENT_ENABLED=1.
    content_enabled: bool = False
    # A reel idea no template fits is told as a storyboard of components (PLAN.md Topic 9, step 2) instead of being
    # left unmade. Off unless STORYBOARDS_ENABLED=1 (needs CONTENT_ENABLED=1).
    storyboards_enabled: bool = False
    # Every reel made by the brag agent (an Agent SDK session in the Brin reel style, then the same gate), instead of a
    # template (Kenneth, 17 Dec 2026). Off unless BRAG_ENABLED=1 (needs CONTENT_ENABLED=1). Images keep their templates.
    brag_voice: bool = False  # a narrator when the director wants one (BRAG_VOICE_ENABLED); needs Kokoro on the machine
    brag_enabled: bool = False
    brag_reel_max_usd: Decimal = Decimal("3")  # one reel's ceiling, build and fix rounds together (BRAG_REEL_MAX_USD)
    brag_image_max_usd: Decimal = Decimal("2")  # one image's ceiling (BRAG_IMAGE_MAX_USD): a still is one frame
    # How to run the HyperFrames CLI (the image installs it as "hyperframes"), where renders go,
    # and how many Chrome processes one render may use.
    hyperframes_cmd: str = "hyperframes"
    renders_dir: Path = Path("renders")
    render_workers: int = 2
    # The social poster's Drive (Phase 3 hand-off): the engine's own service account key, and the
    # poster's root folder (the one holding Inbox). Both unset: rendered pieces wait, and are failed 3 days
    # after their pick with a note that Drive is not set up.
    google_service_account_json: str | None = None
    drive_root_folder_id: str | None = None
    # The dashboard's private API: the Next.js server sends this with every call. start.sh makes a new
    # one at each boot. Unset: the dashboard API answers nothing (503).
    internal_api_token: str | None = None
    # The social poster, so the dashboard can ask it to email the founder a post's review link again
    # (engine/dashboard/review_again.py). Both or neither; the token is the poster's ENGINE_API_TOKEN.
    poster_url: str | None = None
    poster_api_token: str | None = None

    @property
    def poster_link_ready(self) -> bool:
        """Whether the dashboard can ask the social poster to email a review link again."""
        return bool(self.poster_url and self.poster_api_token)

    @property
    def drive_ready(self) -> bool:
        return bool(self.google_service_account_json and self.drive_root_folder_id)

    @property
    def alert_recipients(self) -> list[str]:
        """Kenneth and the founder, without repeats (decided in PLAN.md, Topic 7)."""
        return list(dict.fromkeys(self.ops_emails + self.founder_emails))

    @classmethod
    def from_env(cls, env: dict | None = None) -> "Settings":
        env = dict(os.environ if env is None else env)
        mail_backend = (env.get("MAIL_BACKEND") or "file").strip().lower()
        if mail_backend not in ("file", "resend"):
            raise SettingsError("MAIL_BACKEND must be file or resend")
        settings = cls(
            database_url=database_url_from_env(env),
            run_jobs=env.get("RUN_JOBS", "") == "1",
            mail_backend=mail_backend,
            mail_from=env.get("MAIL_FROM", ""),
            resend_api_key=env.get("RESEND_API_KEY") or None,
            outbox_dir=env.get("OUTBOX_DIR") or "outbox",
            founder_emails=_split_addresses(env.get("FOUNDER_EMAIL")),
            marketing_emails=_split_addresses(env.get("MARKETING_EMAIL")),
            ops_emails=_split_addresses(env.get("OPS_EMAIL")),
            monthly_spend_cap_usd=_money(env, "MONTHLY_SPEND_CAP_USD"),
            run_days=_run_days(env.get("RUN_DAYS")),
            schedule_timezone=_zone_named(env.get("SCHEDULE_TIMEZONE")).key,
            knowledge_base_path=Path(env.get("KNOWLEDGE_BASE_PATH") or DEFAULT_KNOWLEDGE_BASE),
            research_options=_research_options(env.get("RESEARCH_OPTIONS")),
            research_pain_points_per_day=_whole(env, "RESEARCH_PAIN_POINTS_PER_DAY", 2, 5),
            research_run_max_usd=_money(env, "RESEARCH_RUN_MAX_USD") or DEFAULT_RESEARCH_RUN_MAX_USD,
            research_mode=_research_mode(env.get("RESEARCH_MODE")),
            research_stock_min_themes=_whole(env, "RESEARCH_STOCK_MIN_THEMES", 10, 100),
            research_max_gap_days=_whole(env, "RESEARCH_MAX_GAP_DAYS", 7, 30),
            research_news_max_age_days=_whole(env, "RESEARCH_NEWS_MAX_AGE_DAYS", 3, 14),
            ideas_enabled=env.get("IDEAS_ENABLED", "") == "1",
            public_base_url=(env.get("PUBLIC_BASE_URL") or "http://localhost:8000").rstrip("/"),
            content_enabled=env.get("CONTENT_ENABLED", "") == "1",
            storyboards_enabled=env.get("STORYBOARDS_ENABLED", "") == "1",
            brag_enabled=env.get("BRAG_ENABLED", "") == "1",
            brag_voice=env.get("BRAG_VOICE_ENABLED", "") == "1",
            brag_reel_max_usd=_money(env, "BRAG_REEL_MAX_USD") or Decimal("3"),
            brag_image_max_usd=_money(env, "BRAG_IMAGE_MAX_USD") or Decimal("2"),
            hyperframes_cmd=(env.get("HYPERFRAMES_CMD") or "hyperframes").strip(),
            renders_dir=Path(env.get("RENDERS_DIR") or "renders"),
            render_workers=_whole(env, "RENDER_WORKERS", 2, 8),
            google_service_account_json=env.get("GOOGLE_SERVICE_ACCOUNT_JSON") or None,
            drive_root_folder_id=(env.get("DRIVE_ROOT_FOLDER_ID") or "").strip() or None,
            internal_api_token=(env.get("INTERNAL_API_TOKEN") or "").strip() or None,
            poster_url=(env.get("POSTER_URL") or "").strip().rstrip("/") or None,
            poster_api_token=(env.get("POSTER_API_TOKEN") or "").strip() or None,
        )
        cap = settings.monthly_spend_cap_usd
        if cap is not None and cap > MAX_SPEND_CAP_USD:
            raise SettingsError(f"MONTHLY_SPEND_CAP_USD looks like a typo: above ${MAX_SPEND_CAP_USD} a month is refused")
        if settings.run_jobs:
            missing = [name for name in REQUIRED_FOR_JOBS if not env.get(name)]
            if missing:
                raise SettingsError("RUN_JOBS=1 needs these settings: " + ", ".join(missing))
        if settings.run_jobs and settings.research_options and not env.get("ANTHROPIC_API_KEY"):
            raise SettingsError("RESEARCH_OPTIONS with RUN_JOBS=1 needs ANTHROPIC_API_KEY")
        if settings.run_jobs and settings.ideas_enabled:
            missing = [n for n in ("ANTHROPIC_API_KEY", "MARKETING_EMAIL", "PUBLIC_BASE_URL") if not env.get(n)]
            if missing:
                raise SettingsError("IDEAS_ENABLED=1 with RUN_JOBS=1 needs these settings: " + ", ".join(missing))
            if not settings.public_base_url.startswith("https://"):
                raise SettingsError("IDEAS_ENABLED=1 with RUN_JOBS=1 needs PUBLIC_BASE_URL to be an https address")
        if settings.google_service_account_json:
            _check_service_account_json(settings.google_service_account_json)
        if bool(settings.google_service_account_json) != bool(settings.drive_root_folder_id):
            raise SettingsError("GOOGLE_SERVICE_ACCOUNT_JSON and DRIVE_ROOT_FOLDER_ID go together: set both or neither")
        # Pieces are made from the picked idea; IDEAS_ENABLED=1 already needs ANTHROPIC_API_KEY.
        if settings.run_jobs and settings.content_enabled and not settings.ideas_enabled:
            raise SettingsError("CONTENT_ENABLED=1 needs IDEAS_ENABLED=1: pieces are made from the picked idea")
        if settings.storyboards_enabled and not settings.content_enabled:
            raise SettingsError("STORYBOARDS_ENABLED=1 needs CONTENT_ENABLED=1: a storyboard is one way to make a piece")
        if settings.brag_enabled and not settings.content_enabled:
            raise SettingsError("BRAG_ENABLED=1 needs CONTENT_ENABLED=1: the brag agent is one way to make a piece")
        if settings.brag_reel_max_usd <= 0 or settings.brag_reel_max_usd > 20:
            raise SettingsError("BRAG_REEL_MAX_USD must be more than 0 and at most 20 (dollars a reel)")
        if settings.brag_image_max_usd <= 0 or settings.brag_image_max_usd > 20:
            raise SettingsError("BRAG_IMAGE_MAX_USD must be more than 0 and at most 20 (dollars an image)")
        if bool(settings.poster_url) != bool(settings.poster_api_token):
            raise SettingsError("POSTER_URL and POSTER_API_TOKEN go together: set both or neither")
        if settings.poster_api_token is not None and len(settings.poster_api_token) < 32:
            raise SettingsError("POSTER_API_TOKEN must be at least 32 characters (the poster's ENGINE_API_TOKEN)")
        if settings.poster_url and not settings.poster_url.startswith(("https://", "http://127.0.0.1", "http://localhost")):
            raise SettingsError("POSTER_URL must be an https address (the social poster's Railway address)")
        if settings.internal_api_token is not None and len(settings.internal_api_token) < 32:
            raise SettingsError("INTERNAL_API_TOKEN must be at least 32 characters (start.sh makes one)")
        if mail_backend == "resend" and not settings.resend_api_key:
            raise SettingsError("MAIL_BACKEND=resend needs RESEND_API_KEY")
        if mail_backend == "resend" and "@" not in settings.mail_from:
            raise SettingsError("MAIL_BACKEND=resend needs MAIL_FROM, for example Brin Content <content@brinsolutions.com>")
        return settings
