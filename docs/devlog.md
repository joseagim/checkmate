# Development log

One entry per work session, most recent first. It is the raw material for the thesis: what was done, what was hard and what was learned.

## Template

```
## YYYY-MM-DD · Area · Plan item(s)
**Done:** what was finished.
**Problems:** what failed or cost time, and how it was solved.
**Decisions:** if there were any, link to decisions.md.
**AI:** what the AI agents did, for the thesis.
**Next:** what comes in the next session.
```

---

## 2026-12-30 · Quality · Plan item 8
**Done:** the closing criterion of the initial phase (section 14.2) holds, so the phase ends with the tag `v0-spike`. It was checked on commit 60f2af1, cloned from GitHub into a temporary folder and built with an empty Docker cache, with no `.env` and no manual steps. No code changed.
**Checks:**
- `docker compose up` builds and starts both services, and the health check answers.
- Every case of the table of section 14.2, with real requests, including the FEN of 101 characters (the same FEN with 100 is accepted).
- A full game in Chrome with real mouse drags and random legal moves for White: 26 half-moves, checkmate, with the result and the reason on the screen. The board matched the game after every move, and the console had no errors.
- A broken engine in two ways, a path that does not exist and a program that exits at once: 503 after one retry, health still 200, and the failure in the log. The screen shows the error and keeps the move, and "Try again" continues the game once the engine is back. This 503 had only been tried with mocked answers in item 7.

**Problems:** none in the application. The scripts of the check needed three corrections.
**Not verified:** Firefox, Safari and a real phone.
**Decisions:** none.
**AI:** one session ran the checks without changing anything in the repository, and removed what it had created. The planning chat reviewed the results and closed the item with the author.
**Next:** the design phase, item 11. Before writing any prompt for Stitch, the author reviews the screens of section 6.2.

## 2026-12-30 · Frontend · Plan item 7
**Status:** item 7 is done. The author played a full game in the browser, committed and pushed, and CI is green.
**Done:** a board in the browser on which a full game can be played against Stockfish, with react-chessboard 5.12.4 and chess.js 1.4.0. `VITE_API_URL` is in Compose and `.env.example`, and `--passWithNoTests` is gone from the `test` script. Requirements 2.6, approved before the code: FR-INIT-03, 05 and 07 changed, FR-INIT-09 to FR-INIT-12 new, and FR-PLAY-17 extended.
- Kept for the final application: `api/client.ts`, `lib/chess/` and `components/Board.tsx`.
- Provisional, deleted in item 14 (FR-PLAY-17): `features/spike/` and `api/testStockfish.ts`, with their tests.

**Design:** the state of the game is its list of moves, not a FEN, because a FEN loses the history that threefold repetition needs. Checkmate is checked before the draws.
**Checks:** lint and build are clean, 165 Vitest tests pass in 6 files, and `npm audit` finds 0 vulnerabilities. In Chrome, on the Compose system: two full games against real Stockfish (36 half-moves, and 24 after the fixes, both lost by checkmate), 84 checks with mocked answers, a real outage of the backend with its retry, widths of 360 and 1280 px, and emulated touch.
**Not verified:**
- Firefox, Safari, a real phone, and the production build in a browser.
- A real 400 or 503 from the backend on this screen (only mocked).
- The fifty-move rule on screen (only its unit test).
- The components have no automated tests, because jsdom and Testing Library are not in section 11.5 of the requirements.

**Problems:** both found by `reviewer` and fixed.
- Replaying the moves was slow in long games: one drop at 240 half-moves took about 499 ms, and now takes 56 ms (measured in Node).
- The test of the API client, which is kept, depended on a provisional file.

**Accepted limits:** reloading the page loses the game, and the frontend sets no time limit on its requests.
**Decided by the author after the review (FR-INIT-11 and FR-INIT-12):**
- "New game" is not available while the promotion choice is open, because the dialog is modal; it is enough to cancel it.
- This screen never gets translations or design tokens, because item 14 deletes it.

