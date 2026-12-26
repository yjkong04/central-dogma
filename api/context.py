"""Assemble retrieved citations into the context the generator sees.

The whole collection is one shared context: relevance to the question decides
what goes in, whichever papers it comes from. No paper is guaranteed a place, so
a question that one paper answers is answered from that paper. The assembler:

1. leaves out weak matches, judged against the best one,
2. dedupes by source,
3. caps chunks per section so one long section can't fill the context,
4. keeps the strongest chunks that fit the passage limit and character budget,
5. keeps a few top figures (the multimodal signal).

When a question was searched in parts, the search for the whole question fills half
the space and the parts take turns at the rest, so that one part can't crowd out the
others. That shares the space between parts of the question, not between papers.

It operates on a larger candidate pool than the final context so there is
something to choose from. Citations are returned in score order.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import zip_longest

from .schemas import Citation, Modality


def _merged(*ranked: list[Citation]) -> list[Citation]:
    return [c for turn in zip_longest(*ranked) for c in turn if c is not None]


def _by_turns(searches: Sequence[list[Citation]], modality: Modality) -> list[Citation]:
    """Every other place goes to the first search; the rest take turns at the others."""
    ranked = [
        sorted((c for c in s if c.modality == modality), key=lambda c: c.score, reverse=True)
        for s in searches
    ]
    return _merged(*ranked[:1], _merged(*ranked[1:]))


def assemble_context(
    *searches: list[Citation],
    char_budget: int = 30000,
    per_section_cap: int = 8,
    max_text: int = 24,
    max_figures: int = 3,
    min_score: float = 0.0,
    min_ratio: float = 0.0,
) -> list[Citation]:
    """Build the context from one or more searches, the whole question's first."""
    strong: list[list[Citation]] = []
    for found in searches:
        best = max((c.score for c in found), default=0.0)
        bar = max(min_score, best * min_ratio)
        strong.append([c for c in found if c.score >= bar])
    text = _by_turns(strong, Modality.TEXT)
    figures = _by_turns(strong, Modality.FIGURE)

    chosen_text: list[Citation] = []
    seen_ids: set[str] = set()
    per_section: dict[tuple[str, str | None], int] = {}
    used = 0
    for c in text:
        if len(chosen_text) >= max_text:
            break
        if c.source_id in seen_ids:  # dedupe exact chunks
            continue
        key = (c.paper_id, c.section)
        if per_section.get(key, 0) >= per_section_cap:  # section diversity
            continue
        if chosen_text and used + len(c.snippet) > char_budget:  # budget (keep >=1)
            break
        seen_ids.add(c.source_id)
        per_section[key] = per_section.get(key, 0) + 1
        used += len(c.snippet)
        chosen_text.append(c)

    chosen_figs: list[Citation] = []
    seen_figs: set[str] = set()
    for c in figures:
        if len(chosen_figs) >= max_figures:
            break
        if c.source_id in seen_figs:
            continue
        seen_figs.add(c.source_id)
        chosen_figs.append(c)

    combined = chosen_text + chosen_figs
    combined.sort(key=lambda c: c.score, reverse=True)
    return combined


def sections_covered(citations: list[Citation]) -> int:
    """Number of distinct (paper, section) text sources — a multi-hop coverage proxy."""
    return len({(c.paper_id, c.section) for c in citations if c.modality == Modality.TEXT})
