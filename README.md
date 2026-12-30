# Central Dogma: Multimodal RAG over Scientific Papers (Text + Figures)

[![CI](https://github.com/yjkong04/central-dogma/actions/workflows/ci.yml/badge.svg)](https://github.com/yjkong04/central-dogma/actions/workflows/ci.yml)
[![frontend CI](https://github.com/yjkong04/central-dogma/actions/workflows/frontend-ci.yml/badge.svg)](https://github.com/yjkong04/central-dogma/actions/workflows/frontend-ci.yml)
[![repo](https://img.shields.io/badge/github-yjkong04%2Fcentral--dogma-blue)](https://github.com/yjkong04/central-dogma)

## Live demo

**[Try it live](https://d3kt4p4m7xhc46.cloudfront.net)** — ask a question over ~20 real PubMed Central papers and watch each claim highlight the passage or figure it came from. Runs entirely on AWS (Lambda + Bedrock, static frontend on S3/CloudFront); the first request may take a second or two (cold start).

![Central Dogma live demo showing a cited m6A biology answer and sources](docs/live-demo.png)

**A multimodal retrieval-augmented generation system that answers questions over scientific papers by reasoning across both text and figures — grounding every claim in a cited passage or figure. Combines vision-language reasoning (a local Qwen2.5-VL model, behind a swappable generator interface), hybrid dense retrieval over two modalities, multi-hop context assembly, and citation-level hallucination evaluation.**

**Keywords:** multimodal RAG · vision-language models · hybrid retrieval · pgvector · retrieval evaluation · hallucination benchmarking · FastAPI · Next.js

Ask *"What does Figure 3 show about the relationship between drug dose and tumor volume?"* and get a grounded, cited answer that pulls from the figure, its caption, and the surrounding methods and results — not a hallucination.

---

## The one-pager

### Problem
Text-only RAG is table stakes. But scientific knowledge lives as much in figures, plots, and diagrams as in prose — and the two are inseparable: a result in Figure 3 only makes sense next to the method in Section 2. Standard RAG throws the figures away and answers from text alone, so it either can't answer figure questions or makes something up. Answering them well means retrieving across *two modalities* and assembling context that spans both.

### User
- **Primary:** a researcher, grad student, or analyst doing a literature review who needs to interrogate a corpus of papers fast and trust the answer enough to cite it.
- **Corpus:** the [PubMed Central Open Access subset](https://www.ncbi.nlm.nih.gov/pmc/tools/openftlist/) — life-sciences papers with figures, clean licensing, real biomedical content.
- **Trust requirement:** every claim in an answer links back to a specific passage or figure. No citation, no claim.

### What "done" looks like (v1)
1. Ingest ~200 open-access papers: text chunked, figures extracted with captions, both embedded and stored.
2. A question hits **hybrid retrieval** over text chunks *and* figure records, and the top-k from both modalities are assembled into one context window.
3. A vision-language model (local Qwen2.5-VL, swappable for another `Generator`) generates an answer that **cites specific figures and passages** and refuses when the corpus doesn't support an answer.
4. A **document viewer** frontend renders the source paper with the cited passages and figures highlighted.
5. A **hallucination benchmark**: a held-out question set with known answers, scored for groundedness, citation accuracy, and refusal-when-unsupported.

### Explicitly out of scope for v1
Multi-paper synthesis across the whole corpus, PDF layout parsing beyond what the tooling gives us, user accounts, and fine-tuning any model. Retrieval + grounded generation + citation is the whole job for v1.

### What I'd need to learn
- **Vision-language model integration** — passing figures (not just captions) to a VLM and getting grounded, structured output back.
- **Multi-vector / hybrid retrieval** — combining dense text embeddings with figure/caption embeddings and fusing the rankings sensibly.
- **Context assembly across modalities** — packing text + image context into a budget so the answer can span sections (multi-hop).
- **Retrieval + hallucination evaluation** — building a benchmark that actually measures grounding, not just "looks plausible."
- **pgvector at a real (small) scale** — indexing, distance operators, and query performance.

---

## Architecture (v1)

```
                 ┌──────────────────────────────────────────┐
   PMC OA  ──►   │  Ingestion:  text chunks + figures        │
   papers        │  (caption, image bytes) → embeddings      │
                 └───────────────┬──────────────────────────┘
                                 ▼
                        ┌─────────────────┐
                        │  pgvector store │  text_chunks · figures
                        └────────┬────────┘
                                 ▼
   question ─►  Hybrid retrieval (text k + figures k)  ─►  Context assembly
                                 │                              │
                                 ▼                              ▼
                     VLM (local Qwen2.5-VL) generates grounded, cited answer
                                 │
                                 ▼
                Next.js viewer: paper with highlighted citations
```

## Stack
- **Backend:** Python, FastAPI
- **Vector store:** Postgres + pgvector
- **VLM:** local Qwen2.5-VL (vision) for figure reasoning and answer generation, behind a swappable generator interface (with a deterministic extractive baseline); local embeddings for retrieval
- **Frontend:** Next.js + TypeScript viewer — the grounded answer with inline citations and an evidence panel of source cards, with click-to-highlight (see [Web viewer](#web-viewer-nextjs))

## Status
Weeks 1–6 done: the API runs on a built-in demo store with zero setup, **and** on a real corpus — PubMed Central Open Access papers ingested into pgvector, answered by dense (HNSW cosine) retrieval, multi-hop context assembly, and a local vision-language model, with citations to real passages and figures. An evaluation harness scores retrieval, groundedness, and refusal, and drives a comparison across candidate local VLMs. A **Next.js viewer** renders the grounded answer with inline citations and an evidence panel, so clicking a claim highlights the passage or figure it came from. A fully-managed **live demo on AWS** (Bedrock generation/embeddings, Lambda API, static frontend on S3/CloudFront) is ready to deploy — see [Live demo](#live-demo) above.

**"Analyze any paper" build (in progress):** a self-hosted CV/ML pipeline (`ingest.pdf`, sub-project 1) turns an arbitrary PDF into the same indexed shape as the PMC path — see [Ingest any PDF](#ingest-any-pdf-experimental). The async side (sub-projects 3a/3b-i) adds a durable, rate-limited upload API and an S3-triggered dispatcher that fans a `.zip` of PDFs onto SQS per-paper, and a container worker (3b-ii) that parses, embeds and stores each one. The viewer has an upload screen, and a question can be limited to an uploaded paper — see [Async PDF upload](#async-pdf-upload-experimental). This path is tested against simulated AWS services and has not been deployed yet.

## Quickstart

```bash
# 1. Install deps
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Run the API (works with the built-in demo store, no DB required)
uvicorn api.main:app --reload

# 3. Try it
curl -s localhost:8000/health
curl -s -X POST localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question": "What does the figure show about dose and response?"}' | python3 -m json.tool
```

### One context across papers

A question searches every paper at once. The most relevant passages (up to 24) and
figures (up to 2) go to the model as one shared context, whichever papers they come
from, each labelled with a source number and its paper's title. The model is told not
to assume the papers are comparable, and to say when a conclusion that connects them
is its own inference. In the response, `[n]` in `answer` is the nth entry of
`citations`, which lists only the sources the answer cites (none, if it cites none).

With the Claude or Gemini generator (`bedrock`, `gemini`), a question that asks about several things is also
searched part by part, so that one part can't crowd out the others. If its answer
has to say that something isn't covered, the model may ask for one more search and then answer
again. That second answer roughly doubles the cost of the question. `CENTRALDOGMA_SEARCH_BY_PARTS=false` turns both off.

Both can also read follow-ups. Send the question before as `previous`
(`{"question": ..., "answer": ..., "paper_ids": [...]}`, where `question` is the one in its
response and `paper_ids` are the papers it cited), and "Does that hold in mice?" is
written out as a full question, then searched in every paper and again in the earlier
ones. The response's `question` shows how it was read. The earlier answer is never used as
a source. `papers_searched` is the number of papers looked through.

### Web viewer (Next.js)

A local viewer renders the cited answer with an evidence panel of source cards;
clicking a claim highlights the passage or figure it came from (and vice-versa).
It calls the API directly at `NEXT_PUBLIC_API_URL`; the API allows cross-origin
requests by default.

```bash
# Terminal 1 — backend (demo store, zero DB):
uvicorn api.main:app --reload
# Terminal 2 — frontend:
cd frontend && npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev   # http://localhost:3000
```

<!-- Demo GIF to be added: docs/viewer-demo.gif -->

### Run with Docker

A prebuilt image is published to GHCR:

```bash
docker run -p 8000:8000 ghcr.io/yjkong04/central-dogma:latest
curl -s localhost:8000/health
```

### Real corpus (pgvector)

```bash
# 1. Start Postgres + pgvector (schema auto-applied)
docker compose up -d db

# 2. Install the embedder (local Hugging Face sentence-transformers)
pip install -r requirements-ml.txt

# 3. Ingest real open-access papers into pgvector
python -m ingest --query "heart rate variability sepsis" --limit 5 --write

# 4. Serve /ask on the real corpus
CENTRALDOGMA_STORE_BACKEND=pgvector uvicorn api.main:app --reload
curl -s -X POST localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question": "How is heart rate variability used to predict sepsis?"}' | python3 -m json.tool
```

Embeddings default to `BAAI/bge-small-en-v1.5` (384-dim, CPU-friendly). For tests
or a torch-free run, set `CENTRALDOGMA_EMBEDDER=hashing` (deterministic, not semantic).

### Ingest any PDF (experimental)

`python -m ingest.pdf paper.pdf --model layout.pt` turns a raw PDF into the same
cited-answer index used for the PMC demo — OCR (docTR) for scanned pages, a
YOLO/DETR layout model for reading order + figures. Deps: `pip install -r
requirements-ingest.txt`. For the layout model, download `yolov8s-doclaynet.pt`
from [hantian/yolo-doclaynet](https://huggingface.co/hantian/yolo-doclaynet).
Tried on five PLOS papers and a simulated scan of one; other publishers' layouts
are untested. Check numbers and formulas from scanned pages against the original,
because OCR misreads some of them.

### Async PDF upload (experimental)

`POST /uploads` reserves a durable, per-UTC-day upload slot and returns a
presigned S3 **POST** (size capped at the S3 edge, not just in application
code) that the caller uploads a `.zip` (of PDFs) or a single `.pdf` to
directly:

```bash
curl -s -X POST localhost:8000/uploads -H 'content-type: application/json' \
  -d '{"filename": "papers.zip", "kind": "zip"}' | python3 -m json.tool
# -> {"batch_id": "...", "upload": {"url": "...", "fields": {...}}}

curl -s localhost:8000/batches/<batch_id> | python3 -m json.tool
# -> {"batch_id", "state", "total", "done", "failed", "papers": [...]}
```

Once the object lands in S3, a dispatcher Lambda unzips it, validates each
PDF (count/size caps, decompression-bomb guarded), and fans one SQS message
per PDF with per-paper status tracked in DynamoDB. A container worker then runs
`parse_pdf` → embed → store. Deploys via `deploy/template.yaml` (uploads and
figures buckets, `batches`/`papers` tables, SQS + DLQ, worker image).

A finished paper keeps the `paper_id` that `/batches` reports, so it can be asked
about directly:

```bash
curl -s -X POST localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question": "What was measured?", "paper_id": "batch-<batch_id>-0"}'
```

Uploaded papers never appear in questions that don't name them. Anyone holding
the (random) id can ask about the paper, and uploads aren't deleted
automatically yet.

Uploads need `CENTRALDOGMA_UPLOADS_BUCKET` and the `aurora` store. `/health`
reports the limits under `uploads`, or `null` where uploads aren't available, in
which case the viewer hides the upload screen.

## Evaluation

A held-out question set is scored on three axes, so the system is measured rather
than eyeballed:

- **Retrieval** — recall@k and MRR against gold source ids (which chunk/figure
  *should* ground the answer).
- **Groundedness** — inline-citation support rate (does the model cite what it was
  given?) plus citation-set precision/recall against the gold sources.
- **Refusal** — refusal precision/recall and answer accuracy on an unanswerable
  slice, so declining-when-unsupported is a measured behavior, not a hope.

```bash
# Runs on the demo corpus with no DB and no model (deterministic):
CENTRALDOGMA_EMBEDDER=hashing python -m evaluation

# Real corpus + a corpus-specific eval set:
python -m evaluation --backend pgvector --dataset evaluation/datasets/pmc_eval.jsonl

# 24 questions over the mixed demo papers (build the corpus file first with
# scripts/build_demo_corpus.py):
python -m evaluation --backend file --dataset evaluation/datasets/mixed_papers_eval.jsonl
```

The mixed set covers four kinds of question: ones a single paper answers, ones that
need several papers, ones that invite a false comparison, and ones the papers don't
cover. The report also shows how much of the needed evidence reached the generator,
and the best-match scores by kind of question. Use those scores to choose
`CENTRALDOGMA_MIN_RELEVANCE_SCORE` for your embedding model.

### VLM comparison

The same harness scores each candidate generator on identical retrieval, so the
figure-reasoning models are compared apples-to-apples (`python -m evaluation
--sweep`). Retrieval is generator-independent; what differs is grounding and
refusal. The vision rows are filled by an offline GPU run — the baseline runs
anywhere:

| generator | citation P | citation R | groundedness | refusal recall | answer acc |
| --- | ---: | ---: | ---: | ---: | ---: |
| extractive (baseline) | ✓ runs | ✓ runs | ✓ runs¹ | ✓ runs | ✓ runs |
| Qwen2.5-VL-3B-Instruct | — | — | — | — | — |
| Qwen2.5-VL-7B-Instruct | — | — | — | — | — |
| InternVL2.5-8B | — | — | — | — | — |
| Molmo-7B-D | — | — | — | — | — |
| SmolVLM-Instruct (baseline VLM) | — | — | — | — | — |

¹ The extractive baseline quotes its sources and cites them itself, so its
groundedness is always 100%. Adding a candidate VLM is a one-line `GeneratorSpec` once its `Generator` subclass is
registered in `api/generation.py`.

The demo can also run on a growable Aurora+pgvector store (Data API, scale-to-zero)
by setting `CENTRALDOGMA_STORE_BACKEND=aurora`; see `deploy/README.md`.

## License
MIT
