# CheckMate: rules for AI agents

CheckMate is a web application to learn and improve at chess, built as the Final Degree Project (TFG) of its author. This file holds the working rules for any AI assistant in this repository. What to build is in [docs/requirements.md](docs/requirements.md), the single source of truth. Read it by sections, as rule 10 says.

## Rules

1. **Requirements first.** Implement what `docs/requirements.md` says, and nothing else. If something is missing, unclear or contradictory, stop and report it; the requirement is changed first (its section 18), then the code.
2. **Never write or edit anything in `engine/`.** The custom C++ engine is written only by the author. You may review it, explain concepts and help find bugs, but you never write its code, not even a one-line fix, and you never give replacement code or pseudocode for it.
3. **Stay in your area** (requirements, section 13.2).
4. **No new dependencies** beyond those listed in section 11.5 of the requirements. Adding one is a requirements change.
5. **Configuration, not constants.** Values that may change are configuration properties (section 11.6).
6. **Prove your work.** Before finishing, run the checks that apply (table below) and report their results. A task is not done until its checks pass.
7. **Do not commit or push.** The author reviews the diff and commits.
8. **English in the repository**: file names, code, comments, documentation and commit messages. Talk to the author in Spanish.
9. **Ask when a decision belongs to the author**: design choices not covered by the requirements, trade-offs, scope.
10. **Read by sections, without losing context.** `docs/requirements.md` is long. List its headings first (search for lines starting with `##`), read the sections of your item, and then every requirement, section or decision they cite. If something seems to be missing, search the document by ID or topic before asking. Only the `docs` agent reads it whole, when it changes requirements.
11. **Keep output short.** Filter long command output to the failures and the summary.

## Repository map

| Path | Content |
|---|---|
| `docs/requirements.md` | What to build: features, interface, API, data model, stack, quality, plan |
| `docs/decisions.md` | Why each decision was taken (D-01 onwards) |
| `docs/devlog.md` | One entry per work session |
| `frontend/` | React, TypeScript, Vite, Tailwind CSS |
| `backend/` | Python, FastAPI (from item 4) |
| `engine/` | The author's C++ engine. Read-only for agents |
| `tools/` | Scripts (engine matches, data imports) |
| `.claude/` | Claude Code agents, skills and settings |

Code organisation and conventions: requirements section 11.7, and the agent files in `.claude/agents/`.

## Checks

| Area | Command | Available from |
|---|---|---|
| Frontend | `npm run lint`, `npm run build` in `frontend/` | now |
| Frontend tests | `npm run test` in `frontend/` | item 9 (Vitest) |
| Backend | `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy .`, `uv run pytest -m "not stockfish"` in `backend/` | item 4 |
| Backend, real Stockfish | `pytest -m stockfish` in a Linux container (command below) | item 5 |
| Whole system | `docker compose up --build` | item 2 |

The tests marked `stockfish` need Linux, so on Windows they run in a container (Docker 28 or later), from the repository root. On the Windows host they fail on purpose, because the executables are missing.

```powershell
docker compose build backend; if ($?) { docker run --rm --mount "type=image,source=checkmate-backend,target=/backend-image" -v "${PWD}/backend:/project:ro" -w /project -e UV_PROJECT_ENVIRONMENT=/tmp/venv -e PYTHONDONTWRITEBYTECODE=1 ghcr.io/astral-sh/uv:0.14.0-python3.13-trixie-slim sh -c 'ln -s /backend-image/usr/local/bin/stockfish-* /usr/local/bin/ && uv run --locked pytest -m stockfish -p no:cacheprovider' }
```

## Environment

Windows 11 with PowerShell. In PowerShell `curl` is an alias of `Invoke-WebRequest`: use `curl.exe` or `Invoke-RestMethod`. Docker Desktop. Python 3.13 and the backend packages are managed with `uv`: never use `pip` directly. Node `^20.19.0` or `>=22.12.0`. Scripts that run in containers need LF line endings.

## Session summary

When a work session ends, give the author a summary in the devlog format, in English:

```
## YYYY-MM-DD · Area · Plan item(s)
**Done:** what was finished.
**Problems:** what failed or cost time, and how it was solved.
**Decisions:** if any, with their D-NN.
**AI:** what the AI agents did.
**Next:** what comes in the next session.
```
