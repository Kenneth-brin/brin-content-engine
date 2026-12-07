import pytest

from engine.config import DEFAULT_KNOWLEDGE_BASE
from engine.knowledge import REQUIRED_SECTIONS, KnowledgeBaseError, load_knowledge_base, parse_knowledge_base


def test_the_real_knowledge_base_loads():
    kb = load_knowledge_base(DEFAULT_KNOWLEDGE_BASE)
    assert kb.title.startswith("Brin Front Desk")
    assert [pp.id for pp in kb.pain_points] == ["PP-01", "PP-02", "PP-03", "PP-04", "PP-05"]
    pp1 = kb.pain_point("PP-01")
    assert pp1.severity == "high"
    assert "lose the booking" in pp1.title
    assert len(pp1.search_phrases) == 8
    assert "med spa missing calls while with patients" in pp1.search_phrases
    assert "r/MedSpa, r/smallbusiness, r/Esthetics" in pp1.discussed_in
    for pp in kb.pain_points:
        for phrase in pp.search_phrases:
            assert not phrase.startswith('"') and "(inferred)" not in phrase


def test_bullets():
    kb = load_knowledge_base(DEFAULT_KNOWLEDGE_BASE)
    assert any(line.startswith('"AI" anywhere') for line in kb.bullets("Do Not Say"))


def _minimal(skip: str | None = None, pain_points: str | None = None) -> str:
    parts = ["# Product: Product Knowledge Base"]
    for name in REQUIRED_SECTIONS:
        if name == skip:
            continue
        parts.append(f"## {name}")
        if name == "Pain Points":
            default = '### PP-01: "It hurts."\n- **Search phrases:** (inferred)\n  - "it hurts"'
            parts.append(pain_points if pain_points is not None else default)
        else:
            parts.append("- something")
    return "\n".join(parts)


def test_a_minimal_file_parses():
    kb = parse_knowledge_base(_minimal())
    assert kb.pain_points[0].search_phrases == ["it hurts"]


def test_a_missing_section_is_refused():
    with pytest.raises(KnowledgeBaseError, match="Do Not Say"):
        parse_knowledge_base(_minimal(skip="Do Not Say"))


def test_no_pain_points_is_refused():
    with pytest.raises(KnowledgeBaseError, match="no pain points"):
        parse_knowledge_base(_minimal(pain_points="nothing here"))


def test_a_pain_point_without_search_phrases_is_refused():
    with pytest.raises(KnowledgeBaseError, match="PP-01 has no search phrases"):
        parse_knowledge_base(_minimal(pain_points='### PP-01: "It hurts."\n- **Severity:** high'))