**To remember:**
- Item 12: the 32 pieces are all in the tab order, and the announcements of the board library for screen readers are in English (UI-10).
- Item 14: pieces can already be dragged with the keyboard (25 px per arrow key press).
- Item 14: the arrows are turned off in `Board.tsx`, and UI-03 needs them.
- Deployment: a production build with an empty `VITE_API_URL` falls back to `localhost`.

**Decisions:** none.
**AI:** `docs` (requirements and documentation), `devops` (infrastructure files), `frontend` (the screen), `tester` (tests and checks) and `reviewer`. The first round of `reviewer` found nothing blocking: three findings that should be fixed and two nits. The second round checked the fixes and ran lint, build and the 165 tests: no new findings, ready for the author.
**Next:** item 8, the closing criterion of the initial phase.

## 2026-12-29 · Backend · Plan item 6
**Status:** item 6 is done. The author committed and pushed it in two rounds: the code (5883a25), and then the time limit of the stop, requirements 2.5 and the extended test (afaa0ab). CI was green for both.
**Done:** engine pool: its places wait in an asyncio queue, the processes start in the background, and a process is kept only after a clean search. A failed search is retried once with a new process, the pool recovers without restarting the backend, and it closes in order. Also `POST /api/test-stockfish`, the common error format, CORS, the 413 body limit and the request identifier in the logs. Seven new variables in Compose and `.env.example`. Requirements 2.4, approved with the plan. Second round: requirements 2.5 (2026-12-30), with a time limit for the stop (NFR-REL-06): `--timeout-graceful-shutdown 3` in the Dockerfile and in Compose.
**Checks:** Ruff and mypy are clean; 249 tests pass with the fake engine and 31 with real Stockfish in the Linux container. On the real Compose system: the cases of section 14.2 (except the 101-character FEN, tried only in tests), Stockfish killed in the middle of a search (the request still answers 200), a client that disconnects, a missing executable (503, then recovery without restart when it appears) and a stop in under 1 s with no request in progress. A warm engine start takes 0.36 to 0.55 s.
**Checks of the stop:** real `docker stop` with a half-sent request, and a wrapper around the real Stockfish that records `quit`. Without the limit: 10.35 s, exit code 137, no `quit`. With it: 3.56 s (image command) and 3.84 s (Compose command), exit code 0, `quit` received. A 5 s search is cut at about 3 s and its engine killed; a 1 s search still answers 200 during the stop. The automated test takes the server command from the `CMD` of the Dockerfile and fails without the option; the Compose command is covered only by the real check.
**Problems:**
- Stockfish 19 exits by itself with huge FEN counters (over 32767 and 100000) that python-chess accepts, so one public request could kill the engine. Found while planning: TEST-03 now limits them to 150 and 9999.
- `uvicorn --reload` on native Windows uses an event loop that cannot start processes, and forcing the other loop breaks after the first reload (WinError 87). Documented: use Docker.
- The limit of Starlette/FastAPI answers 413 as plain text and without CORS headers when `Content-Length` is declared (point raised by the author). Replaced by an own middleware that reads the whole body, up to the limit, before the application. It also covers paths that read no body (found by `tester`) and a false `Content-Length` next to a chunked body (found by `backend`).
- An unfinished request blocked the orderly stop until Docker killed the container (finding L1 of `security`). Fixed with the time limit of NFR-REL-06.
- Not explained: `test_start_that_always_fails_is_tried_a_limited_number_of_times[0]` failed once under heavy load. The error was not captured, and it did not fail again in over 300 repeats.
- Known and left as is: python-chess can log an `InvalidStateError` traceback if a start is cancelled just as the engine answers. The process is still killed.
- Known: each request cut by the stop leaves an `Exception in ASGI application` traceback with `CancelledError` in the log, which is Uvicorn's normal behaviour. The client gets a plain-text 500 without CORS headers (section 7.2).

**Decided by the author after the review:** on stop, an engine that has not finished starting is killed without `quit`. FR-ENG-11 now says so and the code does not change, because waiting for a start (up to 15 s) would break the time limit of the stop. `reviewer` had confirmed the case with a fake engine (the server stopped in 0.21 s and no process was left).

