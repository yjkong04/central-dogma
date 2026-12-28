"""Citation numbering tests. Pure/offline."""

import pytest

from api.citing import number_citations, without_markdown
from api.schemas import Citation, Modality

SOURCES = [
    Citation(modality=Modality.TEXT, paper_id=f"P{i}", source_id=f"P{i}:c0", section="Results", snippet="x", score=1.0)
    for i in range(1, 6)
]


def _numbered(answer):
    text, cited = number_citations(answer, SOURCES)
    return text, [c.paper_id for c in cited]


def test_numbers_by_first_use_and_keeps_only_cited_sources():
    assert _numbered("A [S4]. B [S2]. C [S4].") == ("A [1]. B [2]. C [1].", ["P4", "P2"])


@pytest.mark.parametrize("marker", ["[S1][S3]", "[S1, S3]", "[s1; s3]", "[ S1,S3 ]", "[S1, 3]", "[S1 and S3]", "[S1 & S3]", "[S1, and S3]"])
def test_accepts_the_ways_a_model_groups_sources(marker):
    assert _numbered(f"A {marker}.") == ("A [1][2].", ["P1", "P3"])


@pytest.mark.parametrize("marker", ["[S2-S4]", "[S2-4]", "[S2\u2013S4]"])
def test_expands_ranges(marker):
    assert _numbered(f"A {marker}.") == ("A [1][2][3].", ["P2", "P3", "P4"])


def test_drops_markers_that_name_no_source():
    assert _numbered("A [S1][S9]. B [S0].") == ("A [1]. B .", ["P1"])
    assert _numbered("A [S4-S999999999].") == ("A [1][2].", ["P4", "P5"])


def test_other_bracketed_numbers_are_kept_but_are_not_citations():
    assert _numbered("Shown before [1], with a range of [2, 5] days [S2].") == (
        "Shown before (1), with a range of (2, 5) days [1].", ["P2"]
    )


@pytest.mark.parametrize("answer", ["Plain prose.", "Written as (S1).", "Seen before (12)."])
def test_answer_that_cites_nothing_lists_no_sources(answer):
    assert _numbered(answer) == (answer, [])


def test_headings_and_bold_marks_are_removed():
    assert without_markdown("# Effects\n\n**Dose:** rises [S1]\n- **IL-1** too\n## More") == (
        "Effects\n\nDose: rises [S1]\n- IL-1 too\nMore"
    )


@pytest.mark.parametrize("text", ["*P<0.05, **P<0.01, ***P<0.001", "**P<0.01; **P<0.05", "2 ** 3 ** 4", "C# and #3"])
def test_other_stars_and_hashes_are_kept(text):
    assert without_markdown(text) == text
