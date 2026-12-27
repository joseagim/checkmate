---
name: requirements-change
description: Procedure to change docs/requirements.md (CheckMate's single source of truth) and everything that depends on it. Use whenever a feature, requirement, priority, the stack, the API, the data model, the plan or the rules for AI agents change.
---

# Change the requirements

Follow every step, in order. The procedure comes from section 18 of `docs/requirements.md`.

## 1. Understand the change

Write down in one or two sentences what changes and why, and who decided it (the author decides). If the request is ambiguous, ask before editing.

## 2. Find everything it touches

Search the document for the IDs and the topic of the change. Check each of these places:

- Use cases (section 3) and feature map (section 4).
- Functional requirements (section 5).
- Interface: routes and screens (section 6).
- API: endpoints, request rules, response objects, errors, WebSocket (section 7).
- Data model (section 9).
- Non-functional requirements (section 10).
- Technology, dependencies and licences, configuration, code organisation (section 11).
- Testing, CI, Definition of Done (section 12).
- AI agents and skills (section 13).
- Acceptance criteria (section 14), scope (section 15), plan and cut order (section 16), risks (section 17).

## 3. Edit

- Change the affected rows in place. Keep each requirement checkable: a concrete value, not "fast" or "several".
- New requirements get the next free number of their prefix. IDs are never reused or renumbered.
- A dropped requirement keeps its row with the text *Removed: <reason>*.
- Every requirement keeps its priority and item columns.
- No open questions: if a value can only be confirmed by trying it, write the value and the item where it is validated.
- A new dependency or dataset needs its licence checked and a row in section 11.5.

## 4. Record the decision

If the change takes or changes a decision, add an entry at the end of `docs/decisions.md`:

```
### D-NN · Title
**Decision:** what was decided.
**Alternative(s):** what else was considered.
**Reason:** why.
```

Reference the new D-NN wherever the requirements mention the decision.

## 5. Version and history

- Patch (1.x.Y): wording, typos, links.
- Minor (1.Y): new or changed requirements within the scope.
- Major (X.0): changes of scope or priorities.

Ticking an item's status in section 16 is not a change of the document and does not raise the version.

Update the version line at the top and add a row to the history in section 18.2: version, date, what changed, decisions.

## 6. Dependent files

- If the rules for AI agents changed: update `AGENTS.md`, `CLAUDE.md`, `.claude/agents/` and `.claude/skills/` in the same change.
- If the README mentions what changed (features, stack, credits), update it.

## 7. Check

- Every ID mentioned exists, and no ID is defined twice.
- Every internal link (`#section-anchor`) points to an existing heading.
- No section contradicts another.

## 8. Report

Tell the author: the new version, the IDs added, changed or removed, the decision recorded, the other files touched, and that the change goes in the next commit and in the devlog entry of the session.