**To remember:**
- Item 13: pass a minimal environment to the engine process before the JWT secret exists.
- Items 13 and 14: the rate limit counts requests, not engine time; consider a limit of simultaneous searches per IP.
- Item 14: `Allow` probably lists only the methods of the first route when a path has several (from reading FastAPI, not tested).
- Item 17: a PGN with a FEN tag needs a rule, or its counters could make Stockfish exit.
- Item 21 and deployment: slow bodies and tiny chunks load Uvicorn itself, so the proxy needs timeouts and connection limits.
- Development: Stockfish can stay as a zombie process if the reload worker gets SIGKILL; `init: true` in Compose should fix it (not tested).
- The Stockfish cache works: in the CI run of 5883a25 it was restored and the build step was skipped (`stockfish-tests` took 57 s, 31 s of them tests). The second round changes the Dockerfile, whose hash is the key of that cache, so its run compiled Stockfish again (`stockfish-tests` took 1 min 40 s).

**Decisions:** D-47 and D-48 in [decisions.md](decisions.md).
**AI:** the main session planned and the author approved the plan. `docs` changed the requirements; `backend` and `devops` implemented; `tester` wrote and ran tests and found one low-severity bug, fixed; `reviewer` found nothing blocking, four findings that should be fixed and four minor ones, all applied (the wording of section 7.2, in the second round); `security` found nothing Critical, High or Medium, and three Low, of which L1 is now fixed. Second round: `docs` changed the requirements, `devops` made the change and the real check, `tester` extended the stop test, and `reviewer` found nothing blocking, two findings that should be fixed and two minor ones, all applied.
**Next:** item 7 (board connected to the test endpoint).

## 2026-12-29 · Infrastructure and backend · Plan item 5
**Done:** `backend/Dockerfile` compiles Stockfish 19 (tag `sf_19`, commit checked) in two builds, AVX2 and x86-64, in their own stages, independent of the Python code. At start-up the backend picks one by the `avx2` flag of the processor; an unknown processor gets x86-64. `ENGINE__STOCKFISH__PATH` has priority, and an empty value counts as not set (added by the author). If the executable is missing, the backend logs an error and still starts. Added a minimal logging configuration, because Uvicorn does not show the application's INFO messages, and `chess` 2.1.0. The CI job `stockfish-tests` caches the executables by the hash of the Dockerfile. The variable is in Compose and, commented out, in `.env.example`; the command to run these tests locally is in `AGENTS.md`. Requirements 2.3; AS-01 is confirmed. The author checked in the log that the AVX2 build is chosen, committed and pushed, and the six CI jobs are green: item 5 is done.
**Checks:** Ruff, mypy and the 52 unit tests pass on Windows and Linux; pip-audit and actionlint are clean. The 10 `stockfish` tests pass in a Linux container with the image's executables, and fail, not skip, when they are missing. With `docker compose up` both services answer and the log shows the AVX2 build. A cold image build takes 190 s, and the two executables add about 200 MB; changing `src/` does not recompile Stockfish. On GitHub the whole run took 1 min 23 s and `stockfish-tests` 1 min 14 s, 58 s of them compiling Stockfish without cache. Not verified yet: that the Stockfish cache is restored in CI (to be checked in item 6); and, on a processor without AVX2, the skip of the AVX2 tests and the real detection.
**Measurements (for the thesis):** on the author's PC, with `bench` running alone, AVX2 reaches about 1.1 to 1.2 million nodes/s and x86-64 about 0.64 million. Profile-guided optimisation (PGO), which the build does not use (D-05), would give +4 to +14 % and +1 to +3 % respectively; compiling both takes 117 s with it against 70 s without it, with 4 CPUs.
**Problems:** Stockfish's `net.sh` exits with 0 when the download fails, so the Dockerfile checks the network file itself. The quit test failed twice early on, once per build, with a limit of 10 s; the cause is not proven, probably the first read of the 100 MB files over a Windows mount. The limit is now 30 s, and `reviewer` repeated start and quit 800 times without failures. `reviewer` also found that the local test command ran the old image when the build failed, a false green: fixed.
**To remember (item 6):** a cold engine start can take several seconds (5.8 s seen with four parallel starts), which matters for the timeouts of the pool. The chosen path is logged but not stored yet. CI tests the exported executables, not the final image: only the local command proves the final `COPY`.
**Decisions:** none new; D-05 completed in [decisions.md](decisions.md).
**AI:** the main session planned and measured; the author approved the plan and added the empty-value rule. `docs` changed the requirements, `backend` and `devops` implemented, `tester` wrote and ran the tests, and `reviewer` found nothing blocking, one finding that should be fixed and three minor ones.
**Next:** item 6 (engine pool and test endpoint), with the `security` agent after `reviewer`. It includes checking that the Stockfish cache is restored in CI.

