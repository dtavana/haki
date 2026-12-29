---
name: issue-teamwork
description: Autonomous GitHub issue triage and parallel PR delivery using Jujutsu (jj), GitHub CLI (gh), isolated workspaces, and a label state machine (agent-ready -> in-progress / needs-clarification -> in-review).
---

# Issue Teamwork

Autonomously discover, triage, clarify, implement, verify, and submit linked Pull Requests for GitHub issues labeled `agent-ready`.

## Label State Machine

| Label | Meaning | Who sets it |
| :--- | :--- | :--- |
| `agent-ready` | Issue is scoped and ready for autonomous agent pickup | Human (or after answering clarification questions) |
| `in-progress` | Agent has claimed the issue and is actively implementing it | Agent |
| `needs-clarification` | Agent posted open questions on the issue and stopped | Agent |
| `in-review` | Linked PR is open with green CI awaiting human review | Agent |

Transitions:
- Clear issue: `agent-ready` → `in-progress` → `in-review`
- Ambiguous issue during triage: `agent-ready` → `needs-clarification`
- Ambiguous issue discovered mid-implementation: `in-progress` → `needs-clarification`
- Human answers questions and re-applies `agent-ready` → agent re-triages on the next cycle.

## Prerequisites

- Check the repository's `AGENTS.md` (or equivalent contributor docs) for stack-specific commands, quality gates, visual verification requirements, and the exact `gh` binary path (e.g., `/usr/local/bin/gh` when required by the environment).
- Use Jujutsu (`jj`) with `--no-pager` for all VCS operations; never mutate the user's active working copy (`@`).
- Include the Jetski conversation reference in GitHub comments and PR footers using the active conversation ID (`$ANTIGRAVITY_CONVERSATION_ID` or the worker's own conversation ID):
  ```markdown
  Conversation: `conversation://<conversation-id>`
  ```

## Coordinator Loop

1. **Discover eligible work & open PRs:**
   ```bash
   gh issue list -R <owner/repo> --state open --label agent-ready --limit 30 --json number,title,body,labels,comments
   gh issue list -R <owner/repo> --state open --label in-progress --limit 30 --json number,title,labels
   gh pr list -R <owner/repo> --state open --limit 50 --json number,title,body,headRefName,isDraft
   ```
2. **Duplicate-work & concurrency guard:**
   - Default concurrency cap: **2** parallel issues at a time (override only if explicitly configured by the caller).
   - Skip any issue that already has an open linked PR (matching `Closes #<num>`, `Fixes #<num>`, `Resolves #<num>`, `#<num>` in the PR body/title, or branch prefix `issue-<num>-`).
   - Compute available slots: `slots = max_concurrency - count(in-progress)`. If `slots <= 0` or no `agent-ready` issues remain, stop quietly without posting status noise.
3. **Triage each candidate (up to available slots):**
   Read the full issue body **and** all comments (including any prior `needs-clarification` Q&A). Check for:
   - Missing acceptance criteria or unclear scope boundaries.
   - Ambiguous UX, data model, or API contracts.
   - Unresolved design trade-offs that cannot be inferred cleanly from the codebase or `AGENTS.md`.
   - Dependencies on unmerged PRs or other open issues.
4. **Clarification protocol (when unsure):**
   - Do **not** guess at major product/architecture decisions.
   - Post a concise, numbered list of specific questions (with recommended defaults where helpful) directly on the GitHub issue:
     ```bash
     gh issue comment <num> -R <owner/repo> --body "<numbered questions>

     Please reply here and re-add \`agent-ready\` once these are resolved.

     Conversation: \`conversation://<conversation-id>\`"
     ```
   - Swap labels:
     ```bash
     gh issue edit <num> -R <owner/repo> --remove-label agent-ready --add-label needs-clarification
     ```
   - Do **not** spam the chat with the question unless the user explicitly asked to be notified in chat.
5. **Claim & dispatch clear issues in parallel ("Teamwork"):**
   - Claim the issue immediately before spawning a worker so concurrent runs never double-pick it:
     ```bash
     gh issue edit <num> -R <owner/repo> --remove-label agent-ready --add-label in-progress
     ```
   - Optionally post a brief "Starting work" comment linking `conversation://<conversation-id>`.
   - Dispatch each claimed issue to an independent worker subagent via `invoke_subagent` with `Workspace: "share"` (or instruct the worker to create a dedicated temporary `jj` workspace rooted at `main@origin` and forget/delete it on completion). Never share a working copy across concurrent workers or touch the user's active `@`.

## Worker Protocol (Per Issue)

Each worker handles exactly one issue (`#<num>`):

1. **Read repo instructions:** Read `AGENTS.md` (and any referenced docs) before editing.
2. **Isolate from `main@origin`:**
   ```bash
   jj --no-pager git fetch
   jj --no-pager new main@origin -m "<type>(<scope>): <concise summary>"
   ```
   *(If using a temporary `jj` workspace instead of `Workspace: "share"`, create it with `jj --no-pager workspace add --name issue-<num>-ws -r main@origin /tmp/issue-<num>-ws` and work inside `/tmp/issue-<num>-ws`.)*
   Run each `jj` mutation as its own shell call and inspect its output for conflicts or divergence.
3. **Implement & handle mid-implementation ambiguity:**
   - Keep changes strictly scoped to issue `#<num>`.
   - If you hit an unforeseen ambiguity or blocker requiring human input: post the numbered questions + ``Conversation: `conversation://<worker-conversation-id>` `` on the issue, swap `in-progress` → `needs-clarification`, clean up any temporary workspace, and stop.
4. **Verify locally:**
   - Run every required backend/frontend lint, format, typecheck, test, and build gate specified in `AGENTS.md`.
   - For UI changes, follow the repository's screenshot/visual verification standard (placeholder data only, visually inspect every PNG, publish to `pr-assets` if configured).
5. **Publish bookmark & open linked PR:**
   - Create and push a dedicated bookmark:
     ```bash
     jj --no-pager describe -m "<type>(<scope>): <concise summary>"
     jj --no-pager bookmark create issue-<num>-<short-slug> -r @
     jj --no-pager git push --bookmark issue-<num>-<short-slug>
     ```
   - Open the PR with an explicit `--head`, a closing keyword so GitHub auto-links and auto-closes the issue on merge, and the Jetski conversation reference:
     ```bash
     gh pr create -R <owner/repo> --head issue-<num>-<short-slug> --title "<type>(<scope>): <concise summary>" --body "Closes #<num>

     ## Summary
     <concise summary of changes and verification>

     Conversation: \`conversation://<worker-conversation-id>\`"
     ```
     *(If `gh pr create` fails on deprecated GraphQL fields or read-only GraphQL egress, fall back to `gh api -X POST repos/<owner>/<repo>/pulls`.)*
6. **Watch CI & resolve failures:**
   - Monitor checks with `gh pr checks <pr-num> -R <owner/repo> --watch`.
   - Fix any failures on `@`, re-run local gates, push the updated bookmark, and re-watch CI until green.
7. **Transition label & clean up:**
   - Swap labels on the issue:
     ```bash
     gh issue edit <num> -R <owner/repo> --remove-label in-progress --add-label in-review
     ```
   - If you created a temporary `jj` workspace, forget and remove it (`jj --no-pager workspace forget issue-<num>-ws && rm -rf /tmp/issue-<num>-ws`).
   - Return the PR URL, CI status, and worker conversation ID to the coordinator.
