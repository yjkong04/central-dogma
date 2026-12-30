"""Request/response models shared across the API.

These define the contract the frontend and eval harness code against, so they
are intentionally stable even while the retrieval and generation internals
change milestone to milestone.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Modality(str, Enum):
    TEXT = "text"
    FIGURE = "figure"


class Citation(BaseModel):
    """A pointer back to the exact source a claim came from.

    Every claim in an answer must carry at least one of these. A text citation
    resolves to a chunk within a section; a figure citation resolves to a
    specific figure by id. The frontend uses these to highlight the source.
    """

    modality: Modality
    paper_id: str = Field(..., description="Corpus id of the source paper, e.g. a PMC id")
    paper_title: str | None = Field(None, description="Title of the source paper, when known")
    source_id: str = Field(..., description="Chunk id (text) or figure id (figure)")
    section: str | None = Field(None, description="Section the passage/figure lives in")
    figure_label: str | None = Field(None, description="Human label, e.g. 'Figure 3'")
    image_uri: str | None = Field(None, description="URL of the figure image, for figure citations")
    snippet: str = Field(..., description="The retrieved text, or the figure caption")
    score: float = Field(..., description="Retrieval relevance score for this source")


class Previous(BaseModel):
    """The question before this one, so that a follow-up can refer to it."""

    question: str = Field(..., description="That question, as `question` in its response")
    answer: str = Field("", description="Its answer; empty when it was refused")
    paper_ids: list[str] = Field(default_factory=list, max_length=60, description="Papers its answer cited")


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, description="Natural-language question over the corpus")
    top_k_text: int = Field(24, ge=0, le=40, description="Most passages to answer from")
    top_k_figures: int = Field(2, ge=0, le=10, description="Most figures to answer from")
    paper_id: str | None = Field(default=None, description="Restrict retrieval to one paper (optional)")
    previous: Previous | None = Field(None, description="Set when this may be a follow-up")


class AskResponse(BaseModel):
    # Cites its sources as [1], [2], ...: [n] is the nth entry of `citations`,
    # which is empty when the answer cites nothing.
    answer: str
    citations: list[Citation]
    # "answered" = grounded answer produced; "refused" = corpus didn't support one.
    status: Literal["answered", "refused"]
    # Which store backed this response, so callers know if it's the demo or real corpus.
    backend: str
    # Retrieval-strength proxy (top citation score); None when refused.
    confidence: float | None = None
    # Distinct sections the answer draws on — a multi-hop coverage signal.
    sections_covered: int = 0
    # The question that was answered. A follow-up is written out in full here, so readers
    # can see how it was understood. None where the generator can't read follow-ups.
    question: str | None = None
    # How many papers were searched; None for a question about one paper, or if unknown.
    papers_searched: int | None = None


class UploadLimits(BaseModel):
    max_pdf_mb: int
    max_zip_mb: int
    max_pdfs_per_zip: int


class HealthResponse(BaseModel):
    status: str
    backend: str
    generator: str
    uploads: UploadLimits | None = Field(None, description="None where uploads aren't available")


class UploadRequest(BaseModel):
    filename: str
    kind: Literal["zip", "pdf"] = "zip"


class PresignedPost(BaseModel):
    url: str
    fields: dict[str, str]


class UploadResponse(BaseModel):
    batch_id: str
    upload: PresignedPost


class PaperState(BaseModel):
    paper_id: str
    filename: str
    state: str
    error: str | None = None


class BatchStatusResponse(BaseModel):
    batch_id: str
    state: str
    total: int
    done: int
    failed: int
    error: str | None = None  # why the whole upload was rejected, if it was
    papers: list[PaperState]
