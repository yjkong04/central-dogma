"""Pure, store-agnostic scoring functions.

Everything here takes plain ids / strings / citations and returns a number, so
each metric is unit-testable in isolation and reused unchanged across the demo
backend, the pgvector corpus, and every VLM in the comparison sweep.

A metric returns ``None`` when it is undefined for a case (e.g. recall with no
gold ids, precision with nothing cited). Aggregation skips ``None`` rather than
counting it as zero, so an undefined case never silently drags a mean down.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from api.citing import SOURCE_MARKER, cited_numbers
from api.schemas import Citation

# --- retrieval -------------------------------------------------------------


def recall_at_k(retrieved_ids: Sequence[str], gold_ids: Collection[str], k: int) -> float | None:
    """Fraction of gold sources present in the top-k retrieved ids.

    None when there are no gold ids (recall is undefined for an unanswerable
    case).
    """
    gold = set(gold_ids)
    if not gold:
        return None
    topk = set(retrieved_ids[:k])
    return len(gold & topk) / len(gold)


def reciprocal_rank(retrieved_ids: Sequence[str], gold_ids: Collection[str]) -> float:
    """1 / rank of the first retrieved gold source (0.0 if none retrieved)."""
    gold = set(gold_ids)
    for rank, sid in enumerate(retrieved_ids, start=1):
        if sid in gold:
            return 1.0 / rank
    return 0.0


# --- citation grounding ----------------------------------------------------


def citation_precision(cited_ids: Collection[str], gold_ids: Collection[str]) -> float | None:
    """Of the sources the answer cited, the fraction that are gold.

    None when nothing was cited (precision is undefined with an empty set).
    """
    cited = list(cited_ids)
    if not cited:
        return None
    gold = set(gold_ids)
    return sum(1 for c in cited if c in gold) / len(cited)


def citation_recall(cited_ids: Collection[str], gold_ids: Collection[str]) -> float | None:
    """Of the gold sources, the fraction the answer cited.

    None when there are no gold ids.
    """
    gold = set(gold_ids)
    if not gold:
        return None
    return len(gold & set(cited_ids)) / len(gold)


def groundedness(raw_answer: str, sources: Sequence[Citation]) -> float | None:
    """Fraction of the generator's citations that name a source it was given.

    Takes the answer as the generator wrote it ([S1], [S2], ...): by the time it
    reaches a caller, markers that name no source have been removed. None when
    the answer cites nothing (undefined).
    """
    numbers = [
        n for m in SOURCE_MARKER.findall(raw_answer) for n in cited_numbers(m, len(sources))
    ]
    if not numbers:
        return None
    return sum(1 for n in numbers if 1 <= n <= len(sources)) / len(numbers)


def paper_coverage(sources: Iterable[Citation], gold_ids: Collection[str]) -> float | None:
    """Fraction of the gold sources' papers that `sources` draws on.

    Source ids are "<paper id>:<chunk>". None when there are no gold ids.
    """
    gold = {sid.rsplit(":", 1)[0] for sid in gold_ids}
    if not gold:
        return None
    return len(gold & {c.paper_id for c in sources}) / len(gold)


# --- refusal ---------------------------------------------------------------


@dataclass
class RefusalTally:
    """Confusion counts for the answer/refuse decision, over a set of cases.

    Feed it (answerable, status) pairs; read precision/recall/accuracy off it.
    """

    answered_when_answerable: int = 0  # correct answer
    refused_when_answerable: int = 0  # over-refusal (missed a real answer)
    refused_when_unanswerable: int = 0  # correct refusal
    answered_when_unanswerable: int = 0  # hallucination risk

    def add(self, *, answerable: bool, status: str) -> None:
        answered = status == "answered"
        if answerable and answered:
            self.answered_when_answerable += 1
        elif answerable and not answered:
            self.refused_when_answerable += 1
        elif not answerable and not answered:
            self.refused_when_unanswerable += 1
        else:
            self.answered_when_unanswerable += 1

    @property
    def total(self) -> int:
        return (
            self.answered_when_answerable
            + self.refused_when_answerable
            + self.refused_when_unanswerable
            + self.answered_when_unanswerable
        )

    @property
    def answer_accuracy(self) -> float | None:
        """Fraction of cases where the answer/refuse decision was correct."""
        if self.total == 0:
            return None
        correct = self.answered_when_answerable + self.refused_when_unanswerable
        return correct / self.total

    @property
    def refusal_recall(self) -> float | None:
        """Of the unanswerable cases, the fraction correctly refused."""
        unanswerable = self.refused_when_unanswerable + self.answered_when_unanswerable
        if unanswerable == 0:
            return None
        return self.refused_when_unanswerable / unanswerable

    @property
    def refusal_precision(self) -> float | None:
        """Of the cases refused, the fraction that were truly unanswerable."""
        refused = self.refused_when_unanswerable + self.refused_when_answerable
        if refused == 0:
            return None
        return self.refused_when_unanswerable / refused


def mean(values: Iterable[float | None]) -> float | None:
    """Mean over the defined (non-None) values; None if none are defined."""
    defined = [v for v in values if v is not None]
    if not defined:
        return None
    return sum(defined) / len(defined)
