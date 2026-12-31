"""Request-side upload helpers: reserve a durable cap slot, create a batch, and
hand back a presigned S3 POST (size-bounded at the edge so oversized uploads are
rejected before they cost anything). Status reads shape read_batch into the API
response. S3 access goes through _s3() so tests can fake it.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

import boto3
from botocore.config import Config

from . import status_store
from .config import get_settings

_s3_client = None


class UploadCapReached(Exception):
    pass


class UploadsDisabled(Exception):
    pass


class BatchNotFound(Exception):
    pass


def _s3():
    global _s3_client
    if _s3_client is None:
        # Without this, upload links use the global S3 address. For a new bucket outside
        # us-east-1, that can answer with a redirect at first, which can break an upload from a browser.
        regional = Config(s3={"addressing_style": "virtual"})
        _s3_client = boto3.client("s3", region_name=get_settings().aws_region, config=regional)
    return _s3_client


def upload_limits() -> dict | None:
    """Limits to show before an upload, or None where uploads can't work.

    Uploaded papers are written to Aurora, so an API serving any other store
    could accept a file but never answer from it.
    """
    s = get_settings()
    if not s.uploads_bucket or s.store_backend != "aurora":
        return None
    return {"max_pdf_mb": s.max_pdf_mb, "max_zip_mb": s.max_zip_mb,
            "max_pdfs_per_zip": s.max_pdfs_per_zip}


def create_batch(filename: str, kind: str, *, now: datetime) -> dict:
    settings = get_settings()
    if upload_limits() is None:
        raise UploadsDisabled("uploads aren't available on this server")
    day = now.strftime("%Y-%m-%d")
    ttl_epoch = int((now + timedelta(days=2)).timestamp())
    # Cap counts upload REQUESTS, not stored objects — the slot is consumed here
    # before the client is guaranteed to POST the object (a benign over-count for
    # an anonymous-demo guardrail; 3b must not assume the counter equals stored batches).
    if not status_store.reserve_upload_slot(day, settings.upload_daily_cap, ttl_epoch):
        raise UploadCapReached("daily upload limit reached — try again tomorrow")

    batch_id = uuid4().hex
    status_store.put_batch(batch_id, created_at=now.isoformat(), filename=filename)

    ext = "pdf" if kind == "pdf" else "zip"
    key = f"uploads/{batch_id}.{ext}"
    max_mb = settings.max_pdf_mb if kind == "pdf" else settings.max_zip_mb
    post = _s3().generate_presigned_post(
        Bucket=settings.uploads_bucket,
        Key=key,
        Conditions=[["content-length-range", 1, max_mb * 1_048_576]],
        ExpiresIn=settings.upload_url_ttl_s,
    )
    return {"batch_id": batch_id, "upload": {"url": post["url"], "fields": post["fields"]}}


def get_batch(batch_id: str) -> dict:
    data = status_store.read_batch(batch_id)
    if data is None:
        raise BatchNotFound(batch_id)
    batch = data["batch"]
    papers = [
        {"paper_id": p["paper_id"], "filename": p.get("filename", ""),
         "state": p.get("state", "pending"), "error": p.get("error")}
        for p in data["papers"]
    ]
    state = batch.get("state", "pending")
    total, done, failed = (int(batch.get(k, 0)) for k in ("total", "done", "failed"))
    # Workers only bump the counters, so the last paper is what finishes an upload.
    # "failed" stays reserved for an upload that was rejected as a whole.
    if state == "running" and total and done + failed >= total:
        state = "done"
    return {
        "batch_id": batch["batch_id"],
        "state": state,
        "total": total,
        "done": done,
        "failed": failed,
        "error": batch.get("error"),
        "papers": papers,
    }