## 2026-12-29 · Infrastructure · Plan item 9
**Done:** `.github/workflows/ci.yml` with the jobs `changes`, `frontend`, `backend`, `security` and `docker`. `changes` finds the changed paths with `git diff`, without a third-party action, and decides which of `frontend`, `backend` and `docker` run; `security` always runs, and once a week it runs alone. Actions are pinned by SHA and the gitleaks image (v8.30.1) by digest. `.github/dependabot.yml` covers npm and uv, for security updates only. `.gitattributes` forces LF on `*.sh` and `*.py`. Added Vitest 4.1 (Vitest 5 needs Node 22.12 or later, and section 2.4 of the requirements also allows Node 20.19; the author confirmed the choice) with the `test` script, which uses `--passWithNoTests` because there are no frontend tests yet (item 7 adds the first one and removes the flag), and pip-audit as a development dependency. Requirements 2.2.3: `stockfish-tests` exists from item 5, a change in `ci.yml` runs every job that depends on changed paths, and the rows of items 5 and 7 say what they add to CI. The author reviewed the diff, committed and pushed, saw the five jobs green on GitHub (AC-INFRA-01), and enabled the dependency graph, Dependabot alerts and Dependabot security updates: item 9 is done.
**Also, pending from the previous session:** requirements 2.2.2 corrected the item column of NFR-DEP-01 to 2, 5, 13, because Stockfish arrives in item 5. The `devops` and `backend` agent files now have the environment variable rule: `backend` reports every new variable, and `devops` adds it to both `docker-compose.yml` and `.env.example`.
**Checks:** on GitHub, the five jobs pass. Locally, frontend lint, build and `npm run test` (no test files) pass, and `npm audit` finds 0 vulnerabilities. Ruff, mypy and the 26 backend tests pass, and pip-audit is clean. actionlint passes; gitleaks scanned 11 commits and found no leaks. `docker compose build` works, and with `docker compose up` both services answer 200. The script of `changes` was tried on real commit ranges. Not verified yet: that the caches are restored, the weekly run, and that GitHub accepts `dependabot.yml` and reads `uv.lock`.
**Problems:** `npm audit` found a critical vulnerability in Vite 8.3.0 to 8.3.6 (GHSA-p4f5-76q4-ffq7), so CI would have started red: Vite was raised to 8.4.6. The review found two more, both fixed: `security` could save an almost empty npm cache under the key of `frontend`, so it no longer uses that cache; and gitleaks exits with 0 when git fails, a false green, so the job now also checks its output.
**Decisions:** none.
**AI:** the main session planned, trying the doubtful points in a scratch copy, and the author approved the plan. `docs` changed the requirements first; `devops` implemented; `reviewer` found nothing blocking, two findings that should be fixed and two minor ones. `devops` fixed the four and `reviewer` checked them again: ready for the author.
**Next:** item 5 (Stockfish in the backend Dockerfile), which also adds the `stockfish-tests` job.

