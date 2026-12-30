# AGENTS.md

Project-specific instructions for coding agents. Judgment lives in `.agents/skills/`; local gates live in the `Makefile`. Keep this file lean.

## Read first

- `.agents/skills/project-goals` — what to optimize for
- `.agents/skills/design-principles` — grounding, modalities, deploy boundaries
- `.agents/skills/testing` — what to prove before push/merge
- `.claude/skills/verify` — separate-agent merge gate (browser + tests)

## Stack

- Backend: Python 3.11/3.12 (`api/`, `worker/`, `ingest/`), pytest
- Frontend: Next.js 16 + React 19 + TypeScript (`frontend/`)
- Deploy paths (do not conflate): AWS SAM (`deploy/`), Fly.io demo-store (`fly.toml`), free Vercel site (`vercel.json`)

## Local gates

- `make check` — fast backend pytest (`CENTRALDOGMA_EMBEDDER=hashing`) + frontend typecheck/lint/test; fails if pytest collects nothing
- `make ci` — clean worktree at `HEAD`, runs `make check`, stamps `.git/ci-passed` with that SHA (skips when already stamped)
- Pre-push hook (`.agents/hooks/ci-before-push.py`) blocks `git push` unless that stamp matches `HEAD`

Install when needed: `pip install -r requirements.txt -r requirements-dev.txt`; in `frontend/`, `npm ci`. Optional extras (`requirements-ml.txt`, `requirements-ingest.txt`) are not default CI. GitHub Actions still run on PRs to `main`.

## Invariants

- Answers must stay citation-grounded; refuse when unsupported. Do not weaken citation or refusal behavior for convenience.
- Demo/hashing backends are for agent checks; real ML / live AWS tests are `slow` or explicitly opted in.
- Never deploy to AWS or Fly.io unless Yejin asks. Touching AWS, `deploy/`, workflows, costs, stored data, answer/citation formation, or these rules needs Yejin's review before merge.
- Finish the job: commit, push, open/update one PR per task, leave `main` current after merge. A non-author runs verify before merge (PASS naming the commit + green CI). Docs-only may skip verify; this file, `CLAUDE.md`, and `.claude/` are not docs. Old issues also on `main` do not block. Stop after three identical failures and tell Yejin.
