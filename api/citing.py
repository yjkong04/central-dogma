"""Resolve the source markers a generator writes into numbered citations.

Generators see their sources labelled [S1], [S2], ... in the order they were
given, and cite them the same way. The "S" matters: papers are full of their own
bracketed reference numbers ("[12]"), and a model may copy one into its answer.
Those must never be mistaken for one of our sources, but they can also be data (a
range such as "[2, 5]"), so they are kept in round brackets rather than removed.

`number_citations` turns the raw answer into what callers get: plain [1], [2]
markers, numbered by first use, where [n] is the nth entry of the returned list.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from .schemas import Citation

_RANGE_END = r"(?:\s*[-\u2013]\s*S?\d+)?"
# One or more sources in a bracket: [S1], [S1, S3], [S1, 3], [S1 and S3], [S2-S4].
SOURCE_MARKER = re.compile(
    rf"\[\s*(S\d+{_RANGE_END}(?:(?:\s*(?:[,;&]|and\b))+\s*S?\d+{_RANGE_END})*)\s*\]", re.IGNORECASE
)
# Whole numbers in brackets that aren't ours: [12], [3, 4], [5-7].
_PLAIN_NUMBERS = re.compile(r"\[(\d+(?:\s*[-,;\u2013]\s*\d+)*)\]")
_RANGE = re.compile(r"S?(\d+)(?:\s*[-\u2013]\s*S?(\d+))?", re.IGNORECASE)
_HEADING = re.compile(r"^#{1,6}\s+", re.MULTILINE)
# Not "*P<0.05, **P<0.01, ***P<0.001", where the stars mean something.
_BOLD = re.compile(r"(?<![*\w])\*\*(?=\S)([^*\n]+)(?<=\S)\*\*(?![*\w])")


def without_markers(text: str) -> str:
    """Paper text that can't pass for one of our citations: "[S2]" becomes "(S2)".

    Papers cite their supplements this way, and an uploaded PDF could do it on
    purpose. Copied into an answer, it would point a claim at the wrong source.
    """
    return SOURCE_MARKER.sub(r"(\1)", text)


def without_markdown(answer: str) -> str:
    """The answer without heading and bold marks, which the viewer would show as typed."""
    return _BOLD.sub(r"\1", _HEADING.sub("", answer))


def cited_numbers(marker: str, count: int) -> list[int]:
    """The source numbers inside one marker. A range is cut off just past `count`."""
    numbers: list[int] = []
    for first, last in _RANGE.findall(marker):
        start, end = int(first), int(last or first)
        numbers.extend(range(start, min(end, count + 1) + 1) if end > start else [start])
    return numbers


def number_citations(answer: str, sources: Sequence[Citation]) -> tuple[str, list[Citation]]:
    """Return the answer with [n] markers, and the sources it cites in that order.

    Markers that name no real source are removed. An answer that cites nothing
    gets no sources: listing what the generator read would present as evidence
    passages that the answer never pointed to.
    """
    answer = _PLAIN_NUMBERS.sub(r"(\1)", answer)
    order: list[int] = []

    def renumber(match: re.Match[str]) -> str:
        out: list[str] = []
        for n in cited_numbers(match.group(1), len(sources)):
            if not 1 <= n <= len(sources):
                continue
            if n not in order:
                order.append(n)
            marker = f"[{order.index(n) + 1}]"
            if marker not in out:
                out.append(marker)
        return "".join(out)

    numbered = SOURCE_MARKER.sub(renumber, answer).strip()
    return numbered, [sources[n - 1] for n in order]
