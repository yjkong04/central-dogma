---
name: testing
description: Use when writing tests, choosing what to verify, or deciding whether a change is safe to push or merge.
---

# Testing

**Prove the trust properties.** Prefer tests that catch missing citations, bad refusals, broken paper filters, retrieval limits, and wiring regressions over snapshot-only UI churn.

**Match the lane.** Default agent/CI lane uses `CENTRALDOGMA_EMBEDDER=hashing` and skips slow/live AWS/network unless marked and intended. Do not require real VLMs for ordinary PRs.

**Fail closed on empty work.** A green run that collected zero tests is a failure. New behavior needs a test that would fail if the behavior disappeared.

**Separate writers from verifiers.** The author runs `make check` / `make ci` before push. An agent that did not write the change runs `.claude/skills/verify` before merge; docs-only skips verify, but `AGENTS.md`, `CLAUDE.md`, and `.claude/` do not count as docs.

**Old bugs on main don't block** if the verifier sees the same there—report them, don't expand scope to fix unrelated debt unless asked.
