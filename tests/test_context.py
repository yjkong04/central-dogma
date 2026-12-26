"""Context assembler tests. Pure/offline."""

from api.context import assemble_context, sections_covered
from api.schemas import Citation, Modality


def _t(sid, section, snippet, score, paper="P1"):
    return Citation(
        modality=Modality.TEXT, paper_id=paper, source_id=sid, section=section, snippet=snippet, score=score
    )


def _f(sid, snippet, score, label="Figure 1", paper="P1"):
    return Citation(
        modality=Modality.FIGURE, paper_id=paper, source_id=sid, section=None,
        figure_label=label, snippet=snippet, score=score,
    )


def test_dedupe_by_source_id():
    out = assemble_context([_t("c1", "M", "x", 0.9), _t("c1", "M", "x", 0.9)], per_section_cap=5)
    assert len([c for c in out if c.modality == Modality.TEXT]) == 1


def test_section_diversity_cap():
    cites = [_t(f"m{i}", "Methods", f"text{i}", 0.9 - i * 0.01) for i in range(4)]
    cites.append(_t("r0", "Results", "res", 0.5))
    out = assemble_context(cites, per_section_cap=2, char_budget=100000)
    assert len([c for c in out if c.section == "Methods"]) == 2
    assert len([c for c in out if c.section == "Results"]) == 1


def test_char_budget_truncates_but_keeps_one():
    cites = [_t(f"c{i}", f"S{i}", "x" * 100, 0.9 - i * 0.01) for i in range(10)]
    out = assemble_context(cites, char_budget=250, per_section_cap=5)
    text = [c for c in out if c.modality == Modality.TEXT]
    assert 1 <= len(text) <= 3


def test_figures_capped():
    out = assemble_context([_f(f"f{i}", "cap", 0.8 - i * 0.01) for i in range(5)], max_figures=3)
    assert len([c for c in out if c.modality == Modality.FIGURE]) == 3


def test_figures_can_be_turned_off():
    assert assemble_context([_t("c1", "A", "x", 0.9), _f("f1", "cap", 0.8)], max_figures=0) == [
        _t("c1", "A", "x", 0.9)
    ]


def test_text_capped():
    cites = [_t(f"c{i}", f"S{i}", "x", 0.9 - i * 0.01) for i in range(10)]
    assert [c.source_id for c in assemble_context(cites, max_text=3)] == ["c0", "c1", "c2"]


def test_weak_matches_are_left_out():
    cites = [_t("c1", "A", "x", 0.8), _t("c2", "A", "y", 0.5, paper="P2"), _f("f1", "cap", 0.3)]
    assert [c.source_id for c in assemble_context(cites, min_ratio=0.5)] == ["c1", "c2"]
    assert [c.source_id for c in assemble_context(cites, min_score=0.6)] == ["c1"]


def test_no_paper_is_guaranteed_a_place():
    cites = [_t(f"a{i}", f"S{i}", "x", 0.9) for i in range(4)] + [_t("b", "S", "y", 0.6, paper="P2")]
    assert {c.paper_id for c in assemble_context(cites, max_text=4)} == {"P1"}


def test_result_is_score_sorted():
    out = assemble_context([_t("c1", "A", "x", 0.3), _t("c2", "B", "y", 0.9)], per_section_cap=5)
    assert [c.score for c in out] == sorted([c.score for c in out], reverse=True)


def test_sections_covered_counts_distinct():
    cites = [_t("c1", "Methods", "x", 0.9), _t("c2", "Results", "y", 0.8), _t("c3", "Methods", "z", 0.7)]
    assert sections_covered(cites) == 2


def test_searches_take_turns_so_one_part_cannot_crowd_out_another():
    loud = [_t(f"a{i}", f"S{i}", "x", 0.9 - i * 0.01, paper="A") for i in range(6)]
    quiet = [_t(f"b{i}", f"S{i}", "x", 0.5 - i * 0.01, paper="B") for i in range(6)]
    out = assemble_context(loud, quiet, max_text=4)
    assert [c.source_id for c in out] == ["a0", "a1", "b0", "b1"]
    # The whole question, searched first, gets half; its parts share the rest.
    third = [_t(f"c{i}", f"S{i}", "x", 0.4 - i * 0.01, paper="C") for i in range(6)]
    assert [c.source_id for c in assemble_context(loud, quiet, third, max_text=4)] == ["a0", "a1", "b0", "c0"]
    # A search with little to offer leaves its room to the others.
    assert [c.source_id for c in assemble_context(loud, quiet[:1], max_text=4)] == ["a0", "a1", "a2", "b0"]
    # The same passage found twice takes one place.
    assert len(assemble_context(loud, loud)) == 6


def test_weak_matches_are_judged_within_their_own_search():
    strong, weaker = [_t("a", "A", "x", 0.9)], [_t("b", "A", "x", 0.4), _t("c", "A", "x", 0.1)]
    out = assemble_context(strong, weaker, min_ratio=0.5)
    assert [c.source_id for c in out] == ["a", "b"]
