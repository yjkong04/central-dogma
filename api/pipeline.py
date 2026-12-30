"""Turn a question into a grounded, cited answer.

A follow-up is first written out as a full question. Then:

Hybrid retrieval over every paper, for the question and each of its parts -> one
shared context of the most relevant passages and figures -> generation, with at most
one more search for a missing part -> numbered citations. Refusal is enforced in
three places, so the system never answers on nothing: empty retrieval, best
score below the relevance gate, or a generator that can't ground an answer.
"""

from __future__ import annotations

import logging

from .citing import number_citations, without_markdown
from .config import get_settings
from .context import assemble_context, sections_covered
from .generation import Generator, GeneratorBusy
from .planning import read_searches, without_searches
from .schemas import AskRequest, AskResponse, Citation
from .store import ScoredRecord, Store

logger = logging.getLogger("centraldogma.pipeline")

_REFUSAL = (
    "I couldn't find anything in the corpus that supports an answer to that "
    "question, so I won't guess."
)


def _to_citation(scored: ScoredRecord) -> Citation:
    r = scored.record
    return Citation(
        modality=r.modality,
        paper_id=r.paper_id,
        paper_title=r.paper_title,
        source_id=r.source_id,
        section=r.section,
        figure_label=r.figure_label,
        image_uri=r.image_uri,
        snippet=r.text,
        score=round(scored.score, 4),
    )


def _papers_searched(req: AskRequest, store: Store) -> int | None:
    """For display only, so a failure must not lose the answer."""
    if req.paper_id:
        return None
    try:
        return store.paper_count()
    except Exception:
        logger.warning("could not count the papers", exc_info=True)
        return None


def _search(
    query: str, req: AskRequest, store: Store, paper_ids: list[str] | None = None
) -> list[Citation]:
    """Search every paper, or only `paper_ids`. The paper the reader chose always wins."""
    # Retrieve a larger pool than we'll keep, so the assembler has a choice.
    mult = get_settings().retrieval_candidate_multiplier
    if req.paper_id:
        paper_ids = [req.paper_id]
    text_hits = store.search_text(query, req.top_k_text * mult, paper_ids)
    figure_hits = store.search_figures(query, req.top_k_figures * mult, paper_ids)
    return [_to_citation(s) for s in (*text_hits, *figure_hits)]


def _context(searches: list[list[Citation]], req: AskRequest) -> list[Citation]:
    settings = get_settings()
    return assemble_context(
        *searches,
        char_budget=settings.context_char_budget,
        per_section_cap=settings.per_section_cap,
        max_text=req.top_k_text,
        max_figures=req.top_k_figures,
        min_score=settings.min_relevance_score,
        min_ratio=settings.min_relevance_ratio,
    )


def _follow_up(req: AskRequest, generator: Generator) -> str | None:
    """The question in full if it is a follow-up. If that fails, it is taken as it stands."""
    if req.previous is None or not hasattr(generator, "follow_up"):
        return None
    try:
        return generator.follow_up(req.question, req.previous)
    except GeneratorBusy:
        raise  # the answer would fail too, so say why now
    except Exception:
        logger.warning("could not read the follow-up; taking it as it stands", exc_info=True)
        return None


def _parts(question: str, generator: Generator) -> list[str]:
    """The question's parts. Splitting is a bonus, so a failure must not lose the answer."""
    try:
        return generator.split(question)
    except GeneratorBusy:
        raise  # the answer would fail too, so say why now
    except Exception:
        logger.warning("could not split the question; searching it whole", exc_info=True)
        return []


def _answer_again(
    req: AskRequest,
    store: Store,
    generator: Generator,
    queries: list[str],
    searches: list[list[Citation]],
    context: list[Citation],
) -> tuple[str, list[Citation]] | None:
    """Look once more, for what the first answer lacks, and answer from what that finds.

    The context keeps its size: the new searches share it with the first ones. None if
    they find nothing new, or if anything fails, because the first answer is good enough
    to keep.
    """
    try:
        wider = _context(searches + [_search(q, req, store) for q in queries], req)
        if {c.source_id for c in wider} <= {c.source_id for c in context}:
            return None
        reply = without_searches(generator.generate(req.question, wider))
        return (reply, wider) if reply else None
    except Exception:
        logger.warning("could not search again; keeping the first answer", exc_info=True)
        return None


def answer_question(req: AskRequest, store: Store, generator: Generator) -> AskResponse:
    settings = get_settings()
    follow_up = _follow_up(req, generator)
    if follow_up:
        req = req.model_copy(update={"question": follow_up})
    about = {
        "backend": store.name,
        "question": req.question if hasattr(generator, "follow_up") else None,
        "papers_searched": _papers_searched(req, store),
    }
    refused = AskResponse(answer=_REFUSAL, citations=[], status="refused", **about)
    plans = settings.search_by_parts and hasattr(generator, "split")

    # The whole question is always searched, then each of its parts.
    queries = [req.question, *(_parts(req.question, generator) if plans else [])]
    searches = [_search(q, req, store) for q in queries]
    if follow_up and req.previous.paper_ids and not req.paper_id:
        # The papers behind the previous answer get a look of their own.
        searches.append(_search(follow_up, req, store, req.previous.paper_ids))

    # Relevance gate: don't answer on nothing, or on weak matches.
    best = max((c.score for found in searches for c in found), default=None)
    if best is None or best < settings.min_relevance_score:
        return refused

    context = _context(searches, req)
    if plans:
        reply = generator.generate(req.question, context, may_search=True)
        wanted = read_searches(reply)
        reply = without_searches(reply)
        if wanted and (again := _answer_again(req, store, generator, wanted, searches, context)):
            reply, context = again
            best = max(best, *(c.score for c in context))
    else:
        reply = generator.generate(req.question, context)

    # Only the sources the answer cites are returned: the rest were read, but
    # listing them would suggest that the answer rests on them. An answer that cites
    # nothing comes back with no sources, and the viewer says so.
    answer, cited = number_citations(without_markdown(reply), context)
    if not answer.strip():
        return refused

    return AskResponse(
        answer=answer,
        citations=cited,
        status="answered",
        confidence=round(best, 4),
        sections_covered=sections_covered(cited),
        **about,
    )
