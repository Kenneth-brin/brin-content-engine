"""Turning research into ideas (PLAN.md, Topic 3).

Themes come from today's research, every option that ran (during the A/B test
week both), strongest first. With RESEARCH_MODE=as_needed they come from the
stock instead: every recent theme no idea has used yet (research/stock.py), so
a day without research still has themes, and each theme is used once. Each theme brings up to 5 kept pieces of evidence,
verified quotes first. Opus writes the ideas and points each at evidence ids;
the ids are checked against what was actually given, and the evidence trail is
built from the database, so an idea can only cite what research found.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..content import director
from ..content.variety import KINDS, kinds_due, recent_posts
from ..knowledge import KnowledgeBase
from ..llm import OPUS, Claude
from ..research.stock import unused_themes
from ..models import (
    BANKED, EVERGREEN, FRESH, TURNED_DOWN, Evidence, EvidenceCluster, Idea, IdeaBatch, ResearchPlan, ResearchRun,
)
from . import prompts
from .gate import Draft, run_gate
from .trail import build_trail

GENERATE_EFFORT = "high"
MAX_THEMES = 8
EVIDENCE_PER_THEME = 5
RECENT_DAYS = 30
BANK_DAYS = 14  # a banked idea may be offered again within this many days
FRESH_DAYS = 30


@dataclass
class Prepared:
    """An idea that passed the gate, with its trail, ready to save."""

    draft: Draft
    label: str
    summary: str
    sources: str
    newest: date | None
    banked_from_id: int | None = None


def load_themes(session: Session, today: date, from_stock: bool = False) -> tuple[list[dict], dict[int, Evidence]]:
    """Today's themes (or, from_stock, the unused stock), strongest first, and every evidence row they show, by id."""
    if from_stock:
        clusters = session.scalars(unused_themes(today).limit(MAX_THEMES)).all()
    else:
        clusters = session.scalars(
            select(EvidenceCluster).join(ResearchRun).join(ResearchPlan)
            .where(ResearchPlan.run_date == today).order_by(EvidenceCluster.score.desc()).limit(MAX_THEMES)
        ).all()
    themes, shown = [], {}
    for c in clusters:
        rows = session.scalars(select(Evidence).where(Evidence.cluster_id == c.id, Evidence.kept.is_(True))).all()
        rows = sorted(rows, key=lambda e: (not e.quote_verified, -(e.published_on or date.min).toordinal()))[:EVIDENCE_PER_THEME]
        for e in rows:
            shown[e.id] = e
        themes.append({
            "theme_id": c.id, "stream": c.stream, "title": c.title, "summary": c.summary, "score": float(c.score),
            "fresh": c.fresh,
            "evidence": [
                {"evidence_id": e.id, "site": e.site, "published": e.published_on.isoformat() if e.published_on else None,
                 "quote": e.quote, "upvotes": e.upvotes, "comments": e.comments}
                for e in rows
            ],
        })
    return themes, shown


def recent_titles(session: Session, today: date) -> list[str]:
    since = today - timedelta(days=RECENT_DAYS)
    rows = session.scalars(select(Idea.title).join(IdeaBatch).where(IdeaBatch.run_date >= since).order_by(Idea.id.desc()).limit(60))
    return list(dict.fromkeys(rows))


TURNED_DOWN_DAYS = 365


def turned_down(session: Session, today: date) -> list[tuple[str, str]]:
    """Ideas the founder said not to post, with their words: never proposed again."""
    since = today - timedelta(days=TURNED_DOWN_DAYS)
    rows = session.execute(
        select(Idea.title, Idea.founder_feedback).join(IdeaBatch)
        .where(Idea.status == TURNED_DOWN, IdeaBatch.run_date >= since).order_by(Idea.id.desc()).limit(30)
    ).all()
    return [(title, feedback or "") for title, feedback in rows]


