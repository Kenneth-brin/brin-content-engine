"""A day's research, end to end (PLAN.md, Topic 2).

1. Rotation picks the pain points (code). Industry news and competitor
   reviews come along on every run. With RESEARCH_MODE=as_needed the scheduled
   run first checks the stock of unused themes and may research only what ran
   low, news only, or nothing (research/stock.py); research-now always runs.
2. Opus plans the searches. The plan is shared by both options.
3. For each option in RESEARCH_OPTIONS: gather per stream (option A: Haiku,
   option B: Opus), then Opus judges and groups the evidence into scored themes.
   During the test week both options run on the same plan, so the comparison
   is fair (python -m engine research-report).

Money:
  - RESEARCH_RUN_MAX_USD is per option per US Central day, however many runs
    that day has. Gathering stops at GATHER_SHARE of it, leaving room for the
    judge; the judge runs only while the day's spend is under the ceiling. At
    most one call can cross it.
  - The monthly spend cap stops everything (costs.ensure_budget on every call).
Research runs once a day: the scheduled run skips a day already researched
(for example by research-now), and research-now needs --again to run twice.
Nothing runs while the engine is paused.

Failures: one stream failing does not stop the option's other streams; one
option failing does not stop the other. Evidence gathered before a failure
is kept.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select

from .. import notices, state
from ..config import AS_NEEDED
from ..costs import SpendCapReached
from ..knowledge import load_knowledge_base
from ..llm import HAIKU, OPUS, Claude, Truncated
from ..models import RUNNING, DONE, FAILED, STOPPED, Evidence, EvidenceCluster, ResearchPlan, ResearchRun, UsageEntry, utcnow
from ..schedule import STALE_AFTER
from ..schedule import today as central_today
from ..services import Services
from . import prompts
from .gather import CEILING, gather
from .rotation import EXTRA_STREAMS, pick_pain_points
from .stock import Decision, decide
from .scoring import Post, score_theme

log = logging.getLogger(__name__)

GATHERERS = {"A": (HAIKU, "medium"), "B": (OPUS, "low")}
PLAN_EFFORT = "medium"
JUDGE_EFFORT = "medium"  # high effort's longer thinking risks running past max_tokens on a full day
GATHER_SHARE = Decimal("0.7")  # gathering stops at 70% of the option's ceiling: the rest is the judge's
RECENT_DAYS = 30
MAX_JUDGE_ITEMS = 60  # newest first; the rest are saved as not judged
MAX_QUERIES_PER_PAIN_POINT = 4
MAX_QUERIES_PER_EXTRA_STREAM = 2
NOT_JUDGED = "Not judged: over the day's judging limit."


def run_research(
    services: Services, job_run_id: int | None = None, client: Any = None, today: date | None = None, again: bool = False,
    scheduled: bool = False,
) -> str:
    """scheduled: the 6 AM job, which follows RESEARCH_MODE. research-now leaves it False and always runs."""
    settings = services.settings
    if not settings.research_options:
        return "Research is off (RESEARCH_OPTIONS is not set)."
    today = today or central_today(utcnow())
    with services.sessions() as session:
        if state.is_paused(session):
            return "Research did not run: the engine is paused."
        already = session.scalar(
            select(func.count()).select_from(ResearchRun).join(ResearchPlan)
            .where(ResearchPlan.run_date == today, ResearchRun.status.in_(_PRODUCED), ResearchRun.gathered_streams != "")
        )
        if already and not again:
            return f"Already researched today ({today}); research-now --again runs it once more."
        last = _last_researched(session)
        recent_themes = _recent_themes(session, today)
        kb = load_knowledge_base(settings.knowledge_base_path)
        if scheduled:
            decision = decide(session, settings, kb.pain_points, last, today)
        else:
            decision = Decision(True, pick_pain_points(kb.pain_points, last, settings.research_pain_points_per_day), "")
    if not decision.run:
        return f"Research skipped: {decision.reason}."
    pain_points = decision.pain_points
    streams = [pp.id for pp in pain_points] + list(EXTRA_STREAMS)
    descriptions = prompts.stream_descriptions(kb, pain_points)

    planner = Claude(services, client, run_id=job_run_id)
    plan_text, plan_schema = prompts.plan_prompt(kb, pain_points, streams, today)
    try:
        answer = planner.structured(
            step="research.plan", model=OPUS, system=prompts.PLAN_SYSTEM, prompt=plan_text, schema=plan_schema,
            effort=PLAN_EFFORT,
        )
    except SpendCapReached as exc:
        return f"Research skipped: {exc}"
    queries = _clean_queries(answer.get("queries", []), set(streams))
    if not queries:
        raise RuntimeError("The planner returned no usable searches.")
    with services.sessions() as session:
        plan = ResearchPlan(job_run_id=job_run_id, run_date=today, streams=",".join(streams), queries=json.dumps(queries))
        session.add(plan)
        session.commit()
        plan_id = plan.id

    day = _Day(kb, queries, streams, descriptions, recent_themes, today)
    outcomes = []
    for option in settings.research_options:
        outcome = _run_option(services, client, job_run_id, plan_id, option, day)
        outcomes.append(outcome)
        if outcome.spend_cap:
            break  # the monthly cap stops every option, not just this one

    why = f"As needed: {decision.reason}. " if scheduled and settings.research_mode == AS_NEEDED else ""
    summary = why + f"Plan: {len(queries)} searches over {', '.join(streams)}. " + " ".join(o.line for o in outcomes)
    failed = [o for o in outcomes if o.status == FAILED]
    if failed and len(failed) == len(outcomes):
        raise RuntimeError(summary)
    for o in failed:  # one option failed, the other worked: say so without failing the day
        with services.sessions() as session:
            notices.notify_once(
                session, services.mailer, key=f"research-option-failed:{o.option}:{today}",
                recipients=settings.alert_recipients,
                subject=f"Content engine: research option {o.option} failed",
                text=f"Research option {o.option} failed on {today}; the other option's results were kept.\n\n{o.line}",
            )
    return summary


@dataclass
class _Day:
    kb: Any
    queries: list[dict]
    streams: list[str]
    descriptions: dict[str, str]
    recent_themes: list[str]
    today: date


@dataclass
class OptionOutcome:
    option: str
    status: str
    line: str
    spend_cap: bool = False


@dataclass
class _Tally:
    items: list[dict] = field(default_factory=list)
    rejected: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    gathered: list[str] = field(default_factory=list)  # streams really searched

    def reject(self, reason: str, count: int = 1) -> None:
        self.rejected[reason] = self.rejected.get(reason, 0) + count


def _run_option(services: Services, client: Any, job_run_id: int | None, plan_id: int, option: str, day: _Day) -> OptionOutcome:
    settings = services.settings
    model, effort = GATHERERS[option]
    claude = Claude(services, client, run_id=job_run_id)
    ceiling = settings.research_run_max_usd
    with services.sessions() as session:
        busy = _settle_unfinished(session, option, day.today)
        if busy:
            return OptionOutcome(option, STOPPED, f"Option {option}: not run, another run of it is in progress today.")
        earlier = _spent_today(session, option, day.today)
        used_urls = _used_urls(session, option, day.today)
        run = ResearchRun(
            plan_id=plan_id, option=option, gatherer_model=model, status="running", searches=0, fetches=0,
            items_found=0, items_rejected=0, items_kept=0,
        )
        session.add(run)
        session.commit()
        run_id = run.id
    claude.research_run_id = run_id

    def day_spend() -> Decimal:
        return earlier + claude.spent

    def gathering_over() -> bool:
        return day_spend() >= ceiling * GATHER_SHARE

    tally = _Tally()
    status, kept, spend_cap = DONE, 0, False
    try:
        if day_spend() >= ceiling:
            status = STOPPED
            tally.notes.append(f"today's ${ceiling} ceiling for option {option} was already used")
        else:
            status, spend_cap = _gather_streams(claude, option, model, effort, day, used_urls, gathering_over, tally)
            if status == FAILED:
                raise RuntimeError("; ".join(tally.notes) or "every stream failed")
            if spend_cap:
                _save_quietly(services, run_id, tally.items, "Not judged: spend cap.")
            elif day_spend() >= ceiling:
                status = STOPPED
                tally.notes.append(f"not judged: today's ${ceiling} ceiling was reached")
                _save_quietly(services, run_id, tally.items, "Not judged: the day's ceiling was reached.")
            else:
                kept, judge_stopped = _judge_and_save(
                    services, claude, run_id, option, day, tally.items, lambda: day_spend() >= ceiling
                )
                if judge_stopped:
                    status = STOPPED
                    tally.notes.append(f"judge retry not run: today's ${ceiling} ceiling was reached")
    except SpendCapReached as exc:
        status, spend_cap = STOPPED, True
        tally.notes.append(f"spend cap: {exc}")
        _save_quietly(services, run_id, tally.items, "Not judged: spend cap.")
    except Exception as exc:  # recorded on the run; the other option still goes ahead
        log.exception("Research option %s failed", option)
        status = FAILED
        tally.notes.append(f"{type(exc).__name__}: {exc}"[:1000])
        _save_quietly(services, run_id, tally.items, "Not judged: the option failed.")

    with services.sessions() as session:
        run = session.get(ResearchRun, run_id)
        run.status = status
        run.searches, run.fetches = claude.searches, claude.fetches
        run.items_found = len(tally.items) + sum(tally.rejected.values())
        run.items_rejected = sum(tally.rejected.values())
        run.items_kept = kept
        run.cost_usd = claude.spent
        run.gathered_streams = ",".join(tally.gathered)[:200]
        run.finished_at = utcnow()
        rejected_text = ", ".join(f"{n} {reason}" for reason, n in sorted(tally.rejected.items())) or "none"
        run.detail = (f"Rejected: {rejected_text}." + (" " + "; ".join(tally.notes) + "." if tally.notes else ""))[:4000]
        session.commit()
    line = (
        f"Option {option} ({model}): {status}, {len(tally.items)} candidates, {kept} kept, "
        f"{claude.searches} searches, ${claude.spent:.2f}." + (f" ({'; '.join(tally.notes)})" if tally.notes else "")
    )
    return OptionOutcome(option, status, line, spend_cap)


def _gather_streams(claude, option, model, effort, day: _Day, used_urls, gathering_over, tally: _Tally) -> tuple[str, bool]:
    """Gather every stream that has searches. Returns (status, spend_cap_hit)."""
    status, attempted, errors = DONE, 0, 0
    tool = prompts.record_tool(day.streams)
    for stream in day.streams:
        stream_queries = [q for q in day.queries if q["stream"] == stream]
        if not stream_queries:
            continue
        if gathering_over():
            status = STOPPED
            tally.notes.append(f"stopped before {stream}: {CEILING}")
            break
        attempted += 1
        result = gather(
            claude, step=f"research.gather.{option}", model=model, effort=effort, system=prompts.GATHER_SYSTEM,
            prompt=prompts.gather_prompt(stream_queries, day.descriptions, day.today), record_tool=tool,
            streams=set(day.streams), today=day.today, over_budget=gathering_over,
        )
        if result.requests:
            tally.gathered.append(stream)
        known = {i["url"] for i in tally.items}
        for item in result.items:
            if item["url"] in used_urls:
                tally.reject("already used on an earlier day")
            elif item["url"] in known:
                tally.reject("duplicate")
            else:
                tally.items.append(item)
                known.add(item["url"])
        for reason, count in result.rejected.items():
            tally.reject(reason, count)
        if result.hit_ceiling:
            status = STOPPED
        if result.stopped:
            tally.notes.append(f"{stream}: {result.stopped}")
        if isinstance(result.error, SpendCapReached):
            tally.notes.append(f"spend cap: {result.error}")
            return STOPPED, True
        if result.error is not None:
            errors += 1
            tally.notes.append(f"{stream} failed: {type(result.error).__name__}: {result.error}"[:500])
            log.warning("Research %s, stream %s failed: %s", option, stream, result.error)
    if attempted and errors == attempted and not tally.items:
        return FAILED, False
    return status, False


def _save_quietly(services: Services, run_id: int, items: list[dict], reason: str) -> None:
    """Save evidence from a failure path. A failure here is logged, never raised, so the run's
    status and cost are always written afterwards."""
    try:
        _save_items(services, run_id, items, reason)
    except Exception:
        log.exception("Could not save %s evidence items for research run %s", len(items), run_id)


def _save_items(services: Services, run_id: int, items: list[dict], reason: str) -> None:
    with services.sessions() as session:
        session.add_all(Evidence(research_run_id=run_id, kept=False, judge_reason=reason, **item) for item in items)
        session.commit()


def _judge_and_save(
    services: Services, claude: Claude, run_id: int, option: str, day: _Day, items: list[dict], over_ceiling
) -> tuple[int, bool]:
    """(items kept, stopped at the ceiling)."""
    if not items:
        return 0, False
    ordered = sorted(items, key=lambda i: i["published_on"] or date.min, reverse=True)
    judged, unjudged = ordered[:MAX_JUDGE_ITEMS], ordered[MAX_JUDGE_ITEMS:]
    try:
        verdict = _judge(claude, option, day, judged)
    except Truncated:  # one retry on half the items, so a long day still gets judged
        if over_ceiling():  # the cut-off call may itself have crossed the ceiling
            _save_items(services, run_id, ordered, "Not judged: the day's ceiling was reached.")
            return 0, True
        half = len(judged) // 2 or 1
        judged, unjudged = judged[:half], judged[half:] + unjudged
        verdict = _judge(claude, option, day, judged)
    decisions = {d["id"]: d for d in verdict.get("items", []) if isinstance(d.get("id"), int) and 0 <= d["id"] < len(judged)}
    with services.sessions() as session:
        rows = []
        for n, item in enumerate(judged):
            d = decisions.get(n, {})
            stream = d.get("stream") if d.get("stream") in day.streams else item["stream"]
            row = Evidence(research_run_id=run_id, **{**item, "stream": stream})
            row.kept = bool(d.get("keep"))
            row.relevance, row.product_fit = d.get("relevance"), d.get("product_fit")
            row.judge_reason = d.get("reason") or "No decision from the judge."
            rows.append(row)
        session.add_all(rows)
        session.add_all(Evidence(research_run_id=run_id, kept=False, judge_reason=NOT_JUDGED, **item) for item in unjudged)
        session.flush()
        placed: set[int] = set()
        for theme in verdict.get("themes", []):
            ids = [i for i in dict.fromkeys(theme.get("item_ids", []))
                   if isinstance(i, int) and 0 <= i < len(rows) and rows[i].kept and i not in placed]
            if not ids:
                continue
            placed.update(ids)
            members = [rows[i] for i in ids]
            similar = bool(theme.get("similar_to_recent"))
            scored = score_theme([Post(m.published_on, m.upvotes, m.comments, m.product_fit) for m in members], similar, day.today)
            cluster = EvidenceCluster(
                research_run_id=run_id, stream=theme.get("stream") if theme.get("stream") in day.streams else members[0].stream,
                title=str(theme.get("title", ""))[:1000], summary=str(theme.get("summary", ""))[:2000],
                evidence_count=len(members), newest_on=scored.newest_on, similar_to_recent=similar,
                fresh=scored.fresh, score=scored.score,
            )
            session.add(cluster)
            session.flush()
            for m in members:
                m.cluster_id = cluster.id
        session.commit()
        return sum(1 for r in rows if r.kept), False


def _judge(claude: Claude, option: str, day: _Day, items: list[dict]) -> dict:
    shown = [
        {
            "id": n, "stream": i["stream"], "site": i["site"], "source_type": i["source_type"], "title": i["title"],
            "quote": i["quote"], "published": i["published_on"].isoformat() if i["published_on"] else "unknown",
            "upvotes": i["upvotes"], "comments": i["comments"], "why_relevant": i["why_relevant"],
        }
        for n, i in enumerate(items)
    ]
    return claude.structured(
        step=f"research.judge.{option}", model=OPUS, system=prompts.JUDGE_SYSTEM,
        prompt=prompts.judge_prompt(day.kb, day.descriptions, shown, day.recent_themes),
        schema=prompts.judge_schema(day.streams), effort=JUDGE_EFFORT,
    )


def _clean_queries(raw: list[Any], streams: set[str]) -> list[dict]:
    """Usable, distinct searches, capped per stream so no stream crowds out another
    (4 per pain point, 2 each for industry news and competitors)."""
    seen, per_stream, queries = set(), {}, []
    for q in raw:
        if not isinstance(q, dict) or q.get("stream") not in streams:
            continue
        stream = q["stream"]
        cap = MAX_QUERIES_PER_EXTRA_STREAM if stream in EXTRA_STREAMS else MAX_QUERIES_PER_PAIN_POINT
        text = " ".join(str(q.get("query", "")).split())[:300]
        if not text or text.lower() in seen or per_stream.get(stream, 0) >= cap:
            continue
        seen.add(text.lower())
        per_stream[stream] = per_stream.get(stream, 0) + 1
        queries.append({"stream": stream, "query": text, "intent": str(q.get("intent", ""))[:300]})
    return queries


_PRODUCED = (DONE, STOPPED)  # a day counts as researched only when an option produced something


def _last_researched(session) -> dict[str, date]:
    """The last day each stream was really searched, by any run (a stream the spend cap or an
    error stopped before its first search does not count)."""
    last: dict[str, date] = {}
    rows = session.execute(
        select(ResearchRun.gathered_streams, ResearchPlan.run_date).join(ResearchPlan)
        .where(ResearchRun.gathered_streams != "")
    )
    for streams, run_date in rows:
        for stream in streams.split(","):
            if stream not in last or run_date > last[stream]:
                last[stream] = run_date
    return last


def _spent_today(session, option: str, today: date, research_run_id: int | None = None) -> Decimal:
    """What this option's research cost today, from the cost log: every call is recorded the moment
    it is made, so a run that crashed half way still counts. research_run_id narrows it to one run."""
    query = (
        select(func.coalesce(func.sum(UsageEntry.cost_usd), 0))
        .join(ResearchRun, UsageEntry.research_run_id == ResearchRun.id).join(ResearchPlan)
        .where(ResearchPlan.run_date == today, ResearchRun.option == option)
    )
    if research_run_id is not None:
        query = query.where(ResearchRun.id == research_run_id)
    return Decimal(session.scalar(query) or 0)


def _settle_unfinished(session, option: str, today: date) -> bool:
    """True when another run of this option is still going today. One left 'running' for longer than
    STALE_AFTER was interrupted (a crash or redeploy): it is closed as failed, with its real cost."""
    unfinished = session.scalars(
        select(ResearchRun).join(ResearchPlan)
        .where(ResearchPlan.run_date == today, ResearchRun.option == option, ResearchRun.status == RUNNING)
    ).all()
    busy = False
    for run in unfinished:
        started = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=utcnow().tzinfo)
        if utcnow() - started < STALE_AFTER:
            busy = True
            continue
        run.status, run.finished_at = FAILED, utcnow()
        run.cost_usd = _spent_today(session, option, today, run.id)
        run.detail = ((run.detail or "") + " Interrupted: the run never finished.").strip()
    session.commit()
    return busy


def _recent_themes(session, today: date) -> list[str]:
    since = today - timedelta(days=RECENT_DAYS)
    rows = session.execute(
        select(EvidenceCluster.title).join(ResearchRun).join(ResearchPlan)
        .where(ResearchPlan.run_date >= since, ResearchPlan.run_date < today).order_by(EvidenceCluster.score.desc()).limit(40)
    )
    return list(dict.fromkeys(title for (title,) in rows))


def _used_urls(session, option: str, today: date) -> set[str]:
    """Pages this option already kept as evidence on an earlier day in the last 30 days.
    Per option, so the A and B comparison is not skewed by the other option's finds."""
    since = today - timedelta(days=RECENT_DAYS)
    rows = session.execute(
        select(Evidence.url).join(ResearchRun).join(ResearchPlan)
        .where(Evidence.kept.is_(True), ResearchRun.option == option, ResearchPlan.run_date >= since, ResearchPlan.run_date < today)
    )
    return {url for (url,) in rows}
