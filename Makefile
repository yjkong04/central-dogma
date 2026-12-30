# Local software-factory gates. Prefer these over ad-hoc command lists in AGENTS.md.
SHELL := /bin/bash
PYTHON ?= python3
NPM ?= npm
export CENTRALDOGMA_EMBEDDER ?= hashing

.PHONY: check ci _check-backend _check-frontend

# Fast lint / type / unit checks. Fails closed if pytest collects nothing (exit 5).
check: _check-backend _check-frontend

_check-backend:
	@set +e; \
	$(PYTHON) -m pytest -q; \
	status=$$?; \
	if [ $$status -eq 5 ]; then \
		echo "make check: pytest collected 0 tests (exit 5); failing closed." >&2; \
		exit 1; \
	fi; \
	exit $$status

_check-frontend:
	@if [ ! -d frontend/node_modules ]; then \
		cd frontend && $(NPM) ci; \
	fi
	cd frontend && $(NPM) run typecheck
	cd frontend && $(NPM) run lint
	cd frontend && $(NPM) run test

# Exact-SHA gate: skip when .git/ci-passed already equals HEAD; otherwise run
# `make check` in a clean temporary worktree and record HEAD on success.
ci:
	@set -euo pipefail; \
	head=$$(git rev-parse HEAD); \
	common=$$(git rev-parse --path-format=absolute --git-common-dir); \
	stamp="$$common/ci-passed"; \
	if [ -f "$$stamp" ] && [ "$$(tr -d '[:space:]' < "$$stamp")" = "$$head" ]; then \
		echo "make ci: skip ($$head already verified)"; \
		exit 0; \
	fi; \
	tmp=$$(mktemp -d "$${TMPDIR:-/tmp}/central-dogma-ci.XXXXXX"); \
	cleanup() { git worktree remove --force "$$tmp" >/dev/null 2>&1 || rm -rf "$$tmp"; }; \
	trap cleanup EXIT; \
	git worktree add --detach "$$tmp" "$$head"; \
	$(MAKE) -C "$$tmp" check; \
	printf '%s\n' "$$head" > "$$stamp"; \
	echo "make ci: recorded $$head in .git/ci-passed"

# `sam build` runs this for the dispatcher Lambda (BuildMethod in deploy/template.yaml).
# SAM would otherwise install all of requirements.txt and copy the whole repo. That can pass
# Lambda's 250 MB limit, and some of those packages have no build for the Lambda runtime.
# A module that worker/dispatcher.py starts importing has to be added to the cp lines.
build-DispatcherFunction:
	python3 -m pip install --no-cache-dir -r requirements-dispatcher.txt --target "$(ARTIFACTS_DIR)" \
		--platform manylinux2014_x86_64 --implementation cp --python-version 3.11 --abi cp311 --only-binary=:all:
	mkdir -p "$(ARTIFACTS_DIR)/api" "$(ARTIFACTS_DIR)/worker"
	cp api/__init__.py api/config.py api/status_store.py "$(ARTIFACTS_DIR)/api/"
	cp worker/__init__.py worker/dispatcher.py worker/plan_batch.py "$(ARTIFACTS_DIR)/worker/"
