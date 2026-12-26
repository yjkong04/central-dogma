# worker/handler.py
"""SQS-triggered ingestion worker: one PDF message -> parsed, embedded, crops
stored, upserted to Aurora, status flipped.

Every model/AWS dependency is reached through a module-level factory or a
module-level name so the orchestration is unit-testable offline. A terminal
failure marks the paper failed and re-raises so SQS retries -> DLQ.
"""

from __future__ import annotations

import json
import signal
from contextlib import contextmanager

import boto3

from api import status_store
from api.config import get_settings
from api.embeddings import build_embedder
from api.store_aurora import AuroraVectorStore
from ingest.chunk import chunk_paper
from ingest.crops import ensure_fig_ids, store_crops
from ingest.pdf import parse_pdf
from ingest.pdf.layout import YoloLayoutDetector
from ingest.pdf.types import PdfIngestError
from ingest.pipeline_records import build_records

# Kept back from Lambda's limit, to record the failure before the process is killed.
DEADLINE_MARGIN_S = 20

_s3_client = None
_layout = None
_embedder = None
_store = None


def _s3():
    global _s3_client
    if _s3_client is None:
        _s3_client = boto3.client("s3", region_name=get_settings().aws_region)
    return _s3_client


def _layout_detector():
    global _layout
    if _layout is None:
        _layout = YoloLayoutDetector(get_settings().layout_checkpoint_path)
    return _layout


def _get_embedder():
    global _embedder
    if _embedder is None:
        s = get_settings()
        _embedder = build_embedder(s.embedder, s.bedrock_embedding_model, s.embedding_dim)
    return _embedder


def _get_store():
    global _store
    if _store is None:
        s = get_settings()
        _store = AuroraVectorStore(s.aurora_cluster_arn, s.aurora_secret_arn,
                                   s.aurora_database, _get_embedder(),
                                   dim=s.embedding_dim, region=s.aws_region)
    return _store


class OutOfTime(BaseException):
    """Not an Exception, so the parser's per-page handlers can't swallow it."""


@contextmanager
def _deadline(context):
    """Raise OutOfTime shortly before Lambda would kill the process, which would
    leave the paper pending forever."""
    if context is None:
        yield
        return

    def stop(signum, frame):
        raise OutOfTime

    previous = signal.signal(signal.SIGALRM, stop)
    seconds = context.get_remaining_time_in_millis() / 1000 - DEADLINE_MARGIN_S
    signal.setitimer(signal.ITIMER_REAL, max(seconds, 0.001))
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _public_error(exc: BaseException) -> str:
    if isinstance(exc, OutOfTime):
        return "this paper took too long to read; long scans are the usual cause"
    # /batches is public, and AWS errors name accounts and resources. The full
    # error still reaches the logs, since _ingest_one re-raises.
    return str(exc) if isinstance(exc, PdfIngestError) else "the paper could not be processed"


def _ingest_one(msg: dict, context=None) -> None:
    s = get_settings()
    batch_id, status_id = msg["batch_id"], msg["paper_id"]
    try:
        with _deadline(context):
            obj = _s3().get_object(Bucket=s.uploads_bucket, Key=msg["paper_key"])
            with open("/tmp/paper.pdf", "wb") as fh:
                fh.write(obj["Body"].read())
            paper = parse_pdf("/tmp/paper.pdf", layout=_layout_detector())
            # Store the paper under its upload id, not its content hash: that is the
            # id the uploader sees in /batches and asks about, and two people
            # uploading the same PDF don't overwrite each other.
            paper.paper_id = status_id
            ensure_fig_ids(paper)
            chunks = chunk_paper(paper)
            embeddings = _get_embedder().embed([c.content for c in chunks])
            crop_urls = store_crops(paper.paper_id, paper.figures, _s3(),
                                    s.figures_bucket, s.figures_base_url)
            text_records, figure_records = build_records(paper, chunks, embeddings, crop_urls)
            _get_store().upsert_paper(paper.paper_id, text_records, figure_records,
                                      title=paper.title or msg.get("filename"))
        if status_store.mark_paper(batch_id, status_id, "done"):
            status_store.bump_counters(batch_id, done=1)
    except (Exception, OutOfTime) as exc:
        if status_store.mark_paper(batch_id, status_id, "failed", error=_public_error(exc)):
            status_store.bump_counters(batch_id, failed=1)
        if isinstance(exc, OutOfTime):  # Lambda's runtime expects an Exception
            raise TimeoutError("ran out of time") from exc
        raise


def handler(event, context) -> None:
    for record in event.get("Records", []):
        _ingest_one(json.loads(record["body"]), context)
