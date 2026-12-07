"""Loading the product knowledge base (docs/product-knowledge-base.md).

The file is generated from the product codebase with
prompts/build-product-knowledge-base.md, and its ## headings are fixed by
that prompt's template. The loader refuses a file with a heading missing,
so a regenerated file that drifted from the template fails loudly instead of
feeding the researcher half a product.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED_SECTIONS = (
    "Overview",
    "Target Customers",
    "Pain Points",
    "Features",
    "Upcoming",
    "Integrations",
    "Pricing",
    "Differentiators",
    "Alternatives",
    "Proof Points",
    "Objections",
    "Content Angles",
    "Brand",
    "Calls to Action",
    "Do Not Say",
    "Open TODOs",
)

_H2 = re.compile(r"^## (.+?)\s*$")
_PAIN_POINT = re.compile(r"^### (PP-\d+):\s*(.+?)\s*$")
_FIELD = re.compile(r"^- \*\*(.+?):\*\*\s*(.*)$")
_SUB_ITEM = re.compile(r"^\s{2,}- (.+)$")
_TAG = re.compile(r"\s*\((?:inferred|confirmed)\)\s*", re.IGNORECASE)


class KnowledgeBaseError(ValueError):
    pass


@dataclass
class PainPoint:
    id: str  # "PP-01"
    title: str  # the pain in the customer's own words
    fields: dict[str, str] = field(default_factory=dict)  # "Who feels it" -> text
    search_phrases: list[str] = field(default_factory=list)
    discussed_in: list[str] = field(default_factory=list)

    @property
    def severity(self) -> str:
        return _TAG.sub("", self.fields.get("Severity", "")).strip().lower()


@dataclass
class KnowledgeBase:
    title: str
    sections: dict[str, str]  # heading -> raw markdown under it
    pain_points: list[PainPoint]

    def bullets(self, section: str) -> list[str]:
        """Top-level bullet lines of a section, without the leading '- '."""
        return [line[2:].strip() for line in self.sections.get(section, "").splitlines() if line.startswith("- ")]

    def pain_point(self, pp_id: str) -> PainPoint:
        for pp in self.pain_points:
            if pp.id == pp_id:
                return pp
        raise KeyError(pp_id)


def _clean_item(text: str) -> str:
    text = _TAG.sub(" ", text).strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        text = text[1:-1]
    return text.strip()


def _parse_pain_points(markdown: str) -> list[PainPoint]:
    points: list[PainPoint] = []
    current: PainPoint | None = None
    list_field: str | None = None
    for line in markdown.splitlines():
        heading = _PAIN_POINT.match(line)
        if heading:
            current = PainPoint(id=heading.group(1), title=_clean_item(heading.group(2)))
            points.append(current)
            list_field = None
            continue
        if current is None:
            continue
        item = _FIELD.match(line)
        if item:
            name, value = item.group(1), item.group(2).strip()
            current.fields[name] = value
            list_field = name if name in ("Search phrases", "Where it gets discussed") else None
            continue
        sub = _SUB_ITEM.match(line)
        if sub and list_field:
            target = current.search_phrases if list_field == "Search phrases" else current.discussed_in
            target.append(_clean_item(sub.group(1)))
    return points


def parse_knowledge_base(markdown: str) -> KnowledgeBase:
    title = ""
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in markdown.splitlines():
        if not title and line.startswith("# "):
            title = line[2:].strip()
            continue
        heading = _H2.match(line)
        if heading:
            current = heading.group(1)
            sections[current] = []
            continue
        if current is not None:
            sections[current].append(line)
    missing = [name for name in REQUIRED_SECTIONS if name not in sections]
    if missing:
        raise KnowledgeBaseError("The knowledge base is missing these sections: " + ", ".join(missing))
    text = {name: "\n".join(lines).strip() for name, lines in sections.items()}
    pain_points = _parse_pain_points(text["Pain Points"])
    if not pain_points:
        raise KnowledgeBaseError("The knowledge base has no pain points (### PP-01: ...)")
    for pp in pain_points:
        if not pp.search_phrases:
            raise KnowledgeBaseError(f"{pp.id} has no search phrases")
    return KnowledgeBase(title=title, sections=text, pain_points=pain_points)


def load_knowledge_base(path: Path) -> KnowledgeBase:
    return parse_knowledge_base(Path(path).read_text(encoding="utf-8"))
