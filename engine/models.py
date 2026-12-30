"""The engine's own tables: jobs, costs, alerts, research, ideas and pieces.

Procrastinate's queue tables live in the same database; their schema comes
from Procrastinate itself (see the first migration).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# JobRun.status
RUNNING = "running"
DONE = "done"
FAILED = "failed"
SKIPPED = "skipped"


class JobRun(Base):
    """One run of a scheduled job. (job, run_date) is unique, so a slot runs
    once per day however often the scheduler ticks or restarts."""

    __tablename__ = "job_runs"
    __table_args__ = (UniqueConstraint("job", "run_date", name="uq_job_runs_job_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job: Mapped[str] = mapped_column(String(64))
    run_date: Mapped[date] = mapped_column(Date)  # the US Central date the slot belongs to
    status: Mapped[str] = mapped_column(String(16), default=RUNNING)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    detail: Mapped[str | None] = mapped_column(Text)


class UsageEntry(Base):
    """What one paid call cost. Written for every LLM call, search batch,
    video generation, and so on, so spend is known per run and per month."""

    __tablename__ = "usage_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("job_runs.id", ondelete="SET NULL"))
    # The research run this call belonged to, so a day's spend per option is known even after a crash.
    research_run_id: Mapped[int | None] = mapped_column(Integer, index=True)
    step: Mapped[str] = mapped_column(String(64))  # e.g. research.gather, ideas, compliance
    provider: Mapped[str] = mapped_column(String(32))  # anthropic, higgsfield, ...
    model: Mapped[str] = mapped_column(String(64))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_5m_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_1h_tokens: Mapped[int] = mapped_column(Integer, default=0)
    web_searches: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    month: Mapped[str] = mapped_column(String(7), index=True)  # "2026-12", US Central
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Notice(Base):
    """An alert. The key makes it one email per incident (or per month, for
    spend warnings) however often the problem is seen. It is stored before it
    is sent, so an email that fails to go out is retried on the next tick
    (sent_at stays empty until it has gone)."""

    __tablename__ = "notices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(200), unique=True)
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    recipients: Mapped[str] = mapped_column(Text)  # comma separated
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    times_seen: Mapped[int] = mapped_column(Integer, default=1)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EngineState(Base):
    """Small switches people set, such as the pause switch."""

    __tablename__ = "engine_state"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(200))


# ---------------------------------------------------------------- research (Phase 1)

# ResearchRun.status
STOPPED = "stopped"  # ended early on purpose (the run's cost ceiling or the spend cap)


class ResearchPlan(Base):
    """What to research on one day: the pain points picked by rotation and the
    searches the planner wrote. Shared by option A and option B on test days."""

    __tablename__ = "research_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_run_id: Mapped[int | None] = mapped_column(ForeignKey("job_runs.id", ondelete="SET NULL"))
    run_date: Mapped[date] = mapped_column(Date, index=True)
    streams: Mapped[str] = mapped_column(String(200))  # "PP-01,PP-04,industry-news,competitor"
    queries: Mapped[str] = mapped_column(Text)  # JSON list of {stream, query, intent}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ResearchRun(Base):
    """One option's research for one plan: gathering then judging."""

    __tablename__ = "research_runs"
    __table_args__ = (UniqueConstraint("plan_id", "option", name="uq_research_runs_plan_option"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("research_plans.id", ondelete="CASCADE"))
    option: Mapped[str] = mapped_column(String(1))  # "A" or "B"
    gatherer_model: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default=RUNNING)
    detail: Mapped[str | None] = mapped_column(Text)
    searches: Mapped[int] = mapped_column(Integer, default=0)
    fetches: Mapped[int] = mapped_column(Integer, default=0)
    items_found: Mapped[int] = mapped_column(Integer, default=0)
    items_rejected: Mapped[int] = mapped_column(Integer, default=0)  # cited a URL its searches never returned
    items_kept: Mapped[int] = mapped_column(Integer, default=0)
    # Streams that were really searched (at least one answered request): what rotation counts.
    gathered_streams: Mapped[str] = mapped_column(String(200), default="")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=Decimal(0))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EvidenceCluster(Base):
    """A theme: several posts about the same pain, scored for the ideas step."""

    __tablename__ = "evidence_clusters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    research_run_id: Mapped[int] = mapped_column(ForeignKey("research_runs.id", ondelete="CASCADE"), index=True)
    stream: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(Text)  # in the customer's words
    summary: Mapped[str] = mapped_column(Text)
    evidence_count: Mapped[int] = mapped_column(Integer)
    newest_on: Mapped[date | None] = mapped_column(Date)
    similar_to_recent: Mapped[bool] = mapped_column(Boolean, default=False)
    fresh: Mapped[bool] = mapped_column(Boolean, default=False)  # backed by evidence from the last 30 days
    score: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Evidence(Base):
    """One real post or page, with the quote that shows the pain. No author
    names or usernames are kept."""

    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("research_run_id", "url", name="uq_evidence_run_url"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    research_run_id: Mapped[int] = mapped_column(ForeignKey("research_runs.id", ondelete="CASCADE"), index=True)
    cluster_id: Mapped[int | None] = mapped_column(ForeignKey("evidence_clusters.id", ondelete="SET NULL"))
    stream: Mapped[str] = mapped_column(String(32))  # PP-01 ... or industry-news / competitor
    url: Mapped[str] = mapped_column(Text, index=True)
    site: Mapped[str] = mapped_column(String(200))
    source_type: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(Text)
    quote: Mapped[str] = mapped_column(Text)
    # True when the page was fetched and the quote was found on it word for word.
    quote_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    published_on: Mapped[date | None] = mapped_column(Date)
    upvotes: Mapped[int | None] = mapped_column(Integer)
    comments: Mapped[int | None] = mapped_column(Integer)
    why_relevant: Mapped[str] = mapped_column(Text)
    kept: Mapped[bool] = mapped_column(Boolean, default=False)
    relevance: Mapped[int | None] = mapped_column(Integer)  # 0 to 5, from the judge
    product_fit: Mapped[int | None] = mapped_column(Integer)  # 0 to 5, from the judge
    judge_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------- ideas and the daily email (Phase 2)

# IdeaBatch.kind
MORNING = "morning"
SUGGESTION = "suggestion"
# IdeaBatch.status
QUEUED = "queued"  # a suggestion waiting for the worker
SENDING = "sending"  # being made or emailed; never picked up again, so a crash cannot send twice
SENT = "sent"
EMPTY = "empty"  # no idea passed the gate; nothing was emailed

# Idea.status
PROPOSED = "proposed"
PICKED = "picked"
AUTO_PICKED = "auto_picked"
BANKED = "banked"  # not picked; may be offered again while its evidence is recent
DROPPED = "dropped"  # failed the compliance gate three times
PUBLISHED = "published"  # made, approved and posted
TURNED_DOWN = "turned_down"  # the founder said not to post it; never proposed again (founder_feedback says why)

# Idea.label
FRESH = "fresh"  # backed by research from the last 30 days
EVERGREEN = "evergreen"  # from the knowledge base's content angles, no fresh evidence


class IdeaBatch(Base):
    """One email's worth of ideas: the morning set, or a set made from a suggestion."""

    __tablename__ = "idea_batches"
    # slot: 0 for the morning set, 1 to 3 for the day's suggestions. Unique per day, so the
    # database itself refuses a second morning set or a fourth suggestion, even at the same instant.
    __table_args__ = (UniqueConstraint("run_date", "slot", name="uq_idea_batches_day_slot"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_date: Mapped[date] = mapped_column(Date, index=True)  # US Central
    slot: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(16))
    suggestion: Mapped[str | None] = mapped_column(Text)
    requested_by: Mapped[str | None] = mapped_column(String(320))
    status: Mapped[str] = mapped_column(String(16))
    detail: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Idea(Base):
    __tablename__ = "ideas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("idea_batches.id", ondelete="CASCADE"), index=True)
    rank: Mapped[int] = mapped_column(Integer)  # 1 is the engine's top choice (used at the cutoff)
    title: Mapped[str] = mapped_column(Text)
    format: Mapped[str] = mapped_column(String(16))  # reel or image
    kind: Mapped[str | None] = mapped_column(String(16))  # creative, educational or selling (content/variety.py)
    style: Mapped[str | None] = mapped_column(String(32))  # how it looks: agent/director/styles
    shape: Mapped[str | None] = mapped_column(String(32))  # how the story runs: agent/director/shapes.md
    stream: Mapped[str] = mapped_column(String(32))  # PP-01 ... industry-news, competitor, evergreen
    hook: Mapped[str] = mapped_column(Text)
    angle: Mapped[str] = mapped_column(Text)
    cta: Mapped[str] = mapped_column(Text)
    label: Mapped[str] = mapped_column(String(16))
    cluster_id: Mapped[int | None] = mapped_column(Integer)
    evidence_summary: Mapped[str] = mapped_column(Text)  # without the age: that is worked out on the day it is shown
    sources: Mapped[str] = mapped_column(Text)  # JSON list of {url, site, published, quote, verified}
    newest_evidence_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16))
    gate_notes: Mapped[str | None] = mapped_column(Text)  # what the compliance gate said, rewrites included
    banked_from_id: Mapped[int | None] = mapped_column(Integer)  # offered again from an earlier batch
    founder_feedback: Mapped[str | None] = mapped_column(Text)  # why the founder turned it down
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DayPick(Base):
    """The day's chosen idea. run_date is the key, so the first pick wins and any later one fails."""

    __tablename__ = "day_picks"

    run_date: Mapped[date] = mapped_column(Date, primary_key=True)
    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id", ondelete="CASCADE"))
    picked_by: Mapped[str] = mapped_column(String(320))  # an address, or "the 3 PM cutoff"
    automatic: Mapped[bool] = mapped_column(Boolean, default=False)
    picked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IdeaLink(Base):
    """A link in an ideas email. Only a digest of the token is stored, never the token."""

    __tablename__ = "idea_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[str] = mapped_column(String(16))  # pick or suggest
    batch_id: Mapped[int] = mapped_column(ForeignKey("idea_batches.id", ondelete="CASCADE"), index=True)
    idea_id: Mapped[int | None] = mapped_column(ForeignKey("ideas.id", ondelete="CASCADE"))
    recipient: Mapped[str] = mapped_column(String(320))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------- pieces (Phase 3)

