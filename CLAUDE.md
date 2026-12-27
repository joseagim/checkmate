@AGENTS.md

# Claude Code in this repository

Open the repository root (`checkmate/`) in VS Code, so that `.claude/settings.json` applies. That file blocks every edit under `engine/` and every `git commit` and `git push`, for the main session and for every agent.

## Agents

Delegate each part of the work to the agent of its area. The agents start without this conversation: give each one the plan item, the requirement IDs and any decision the author took in the session.

| Agent | Delegate when |
|---|---|
| `frontend` | Screens, components, styles, translations, browser-side chess logic |
| `backend` | Endpoints, business logic, security, persistence, migrations, engine integration |
| `tester` | Writing and running tests, reproducing a bug |
| `reviewer` | Reviewing every change against the requirements before it goes to the author |
| `security` | Looking for vulnerabilities, after `reviewer`, in items 6, 13, 14, 17, 20 and 21 and in deployment changes |
| `engine-mentor` | Anything about the author's C++ engine in `engine/`: review, explanations, debugging, perft |
| `devops` | Dockerfiles, Compose, `.gitattributes`, CI, deployment |
| `docs` | Any change to the requirements, a decision, the devlog, README, AGENTS.md, CLAUDE.md or `.claude/` |
| `design` | Stitch prompts for the screens (item 11) |

## Skills

`requirements-change` (change the requirements), `session-close` (close a work session), `uci` (engine protocol), `api-conventions` (API rules), `stitch-prompts` (design prompts). The agents preload the ones they need; the author can also run them with `/<name>`.

## Workflow for a plan item

1. The author names the item. Enter plan mode, read its requirements in `docs/requirements.md` (sections 5 to 16) and propose a plan: which agents, in which order, which requirement IDs each covers.
2. After the author approves, delegate the implementation (`frontend`, `backend`, `devops`), then `tester`, then `reviewer`, and then `security` in its items.
3. If `reviewer` reports blocking findings, or `security` Critical or High ones, send them back to the implementing agent, then review again.
4. Report to the author: what changed, which requirement IDs are covered, the results of lint, build and tests, and anything pending. The author reviews the diff and commits.
5. At the end of the session, run `session-close` through the `docs` agent.

## Rules for the main session

- Requirements first: if the author asks for something that changes `docs/requirements.md`, the `docs` agent applies the change with `requirements-change` before any code changes.
- Never implement anything in `engine/`. Questions about the engine go to `engine-mentor`.
- Do not mark an item done until its Definition of Done (section 12.3 of the requirements) holds.
