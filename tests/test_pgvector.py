"""pgvector integration test.

CI runs it against the database in docker-compose.yml. Elsewhere it is skipped
unless CENTRALDOGMA_TEST_DB=1. To run it locally:

    docker compose up -d db
    CENTRALDOGMA_TEST_DB=1 python -m pytest tests/test_pgvector.py

Seeds a couple of rows through the real write path with the deterministic
hashing embedder, queries via PgVectorStore, and cleans up after itself.
"""

import os

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("CENTRALDOGMA_TEST_DB") != "1",
    reason="set CENTRALDOGMA_TEST_DB=1 with a running pgvector DB to run",
)


@pytest.fixture
def store_and_conn():
    import psycopg

    from api.config import get_settings
    from api.embeddings import build_embedder
    from api.status_store import upload_paper_id
    from api.store import PgVectorStore
    from ingest.chunk import Chunk
    from ingest.index import write_paper
    from ingest.pmc import ParsedPaper

    s = get_settings()
    embedder = build_embedder("hashing", s.embedding_model, s.embedding_dim)
    conn = psycopg.connect(s.database_url, autocommit=True)

    papers = ["TEST0001", upload_paper_id("test", 0)]
    for pid in papers:
        chunks = [
            Chunk(f"{pid}:c0", pid, "text", "Methods", "dose response viability assay", ord=0),
            Chunk(f"{pid}:c1", pid, "text", "Results", "response plateaued at high dose", ord=1),
            Chunk(f"{pid}:fig0", pid, "figure", None, "dose response curve",
                  figure_label="Figure 1", ord=2),
        ]
        paper = ParsedPaper(paper_id=pid, title="Test paper", sections=[], figures=[])
        write_paper(conn, paper, chunks, embedder)

    store = PgVectorStore(s.database_url, embedder)
    yield store

    conn.execute("DELETE FROM papers WHERE paper_id = ANY(%s)", (papers,))
    conn.close()


def test_text_retrieval_returns_ranked_hits(store_and_conn):
    hits = store_and_conn.search_text("dose response viability assay", 2)
    assert hits, "expected at least one text hit"
    assert hits[0].record.source_id == "TEST0001:c0"  # exact match ranks first
    assert hits[0].record.paper_title == "Test paper"
    scores = [h.score for h in hits]
    assert scores == sorted(scores, reverse=True), "hits must be score-descending"


def test_figure_retrieval_returns_figure(store_and_conn):
    figs = store_and_conn.search_figures("dose response curve", 1)
    assert figs and figs[0].record.figure_label == "Figure 1"
    assert figs[0].record.paper_title == "Test paper"


def test_search_can_be_limited_to_some_papers(store_and_conn):
    q = "dose response viability assay"
    for search in (store_and_conn.search_text, store_and_conn.search_figures):
        assert {h.record.paper_id for h in search(q, 5, ["TEST0001"])} == {"TEST0001"}
        assert search(q, 5, ["OTHER"]) == []
        assert search(q, 5, []) == []


def test_uploads_are_found_only_by_id(store_and_conn):
    from api.status_store import upload_paper_id

    upload = upload_paper_id("test", 0)
    q = "dose response viability assay"
    for search in (store_and_conn.search_text, store_and_conn.search_figures):
        assert upload not in {h.record.paper_id for h in search(q, 5)}
        assert {h.record.paper_id for h in search(q, 5, [upload])} == {upload}


def test_paper_count_leaves_out_uploads(store_and_conn):
    counted = store_and_conn.paper_count()
    everything = store_and_conn._conn.execute("SELECT count(*) FROM papers").fetchone()[0]
    assert 1 <= counted < everything


QUERY = "dose response viability assay"


@pytest.fixture
def crowded_store():
    """250 passages and figures close to QUERY in paper NEAR, and 3 far from it in FAR.

    They live in temporary tables with the real tables' columns and indexes, which
    hide the real ones on this connection and disappear when it closes.
    """
    import numpy as np

    from api.config import get_settings
    from api.embeddings import build_embedder
    from api.store import PgVectorStore

    s = get_settings()
    embedder = build_embedder("hashing", s.embedding_model, s.embedding_dim)
    store = PgVectorStore(s.database_url, embedder)
    conn = store._conn
    query = embedder.embed([QUERY])[0]
    noise = np.random.default_rng(0).normal(scale=0.01, size=(253, s.embedding_dim))
    rows = [("NEAR", f"NEAR:{i}", query + noise[i]) for i in range(250)]
    rows += [("FAR", f"FAR:{i}", noise[i] - query) for i in range(250, 253)]
    for table, columns in (("text_chunks", "paper_id, chunk_id, embedding, content"),
                           ("figures", "paper_id, figure_id, caption_embedding, caption")):
        conn.execute(f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING ALL)")
        with conn.cursor() as cur:
            cur.executemany(f"INSERT INTO {table} ({columns}) VALUES (%s, %s, %s, 'x')", rows)
    # Postgres skips the index on tables this small. A real corpus uses it.
    conn.execute("SET enable_seqscan = off")
    yield store
    conn.close()


def test_search_returns_no_more_than_asked(crowded_store):
    for search in (crowded_store.search_text, crowded_store.search_figures):
        assert len(search(QUERY, 5)) == 5
        assert len(search(QUERY, 5, ["NEAR"])) == 5


def test_search_returns_as_many_as_one_question_can_ask_for(crowded_store):
    k = 120  # top_k_text goes up to 40, times retrieval_candidate_multiplier (3)
    for search in (crowded_store.search_text, crowded_store.search_figures):
        assert len(search(QUERY, k)) == k


def test_chosen_paper_is_found_behind_closer_ones(crowded_store):
    for search in (crowded_store.search_text, crowded_store.search_figures):
        assert {h.record.source_id for h in search(QUERY, 5, ["FAR"])} == {"FAR:250", "FAR:251", "FAR:252"}