# Piece.status
WAITING = "waiting"  # claimed, not made yet: paused, at the spend cap, or a passing outage
SCRIPTING = "scripting"  # the script is being written; never picked up twice
SCRIPTED = "scripted"  # passed the compliance gate; ready to render
RENDERING = "rendering"  # being rendered; never picked up twice
RENDERED = "rendered"  # rendered and through the automatic QA; ready for the poster
HANDING_OFF = "handing_off"  # being put in the poster's Drive Inbox; never picked up twice
WITH_POSTER = "with_poster"  # in the poster's Inbox: the founder approves or rejects it there
POSTED = "posted"  # the poster put it out (its folder reached Posted)
REJECTED = "rejected"  # the founder did not approve it; its feedback is read next
READING_FEEDBACK = "reading_feedback"  # the feedback is being read; never picked up twice
WITH_MARKETING = "with_marketing"  # left in Rejected for marketing (unclear feedback, or rejected again)
NOT_POSTED = "not_posted"  # the founder said not to post it
WITHDRAWN = "withdrawn"  # its folder was deleted from the poster's Drive
NO_TEMPLATE = "no_template"  # no template can tell this idea yet; nothing was made
# FAILED (above): the gate failed it three times, or something broke


class Piece(Base):
    """What the engine makes from a picked idea. idea_id is unique: one piece per idea, so
    inserting the row is the claim. Moving it from waiting to scripting is a conditional update, so a second
    worker or a retry cannot make it twice."""

    __tablename__ = "pieces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id", ondelete="CASCADE"), unique=True)
    run_date: Mapped[date] = mapped_column(Date, index=True)  # US Central, the day it was picked
    format: Mapped[str] = mapped_column(String(16))  # reel or image
    template: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # tries started (the spend cap does not count)
    script: Mapped[str | None] = mapped_column(Text)  # JSON: what the writer wrote, captions with {link}
    variables: Mapped[str | None] = mapped_column(Text)  # JSON: the template's slots, filled
    captions: Mapped[str | None] = mapped_column(Text)  # JSON: facebook, instagram, linkedin, links in
    gate_notes: Mapped[str | None] = mapped_column(Text)
    detail: Mapped[str | None] = mapped_column(Text)
    render_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Where the rendered file is on this server. The disk is not kept across deploys: a missing
    # file is rendered again (free, and the same text gives the same video).
    video_path: Mapped[str | None] = mapped_column(Text)
    video_sha256: Mapped[str | None] = mapped_column(String(64))
    qa: Mapped[str | None] = mapped_column(Text)  # JSON: the automatic QA's notes and the video's numbers
    rendered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The post folder in the poster's Drive, saved the moment it exists (so a retry can tell
    # a folder that reached Inbox from a half-built one).
    drive_folder_id: Mapped[str | None] = mapped_column(String(128))
    handoff_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    handed_off_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Reject and remake (PLAN.md, Topic 6): which version this is (0 the first), the founder's feedback
    # it answers, and the day its current round began (the 3-day limit counts from there).
    revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    feedback: Mapped[str | None] = mapped_column(Text)
    cycle_on: Mapped[date | None] = mapped_column(Date)
    rejected_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------- the dashboard


class DashboardLogin(Base):
    """A sign-in link emailed to Kenneth or the founder. Only a digest of the token is stored;
    it works once, within minutes."""

    __tablename__ = "dashboard_logins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DashboardSession(Base):
    """A signed-in browser. Only a digest of the session token is stored."""

    __tablename__ = "dashboard_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str] = mapped_column(String(320))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
