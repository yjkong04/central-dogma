#!/usr/bin/env python3
"""Block git push unless .git/ci-passed matches HEAD.

Works as Claude Code PreToolUse (Bash) and Cursor beforeShellExecution.
Fail-open on unparseable / non-push input; fail-closed on real git push.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from typing import Any

DENY_REASON = (
    "Blocked: run `make ci` so `.git/ci-passed` matches HEAD before `git push`. "
    "Only HEAD pushes are allowed after that stamp is current."
)

def _allow_cursor() -> dict[str, Any]:
    return {"permission": "allow"}


def _deny_cursor(reason: str) -> dict[str, Any]:
    return {
        "permission": "deny",
        "user_message": reason,
        "agent_message": reason,
    }


def _deny_claude(reason: str) -> dict[str, Any]:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def _is_cursor_payload(data: dict[str, Any]) -> bool:
    name = str(data.get("hook_event_name") or data.get("hookEventName") or "")
    if name == "beforeShellExecution":
        return True
    if "command" in data and "tool_input" not in data and "tool_name" not in data:
        return True
    return False


def _extract_command(data: dict[str, Any]) -> str | None:
    tool_input = data.get("tool_input")
    if isinstance(tool_input, dict):
        cmd = tool_input.get("command")
        if isinstance(cmd, str):
            return cmd
    cmd = data.get("command")
    if isinstance(cmd, str):
        return cmd
    return None


def _strip_quotes_and_commit_messages(segment: str) -> str:
    """Remove quoted regions so commit messages cannot look like git push."""
    out: list[str] = []
    i = 0
    n = len(segment)
    while i < n:
        ch = segment[i]
        if ch in "'\"":
            quote = ch
            i += 1
            while i < n and segment[i] != quote:
                if segment[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                i += 1
            if i < n:
                i += 1
            out.append(" ")
            continue
        if ch == "`":
            i += 1
            while i < n and segment[i] != "`":
                i += 1
            if i < n:
                i += 1
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _shell_segments(command: str) -> list[str]:
    # Rough split on operators outside quotes.
    parts: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(command)
    quote: str | None = None
    while i < n:
        ch = command[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(command[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "'\"":
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if command.startswith("&&", i) or command.startswith("||", i):
            parts.append("".join(buf))
            buf = []
            i += 2
            continue
        if ch in ";|&":
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return [p.strip() for p in parts if p.strip()]


def _tokenize(segment: str) -> list[str]:
    cleaned = _strip_quotes_and_commit_messages(segment)
    return cleaned.split()


def _is_git_push_segment(segment: str) -> bool:
    tokens = _tokenize(segment)
    i = 0
    while i < len(tokens) and "=" in tokens[i] and not tokens[i].startswith("-"):
        i += 1
    if i >= len(tokens):
        return False
    if tokens[i] != "git" and not tokens[i].endswith("/git"):
        return False
    i += 1
    while i < len(tokens):
        t = tokens[i]
        if t in {"-C", "-c"} and i + 1 < len(tokens):
            i += 2
            continue
        if t.startswith("--git-dir=") or t.startswith("--work-tree="):
            i += 1
            continue
        if t.startswith("-") and t not in {"--"}:
            # other global options
            if t in {"--git-dir", "--work-tree"} and i + 1 < len(tokens):
                i += 2
                continue
            i += 1
            continue
        break
    return i < len(tokens) and tokens[i] == "push"


def _push_segments(command: str) -> list[str]:
    return [seg for seg in _shell_segments(command) if _is_git_push_segment(seg)]


def _looks_like_raw_git_push(raw: str) -> bool:
    # Fail-closed when JSON is broken but stdin still embeds a real push command.
    if not raw or "git" not in raw:
        return False
    cleaned = _strip_quotes_and_commit_messages(raw)
    if any(_is_git_push_segment(seg) for seg in _shell_segments(cleaned)):
        return True
    # Malformed payloads may not tokenize as a clean argv; still catch `git push`.
    return re.search(r"(^|[\s;|&])git(?:\s+\S+)*\s+push\b", cleaned) is not None


def _git_common_dir(cwd: str | None = None) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        check=True,
        capture_output=True,
        text=True,
        cwd=cwd or None,
    )
    return result.stdout.strip()


def _git_head(cwd: str | None = None) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
        cwd=cwd or None,
    )
    return result.stdout.strip()


def _git_current_branch(cwd: str | None = None) -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
        cwd=cwd or None,
    )
    if result.returncode != 0:
        return None
    name = result.stdout.strip()
    if not name or name == "HEAD":
        return None
    return name


def _ci_passed_matches_head(cwd: str | None = None) -> bool:
    try:
        common = _git_common_dir(cwd)
        head = _git_head(cwd)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return False
    path = os.path.join(common, "ci-passed")
    try:
        with open(path, encoding="utf-8") as fh:
            stamped = fh.read().strip()
    except OSError:
        return False
    return stamped == head


def _refspec_sources(tokens: list[str]) -> list[str]:
    """Return explicit refspec sources from a git push argv (best-effort)."""
    # Skip leading git + globals + "push" + remote options until remote/refspecs.
    i = 0
    while i < len(tokens) and "=" in tokens[i] and not tokens[i].startswith("-"):
        i += 1
    if i < len(tokens) and (tokens[i] == "git" or tokens[i].endswith("/git")):
        i += 1
    while i < len(tokens):
        t = tokens[i]
        if t in {"-C", "-c"} and i + 1 < len(tokens):
            i += 2
            continue
        if t.startswith("--git-dir=") or t.startswith("--work-tree="):
            i += 1
            continue
        if t in {"--git-dir", "--work-tree"} and i + 1 < len(tokens):
            i += 2
            continue
        if t.startswith("-") and t != "--":
            i += 1
            continue
        break
    if i >= len(tokens) or tokens[i] != "push":
        return []
    i += 1
    # Skip push options; first non-option is remote (optional), then refspecs.
    while i < len(tokens) and tokens[i].startswith("-"):
        t = tokens[i]
        if t in {
            "-o",
            "--push-option",
            "--receive-pack",
            "--exec",
            "--repo",
        } and i + 1 < len(tokens):
            i += 2
            continue
        i += 1
    if i >= len(tokens):
        return []
    # If next token has no colon and isn't a force refspec, treat as remote.
    remote_or_ref = tokens[i]
    refs_start = i
    if ":" not in remote_or_ref and not remote_or_ref.startswith("+"):
        # Could still be a local ref name with no remote; only skip as remote when
        # further tokens exist or it looks like a remote.
        if i + 1 < len(tokens) or remote_or_ref in {"origin", "upstream"}:
            refs_start = i + 1
    sources: list[str] = []
    for spec in tokens[refs_start:]:
        if spec.startswith("-"):
            continue
        body = spec[1:] if spec.startswith("+") else spec
        source = body.split(":", 1)[0] if ":" in body else body
        if source:
            sources.append(source)
    return sources


def _is_head_ref_source(source: str, branch: str | None) -> bool:
    if source in {"HEAD", "head"}:
        return True
    if branch and source in {branch, f"refs/heads/{branch}"}:
        return True
    return False


def _is_non_head_ref_push(segment: str, cwd: str | None = None) -> bool:
    tokens = _tokenize(segment)
    sources = _refspec_sources(tokens)
    if not sources:
        # Bare `git push` / `git push origin` pushes the current branch tip (HEAD).
        return False
    branch = _git_current_branch(cwd)
    return any(not _is_head_ref_source(src, branch) for src in sources)


def _emit(payload: dict[str, Any] | None) -> None:
    if payload is not None:
        json.dump(payload, sys.stdout, separators=(",", ":"))
        sys.stdout.write("\n")


def main() -> int:
    raw = sys.stdin.read()
    cursor_mode = True
    try:
        data = json.loads(raw) if raw.strip() else {}
        if not isinstance(data, dict):
            raise ValueError("hook payload must be an object")
    except (json.JSONDecodeError, ValueError):
        if _looks_like_raw_git_push(raw):
            _emit(_deny_cursor(DENY_REASON))
            return 0
        # Fail-open on unparseable non-push stdin.
        return 0

    cursor_mode = _is_cursor_payload(data)
    command = _extract_command(data)
    if command is None:
        # No command field: fail-open.
        if cursor_mode:
            _emit(_allow_cursor())
        return 0

    pushes = _push_segments(command)
    if not pushes:
        if cursor_mode:
            _emit(_allow_cursor())
        return 0

    cwd = None
    if isinstance(data.get("cwd"), str):
        cwd = data["cwd"]

    if any(_is_non_head_ref_push(seg, cwd) for seg in pushes):
        payload = _deny_cursor(DENY_REASON) if cursor_mode else _deny_claude(DENY_REASON)
        _emit(payload)
        return 0

    if not _ci_passed_matches_head(cwd):
        payload = _deny_cursor(DENY_REASON) if cursor_mode else _deny_claude(DENY_REASON)
        _emit(payload)
        return 0

    if cursor_mode:
        _emit(_allow_cursor())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
