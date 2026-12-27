---
name: session-close
description: Close a CheckMate work session. Checks the Definition of Done of the items worked on, writes the devlog entry, updates the plan status in docs/requirements.md and tells the author what to commit and which items to tick in the control panel.
---

# Close a work session

## 1. Gather

From the session, list: the plan items worked on, what was finished, problems and how they were solved, decisions taken (with their D-NN), what the AI agents did, and what comes next.

## 2. Check the Definition of Done

For each item (section 12.3 of `docs/requirements.md`):

1. Its requirements are implemented as written.
2. Each Must requirement has its automated test or demonstration scenario.
3. Lint, build and tests pass.
4. The `reviewer` agent found nothing blocking.
5. The documentation is up to date (requirements, decision, devlog).
6. The author has reviewed the diff.

An item that fails a point is not done: say which point and leave it pending.

## 3. Update the plan

In section 16 of `docs/requirements.md`, change the status of each item that is done from ⬜ to ✅. This does not raise the version of the document.

If a phase closes, remind the author to create its tag (`v0-spike` after item 8, `v1-core` after item 21, `v1-complete` after item 30).

## 4. Write the devlog entry

Add it at the top of `docs/devlog.md`, under the template, most recent first:

```
## YYYY-MM-DD · Area · Plan item(s)
**Done:** what was finished.
**Problems:** what failed or cost time, and how it was solved.
**Decisions:** D-NN in [decisions.md](decisions.md), or "none".
**AI:** what the AI agents did (which agents, for what).
**Next:** what comes in the next session.
```

## 5. Tell the author

In Spanish, briefly:

- What was done, and which items are now done.
- The items to tick in the control panel ("CheckMate — Panel TFG"): their numbers.
- What to commit, with a suggested commit message in English.
- What comes next.
