"""Entrypoint for the free deployment on Vercel (deploy/vercel.md).

Vercel sends /api/* here with the prefix still on, so the API is mounted under it.
"""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

# What this deployment runs, unless the project's settings say otherwise. These are read
# when the API is imported, so they come first.
os.environ.setdefault("CENTRALDOGMA_STORE_BACKEND", "file")
os.environ.setdefault("CENTRALDOGMA_DEMO_CORPUS_PATH", "api/data/free_corpus.json")
os.environ.setdefault("CENTRALDOGMA_EMBEDDER", "onnx")
os.environ.setdefault("CENTRALDOGMA_GENERATOR", "gemini")

from .config import get_settings  # noqa: E402
from .main import app as api  # noqa: E402

# Google's terms allow only paid use of Gemini for people in the EEA, the UK and
# Switzerland (https://ai.google.dev/gemini-api/terms). The second line holds EU
# territories that have country codes of their own.
_NO_FREE_GEMINI = frozenset(
    "AT BE BG CH CY CZ DE DK EE ES FI FR GB GR HR HU IE IS IT LI LT LU LV MT NL NO PL PT RO SE SI SK "
    "AX GF GP MF MQ RE YT".split()
)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def _only_where_allowed(request: Request, call_next):
    if request.url.path == "/api/ask" and get_settings().generator == "gemini":
        # Vercel sets this header itself, so a visitor can't choose it.
        country = request.headers.get("x-vercel-ip-country", "").upper()
        if country in _NO_FREE_GEMINI or (not country and os.getenv("VERCEL")):
            return JSONResponse(status_code=451, content={
                "detail": "Answers aren't available in your country: the free AI service this site "
                          "uses doesn't cover the EEA, the UK or Switzerland."})
    return await call_next(request)


app.mount("/api", api)
