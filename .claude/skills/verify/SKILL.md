---
name: verify
description: Use before merging any change to Central Dogma, or before saying one works. Runs the tests, uses the viewer in a real browser against the demo API, and reports PASS, FAIL or BLOCKED.
---

# Verify Central Dogma

Judge the app by using it. Don't verify a change you wrote. Don't edit any tracked files, and never deploy.

1. **Check the commit.** `git status --short` must print nothing. Note `git rev-parse HEAD`.
2. **Run the tests.** From the root: `CENTRALDOGMA_EMBEDDER=hashing python -m pytest -q`. From `frontend/`, after
   `npm ci`: `npm run typecheck`, `npm run lint` and `npm run test`.
3. **Start both parts.** If a port is taken, use another. Don't stop a server you didn't start.
   - API: `CENTRALDOGMA_STORE_BACKEND=demo CENTRALDOGMA_EMBEDDER=hashing python -m uvicorn api.main:app --port 8100`.
     It's ready when `/health` says `"backend":"demo"`.
   - Viewer, from `frontend/`: `NEXT_PUBLIC_API_URL=http://127.0.0.1:8100 npm run build`, then
     `python3 -m http.server 3200 --bind 127.0.0.1 -d out`. The API address is fixed when you build.
4. **Use the viewer** at 1280×800 and 390×844. Take a screenshot of each step and look at it.
   - Ask "How does response change with dose?" in the "Your question" textbox. An answer and two sources appear.
   - Open each source with its numbered button. At least one must support the answer directly.
   - Ask a second question, then go back to the first from "Your questions" (behind "Menu" on a phone).
   - Use whatever the change touches, twice. Check for console errors, cut-off text and sideways scrolling.
   - Last, stop the API and ask again. The page must say the search service couldn't be reached. The browser's
     own "connection refused" error is expected here.
   - If the change has no screen, such as a workflow, read the diff and the commit's GitHub checks instead, and
     list what only runs after a merge as "Not checked".
5. **Compare with `main`.** For each problem, repeat the steps on `main` (`git worktree add --detach <temp folder>
   origin/main`), with its own `npm ci`, build and API. If it's there too, and no milder, list it under "Already on main".
6. **Clean up.** Stop what you started and remove the worktree. Keep the screenshots.

**The demo can't show these**, so list them as "Not checked" if the change touches them: refusing a question the
papers don't answer (the demo answers anything), splitting a question or searching again (they need Claude), uploads,
and anything on AWS.

**Report:** PASS, FAIL or BLOCKED and the commit on the first line. Then new problems, "Already on main", what
you didn't check, and where the screenshots are. If you couldn't use the viewer, that's BLOCKED, never PASS.
