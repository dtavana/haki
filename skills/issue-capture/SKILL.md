---
name: issue-capture
description: >-
  Use when the user wants to quickly log, file, track, or capture a new GitHub
  issue, bug, feature idea, or backlog item from a brief thought — whether in a
  project workspace or a general inbox conversation.
---

# Issue Capture

Turn brief, half-formed thoughts into clean, duplicate-free, grounded GitHub issues with minimal back-and-forth. Prompt the user *only* when required information is missing or ambiguous.

**REQUIRED SUB-SKILL:** Follow `github` skill conventions for `gh` auth, flags, and REST fallback on GraphQL `HTTP 403` (and any repo `AGENTS.md` override such as `/usr/local/bin/gh`).

## Required Information Gate

Before running `gh issue create`, verify these four slots. Infer whatever is clear from the workspace or prompt; if any required slot is missing or ambiguous, ask **one concise batched question** (use `ask_question` for clear choices, or a short bulleted list) and wait for the answer:

| Slot | Infer when possible | Prompt when missing |
|---|---|---|
| **Target repo (`owner/repo`)** | Active workspace remote / `AGENTS.md` | General/inbox conversation or multiple candidate repos |
| **Problem & desired outcome** | Clear bug/feature + obvious goal | Vague symptom ("X is noisy") or unclear desired behavior / acceptance criteria |
| **Type & labels** | Match existing repo labels (`bug`, `enhancement`, domain tags) | Unclear bug vs. enhancement or priority/tier label |
| **Autonomous pickup (`agent-ready`)** | Only applies if repo has an `agent-ready` label | If clearly scoped and user didn't specify, ask whether to add `agent-ready`; if open design decisions remain, leave it off and note why |

## Pre-Flight Checks (Always Run Before Filing)

Run these read-only checks in parallel once the target repo is known — even if the user says "make it quick":

1. **Duplicate check:**
   ```bash
   gh issue list -R <owner/repo> --state open --limit 50 --json number,title,labels
   ```
   If an open issue already covers the same topic, **stop and ask** whether to comment on/update that issue or file a separate one.
2. **Label & title convention check:**
   ```bash
   gh label list -R <owner/repo> --limit 50
   ```
   Use only labels that exist in the repo, and match the repo's title style (e.g., `feat(scope): ...` / `fix(scope): ...` when used).
3. **Light codebase grounding (when inside the repo):**
   Run 1–2 quick searches/reads to cite real files or symbols (e.g., enums, components, routes) so the issue is immediately actionable. Skip if not in a local checkout.

## Filing Contract

1. State briefly what you are about to create (repo, title, labels), then run `gh issue create -R <owner/repo> --title "..." --label ... --body "..."`.
2. Keep the body structured and concise:
   - `## Problem` (or `## Context`)
   - `## Desired Behavior` (or `## Design Options` if a decision is open)
   - `## Scope / References` (real file paths/symbols when grounded)
3. Reply with the resulting issue URL, title, and labels in 1–2 lines.

## Common Mistakes

- **Skipping the duplicate check under speed pressure ("make it quick"):** Always list/search open issues first.
- **Guessing missing repo or requirements:** Ask one focused batched question instead of filing a vague or misplaced issue.
- **Over-interrogating:** Ask only for missing load-bearing info (1–3 questions max), not exhaustive specs.
- **Label errors:** Never invent labels not returned by `gh label list`; never add `agent-ready` when key design choices are still open.