def draft_ideas(
    claude: Claude, kb: KnowledgeBase, session: Session, today: date, want: int, suggestion: str | None = None,
    use_bank: bool = False, from_stock: bool = False,
) -> tuple[list[Prepared], list[Draft]]:
    """Write ideas, run them through the gate and attach their trails. (passed, dropped).

    With use_bank, a thin day (fewer fresh themes than ideas wanted) is filled with banked ideas
    whose evidence is still recent before the model is asked for the rest, so evergreen ideas come
    last (PLAN.md, Topic 3). Banked ideas go through the whole gate again, LLM review included.
    Passed ideas come out in order: research-based, then banked, then evergreen."""
    themes, shown = load_themes(session, today, from_stock)
    refused = turned_down(session, today)
    fresh_themes = sum(1 for t in themes if t["fresh"])
    banked = banked_ideas(session, today, want - fresh_themes) if use_bank and fresh_themes < want else []
    streams = sorted({t["stream"] for t in themes})
    drafts: list[Draft] = []
    to_write = want - len(banked)
    designed = claude.services.settings.brag_enabled  # the video agent designs each post: no template limits the ideas
    due = kinds_due(session, today, want) if designed and not suggestion else []  # a suggestion sets its own kind
    if to_write > 0:
        missing = list(due)
        for b in banked:  # what the bank already brings is not asked for again
            if b.draft.kind in missing:
                missing.remove(b.draft.kind)
        if designed:
            raws = director.concepts(claude, kb, themes, recent_titles(session, today), recent_posts(session), missing,
                                     to_write, refused, suggestion, voice=claude.services.settings.brag_voice)
        else:
            answer = claude.structured(
                step="ideas.suggest" if suggestion else "ideas.generate", model=OPUS, system=prompts.GENERATE_SYSTEM,
                prompt=prompts.generate_prompt(kb, themes, recent_titles(session, today), to_write, suggestion, refused),
                schema=prompts.generate_schema(streams), effort=GENERATE_EFFORT,
            )
            raws = answer.get("ideas", [])
        theme_ids = {t["theme_id"] for t in themes}
        for raw in raws[: to_write + 2]:
            ids = [i for i in dict.fromkeys(raw.get("evidence_ids") or []) if isinstance(i, int) and i in shown]
            stream = raw.get("stream") if raw.get("stream") in streams else prompts.EVERGREEN_STREAM
            if not ids:  # nothing real behind it: it is an evergreen idea, whatever the model called it
                stream = prompts.EVERGREEN_STREAM
            drafts.append(Draft(
                title=str(raw.get("title", "")).strip()[:300],
                format=raw.get("format") if raw.get("format") in prompts.FORMATS else "image",
                stream=stream, hook=str(raw.get("hook", "")).strip()[:600], angle=str(raw.get("angle", "")).strip()[:1500],
                cta=str(raw.get("cta", "")).strip()[:300],
                theme_id=raw.get("theme_id") if raw.get("theme_id") in theme_ids and ids else None, evidence_ids=ids,
                kind=raw.get("kind") if raw.get("kind") in KINDS else None,
                style=raw.get("style") if raw.get("style") in director.styles() else None,
                shape=raw.get("shape") if raw.get("shape") in director.shapes() else None,
                notes=[raw["note"]] if raw.get("note") else [],
            ))
        drafts = [d for d in drafts if d.title and d.hook and d.angle]
    banked_by_draft = {id(b.draft): b for b in banked}
    passed, dropped = run_gate(claude, kb, drafts + [b.draft for b in banked], refused)
    researched, reused, evergreen = [], [], []
    for d in passed:
        if id(d) in banked_by_draft:
            reused.append(banked_by_draft[id(d)])
            continue
        evidence = [shown[i] for i in d.evidence_ids]
        summary, sources, newest = build_trail(evidence, today)
        fresh = bool(evidence) and newest is not None and (today - newest).days <= FRESH_DAYS
        (researched if fresh else evergreen).append(Prepared(d, FRESH if fresh else EVERGREEN, summary, sources, newest))
    ideas = (researched + reused + evergreen)[:want]
    if due:  # the first idea is the one made if nobody picks: the kind most overdue goes there
        ideas.sort(key=lambda p: p.draft.kind != due[0])  # stable: the rest keep their order
    return ideas, dropped


def banked_ideas(session: Session, today: date, limit: int) -> list[Prepared]:
    """Earlier ideas that were not picked, whose evidence is still recent. Only originals: an idea is
    offered again at most once (a re-offered copy is never itself reused, and an original that already
    has a copy is skipped)."""
    if limit <= 0:
        return []
    since = today - timedelta(days=BANK_DAYS)
    reused = select(Idea.banked_from_id).where(Idea.banked_from_id.is_not(None))
    rows = session.scalars(
        select(Idea).join(IdeaBatch)
        .where(Idea.status == BANKED, Idea.label == FRESH, Idea.banked_from_id.is_(None),
               IdeaBatch.run_date >= since, IdeaBatch.run_date < today,
               Idea.newest_evidence_on >= today - timedelta(days=FRESH_DAYS), Idea.id.not_in(reused))
        .order_by(Idea.newest_evidence_on.desc(), Idea.rank)
        .limit(limit)
    ).all()
    out = []
    for idea in rows:
        draft = Draft(idea.title, idea.format, idea.stream, idea.hook, idea.angle, idea.cta, idea.cluster_id,
                      banked_from_id=idea.id, kind=idea.kind, style=idea.style, shape=idea.shape)
        out.append(Prepared(draft, FRESH, idea.evidence_summary, idea.sources, idea.newest_evidence_on, banked_from_id=idea.id))
    return out
