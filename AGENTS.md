# AGENTS.md

Project-specific instructions for coding agents working in this repo.

## Stack

- Backend: Python 3.11/3.12 (`api/`, `worker/`, `ingest/`), pytest
- Frontend: Next.js 16 + React 19 + TypeScript (`frontend/`)
- Deploy: AWS SAM (`deploy/template.yaml` — Lambda + Bedrock + S3/CloudFront demo) and Fly.io (`fly.toml` — lightweight demo-store API, no external services) and Vercel (`vercel.json` — the free live site, see `deploy/vercel.md`)

## Commands

### Backend (run from repo root)

- Install: `pip install -r requirements.txt -r requirements-dev.txt`
- Test: `python -m pytest -q`
  - Set `CENTRALDOGMA_EMBEDDER=hashing` to run against the hashing embedder instead of real ML models (this is what CI does)
  - Tests marked `slow` exercise real ML models / live AWS / network and are skipped by default

### Frontend (run from `frontend/`)

- Install: `npm ci`
- Dev server: `npm run dev`
- Typecheck: `npm run typecheck`
- Lint: `npm run lint`
- Test: `npm run test`
- Build: `npm run build`

## Notes

- `requirements-ml.txt` and `requirements-ingest.txt` are optional extras, not part of default CI.
- The AWS demo path (Lambda/Bedrock/S3/CloudFront, see `deploy/README.md`) is merged to `main` but not deployed — it needs the account owner's AWS credentials.
- `fly.toml` deploys a separate, smaller demo-store API build that has no external services attached; don't confuse it with the AWS demo path above.
- `vercel.json` + `pyproject.toml` are only for the free live site on Vercel. Once Yejin connects the repo there, every merge to `main` updates that site.
- CI: `.github/workflows/ci.yml` runs the backend pytest matrix, and on `main` it then publishes the Docker image, only if the tests passed. `.github/workflows/frontend-ci.yml` runs frontend typecheck/lint/test/build. Both trigger on PRs to `main`.

## Shipping

- **Finish the job.** "Commit and push" means: commit, push, open a pull request with the template filled in,
  and leave the local checkout on an up-to-date `main`. Don't hand Yejin those steps. Use one branch and one
  pull request per task, reuse them for follow-ups, and delete the branch once it's merged.
- **Verify before merging.** An agent that didn't write the change runs `.claude/skills/verify` on the pull
  request's latest commit and posts its report there. Merging takes a PASS that names that commit, and passing
  CI. Verify again if the code changes. Docs-only changes skip the verifier, but this file, `CLAUDE.md` and
  `.claude/` don't count as docs.
- **Old problems don't block a merge** if the verifier also sees them on `main`. It lists them in its report.
- **Who merges:** agents merge small fixes themselves. Yejin reviews new features, major dependency updates,
  and anything that touches AWS, `deploy/`, workflows, costs, stored data, how answers or citations are made,
  or these rules.
- **Never deploy** to AWS or Fly.io unless Yejin asks for that deploy.
- If the same check fails three times, stop and tell Yejin what's stuck.