## 2026-12-28 · Infrastructure · Plan item 2
**Done:** `docker compose up` starts the frontend and the backend, without needing a `.env`; ports are published on 127.0.0.1 only. `backend/Dockerfile` is multi-stage: Python 3.13, `uv sync --locked`, non-root, one worker, and no reload by default, so the image can also serve production. `frontend/Dockerfile` is for development only: Node 24, Vite with `--host`, non-root. Each folder has its `.dockerignore`. `.env.example` holds only `API__DOCS_ENABLED`, the only variable read today. Code reloads on Windows by polling: Uvicorn's StatReload (no `watchfiles`, so no new dependency) and `CHOKIDAR_USEPOLLING` for Vite. Only `backend/src`, `frontend/src` and `frontend/public` are mounted, read-only.
**Checks:** `/api/health` answers `{"status":"UP"}` and the frontend answers 200. An edit made in Windows reached both services in about 1 s without restarting the containers. `API__DOCS_ENABLED=false` gives 404 on `/docs`. A clean clone with CRLF files builds both images (only the backend one was started from it). Frontend lint and build, Ruff, mypy and the 26 backend tests pass. The author checked start-up and reload in the browser and committed: item 2 is done.
**Problems:** none that blocked. File events are not reliable across Windows bind mounts, hence the polling; the plan already anticipated it.
**To remember:** every new variable must be added to both `docker-compose.yml` and `.env.example`, because a variable that is only in `.env` does not reach the container (next: items 5 and 13, and the `VITE_*` ones in item 7). Changes to dependencies, `index.html` or configuration files need `docker compose up --build`. The backend start command is in its Dockerfile and, with reload, in Compose: change both together.
**Decisions:** none.
**AI:** the main session planned and the author approved the plan. `devops` implemented; the main session tested the reload and the clean clone; `reviewer` found nothing blocking (two optional remarks, the duplicated command and the variables passed one by one, are recorded above as reminders). `docs` updated the documents.
**Next:** item 9 (CI with the security job, Dependabot and `.gitattributes`), following the build order of section 16.

## 2026-12-28 · Backend · Plan item 4
**Done:** created `backend/` with uv, Python 3.13, FastAPI, pydantic-settings, Ruff (with the `S` rules), mypy in strict mode and pytest. `GET /api/health` works, and `api.docs-enabled` (`API__DOCS_ENABLED`) turns off `/docs`, `/redoc` and `/openapi.json`. 26 tests pass; Ruff and mypy are clean. Requirements 2.2.1 (`health` in the package list of section 11.7, CI required from item 9 on, reminder in item 20). Start command, from `backend/`: `uv run uvicorn checkmate.main:create_app --factory --host 127.0.0.1 --port 8080 --workers 1`. By agreement with the author, only `api.docs-enabled` is declared for now; the common error format (section 7.2) and CORS come in item 6. The author ran the tests and the server on Windows, checked `/api/health` and `/docs`, and committed the code: item 4 is done.
**Problems:** the review found two. mypy would fail with two test files of the same name in different folders: fixed with explicit package bases. A misspelled `API__` variable was ignored and left the documentation public: now the application refuses to start. A mistake in the group name itself is still expected to go unnoticed (not tested), so the deployment should check that `/docs` answers 404.
**Decisions:** none.
**AI:** the main session planned and the author approved the plan. `backend` implemented; `tester` extended the tests from 13 to 25; `reviewer` found nothing blocking; `backend` fixed its first two findings and added one test. `reviewer` did not run again after those fixes. `docs` updated the requirements and this log.
**Open question:** the installed Starlette (1.11.2) already deprecates `httpx` in its test client in favour of `httpx2`, which is not in section 11.5 of the requirements. It still works, with a warning; the current tests use `httpx` directly and are not affected. To be decided in item 20, before the WebSocket tests; its row in the plan points here.
**Next:** item 2 (Dockerfiles and Compose), following the build order of section 16. The backend container must keep one worker (NFR-DEP-09) and listen on `0.0.0.0`.

