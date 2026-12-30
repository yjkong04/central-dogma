"""Fetch what the free deployment needs: the search model and the 18 demo papers.

Runs while the site is being built (vercel.json) and needs no accounts or keys:

    python -m scripts.build_free_demo

The papers come from PubMed Central's public S3 bucket, one fixed version of each, and
aren't committed: several have licences that don't allow changed copies.
"""

from __future__ import annotations

import hashlib
import re
import urllib.parse
import urllib.request
from pathlib import Path

from api.config import get_settings
from api.embeddings import OnnxEmbedder
from ingest.pmc import ParsedPaper, parse_article
from scripts.build_demo_corpus import PMCIDS, build

_PAPERS = "https://pmc-oa-opendata.s3.amazonaws.com"
_MODEL = "https://huggingface.co/Xenova/bge-small-en-v1.5/resolve/ea104dacec62c0de699686887e3f920caeb4f3e3"
# The 8-bit export: full precision (133 MB) doesn't fit in the function. Over the 18 papers
# it finds the same share of the passages in evaluation/datasets/mixed_papers_eval.jsonl.
_MODEL_FILES = {
    "model.onnx": ("onnx/model_quantized.onnx", "6c9c6101a956d62dfb5e7190c538226c0c5bb9cb27b651234b6df063ee7dbfe4"),
    "tokenizer.json": ("tokenizer.json", "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"),
}

# Not the AWS demo's file: that one is embedded with another model. api/vercel.py reads this.
_CORPUS = "api/data/free_corpus.json"


def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as resp:
        return resp.read()


def fetch_model(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, (path, sha256) in _MODEL_FILES.items():
        target = folder / name
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == sha256:
            continue
        data = _get(f"{_MODEL}/{path}")
        if hashlib.sha256(data).hexdigest() != sha256:
            raise SystemExit(f"{name} is not the file that was tested")
        target.write_bytes(data)


def load_from_s3(pmcid: str) -> ParsedPaper:
    """Version 1 of a paper, its figures linked to the images next to it in the bucket."""
    folder = f"{pmcid}.1"
    paper = parse_article(_get(f"{_PAPERS}/{folder}/{folder}.xml"), pmcid)
    listing = _get(f"{_PAPERS}/?list-type=2&prefix={folder}/").decode()
    images = {
        Path(key).stem: key
        for key in re.findall(r"<Key>([^<]+)</Key>", listing)
        if key.lower().endswith((".webp", ".jpg", ".jpeg", ".png", ".gif"))
    }
    for figure in paper.figures:
        name = figure.graphic_href or ""
        key = images.get(Path(name).stem) or images.get(name)
        if key:
            figure.image_uri = f"{_PAPERS}/{urllib.parse.quote(key)}"
    return paper


def main() -> None:
    model_dir = get_settings().onnx_model_dir
    fetch_model(Path(model_dir))
    build(PMCIDS, OnnxEmbedder(model_dir), _CORPUS, load_from_s3)


if __name__ == "__main__":
    main()