## 2026-12-27 · Planning · Requirements 2.2
**Done:** changed the backend from Spring Boot to Python and FastAPI before writing any code. Added the `security` agent, the CI security job and the attack scenarios of item 21. Agents now read the requirements by sections and each one has its model. Updated README, AGENTS.md, CLAUDE.md, the agents and the skills. The author reviewed the features and added undo in trainer mode, and assisted games no longer feed the mistake bank.
**Problems:** none. python-chess was tried with a fake engine: it does the UCI handshake, restores options after each use, reads standard error and detects illegal positions. The licences of every backend dependency were read from the installed packages.
**Decisions:** D-41 to D-46 in [decisions.md](decisions.md).
**AI:** planning chat in Claude compared the backend options and updated the documents; the author decided.
**Next:** item 4 (backend base project).

## 2026-11-10 · AI workspace · Plan item 10
**Done:** wrote `CLAUDE.md` (imports `AGENTS.md`), the final `AGENTS.md`, eight agents in `.claude/agents/` (frontend, backend, tester, reviewer, engine-mentor, devops, docs, design), five skills in `.claude/skills/` (requirements-change, session-close, uci, api-conventions, stitch-prompts) and `.claude/settings.json`, which denies edits under `engine/`, `git commit` and `git push`. Requirements 1.2.
**Problems:** the 1.1 edits of the requirements, decisions and devlog were lost before the commit (probably overwritten by files still open in the editor) and were written again.
**Decisions:** D-40 in [decisions.md](decisions.md).
**AI:** planning chat in Claude wrote the agent, skill and settings files, checked against the Claude Code documentation.
**Verified (2026-12-27):** AC-INFRA-02 in VS Code: agents and skills listed; editing `engine/`, writing there with a shell redirection, `git commit` and `git push` were all denied by the permission rules.
**Next:** item 4 (backend base project).

## 2026-11-10 · Planning · Requirements 1.0
**Done:** consolidated the documentation into `requirements.md` 1.0 (baseline), merging and removing `roadmap.md`, `architecture.md`, `ai-usage.md` and `third-party-licenses.md`. Reviewed every feature with the author and closed all open questions of the 0.1 draft. Added guest access, Spanish and English interface, ten bot levels, three ratings with calibration, server-side analysis with move classification, mistake bank, online play by invitation, statistics with recommendations, CI and the agent-based workflow. New plan with 39 items. Interim `AGENTS.md`. Version 1.1 added board themes and piece sets (D-39).
**Problems:** none. The licences of chess.js (BSD-2-Clause), react-chessboard (MIT), chesslib (Apache-2.0) and the Lichess datasets (CC0) were checked.
**Decisions:** D-18 to D-39 in [decisions.md](decisions.md).
**AI:** planning chat in Claude (requirements, decisions and documentation drafted with the AI and approved by the author).
**Next:** item 10 (AI workspace: agents and skills), then item 4 (backend base project).

## 2026-11-07 · Frontend · Roadmap item 3
**Done:** scaffolded `frontend/` with create-vite (`react-ts` template): Vite 8, React 19, TypeScript and Oxlint. Added Tailwind CSS v4 through `@tailwindcss/vite`. Replaced the template demo with a test page that uses Tailwind utilities. No chessboard yet (roadmap item 7). Build and lint pass in a Linux sandbox.
**Problems:** none blocking. The visual check in the browser on Windows was confirmed by the author.
**Decisions:** D-17 in [decisions.md](decisions.md).
**Next:** item 4 (backend base project); then item 2 (Dockerfiles; the Vite dev server needs `--host` inside the container).

## 2026-11-07 · Repository · Roadmap item 1
**Done:** created the GitHub repository with the GPLv3 license, README, `.gitignore`, the `engine/` placeholder and the `docs/` folder. Decided D-12 to D-16 (engine process pool, UCI options, test endpoint contract, failure handling, repository language).
**Problems:** `LICENSE` showed as modified in git because of Windows line endings (no content change); restored it.
**Decisions:** D-12 to D-16 in [decisions.md](decisions.md).
**Next:** items 3 and 4 (frontend and backend base projects), then item 2 (Dockerfiles).

## 2026-11 · Planning
**Done:** feasibility analysis, stack choice, a 33-item roadmap with priorities, organization of the work with AI and the project control panel.
**Decisions:** D-01 to D-11 in [decisions.md](decisions.md).
**Next:** initial phase, item 1: create the repository.
