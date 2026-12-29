---
name: issue-teamwork
description: Autonomous GitHub issue triage and parallel PR delivery using a 5-stage tiered multi-subagent pipeline (Triage/Architect [pro] -> Implementer [flash] -> Visual QA [flash] -> Verifier/Red-Teamer [pro] -> Fix Loop & Shipper), Jujutsu (jj), GitHub CLI (gh), isolated workspaces, and a label state machine.
---

# Issue Teamwork

Autonomously discover, triage, architect, implement, visually inspect, red-team, and submit linked Pull Requests for GitHub issues labeled `agent-ready` — separating cheap/fast execution (`flash`) from high-tier reasoning & adversarial verification (`pro`).

## Label State Machine

| Label | Meaning | Who sets it |
| :--- | :--- | :--- |
| `agent-ready` | Issue is scoped and ready for autonomous agent pickup | Human (or after answering clarification questions) |
| `in-progress` | Agent has claimed the issue and is actively implementing it | Agent |
| `needs-clarification` | Agent posted open questions or blockers on the issue and stopped | Agent |
| `in-review` | Linked PR is open with green CI awaiting human review | Agent |

Transitions:
- Clear issue: `agent-ready` → `in-progress` → `in-review`
- Ambiguous issue during triage: `agent-ready` → `needs-clarification`
- Ambiguous or stuck after 3 fix rounds: `in-progress` → `needs-clarification`
- Human answers questions and re-applies `agent-ready` → agent re-triages on the next cycle.

## Prerequisites & Guardrails

- Read the repository's `AGENTS.md` for stack commands, quality gates, visual verification rules, security hygiene, and the exact `gh` binary path (e.g., `/usr/local/bin/gh` on the devpod).
- Use Jujutsu (`jj`) with `--no-pager` for all VCS operations; never mutate the user's active working copy (`@`).
- Run every `jj` mutation as its own shell command and read its output for conflicts or divergence.
- Always specify `Model` explicitly on every `invoke_subagent` call so workers do not silently inherit an expensive session default.
- Hand artifacts over as files inside a per-issue scratch directory (`/tmp/issue-teamwork/issue-<num>/`), keeping coordinator context lean.
- Include the Jetski conversation reference in GitHub comments and PR footers:
  ```markdown
  Conversation: `conversation://<conversation-id>`
  ```

## 5-Stage Tiered Multi-Subagent Pipeline

Role prompt templates live alongside this file:
- `triage-prompt.md` — Stage 1 (Triage & Architect)
- `implementer-prompt.md` — Stage 2 (Implementer)
- `visual-qa-prompt.md` — Stage 3 (Visual QA / Screenshotter)
- `verifier-prompt.md` — Stage 4 (Verifier & Red-Teamer)

| Stage | Role | Model Tier | Workspace | Artifact |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Triage & Architect | `pro` | `inherit` (read-only) | `brief.md` or `questions.md` |
| 2 | Implementer | `flash` | `share` (isolated from `main@origin`) | `report.md` + working-copy diff |
| 3 | Visual QA / Screenshotter *(if `frontend/**` changed)* | `flash` | Same workspace as Stage 2 | `screenshots/*.png` + `visual-report.md` |
| 4 | Verifier & Red-Teamer | `pro` | Read-only on diff + PNGs | `verify-round-<n>.md` (`PASS` / `FAIL`) |
| 5 | Fix Loop & Shipper | `flash` (r1–r2) → `pro` (r3) | Same workspace as Stage 2 | PR + green CI + `in-review` |

## Coordinator Loop

1. **Discover eligible work & open PRs:**
   ```bash
   gh issue list -R <owner/repo> --state open --label agent-ready --limit 30 --json number,title,body,labels,comments
   gh issue list -R <owner/repo> --state open --label in-progress --limit 30 --json number,title,labels
   gh pr list -R <owner/repo> --state open --limit 50 --json number,title,body,headRefName,isDraft
   ```
2. **Duplicate-work & concurrency guard:**
   - Default concurrency cap: **2** parallel issues at a time (override only if explicitly configured).
   - Skip any issue that already has an open linked PR (matching `Closes #<num>`, `Fixes #<num>`, `Resolves #<num>`, `#<num>` in title/body, or head branch prefix `issue-<num>-`).
   - Compute available slots: `slots = max_concurrency - count(in-progress)`. If `slots <= 0` or no `agent-ready` issues remain, stop quietly with no chat noise.
3. **Create per-issue scratch dir:** `/tmp/issue-teamwork/issue-<num>/` (and `screenshots/` inside it).
4. **Stage 1 — Triage & Architect (`Model: "pro"`, `Workspace: "inherit"`):**
   - Dispatch using `triage-prompt.md` with the issue JSON (body + comments) and path to `AGENTS.md`.
   - If the architect returns `NEEDS_CLARIFICATION`:
     - Post the numbered questions from `questions.md` on the GitHub issue with ``Conversation: `conversation://<coordinator-conversation-id>` `` and ask the human to reply and re-add `agent-ready`.
     - Swap labels: `gh issue edit <num> -R <owner/repo> --remove-label agent-ready --add-label needs-clarification`.
     - Do **not** spam the chat unless explicitly requested.
   - If the architect returns `READY` with `brief.md`:
     - Claim the issue immediately before coding: `gh issue edit <num> -R <owner/repo> --remove-label agent-ready --add-label in-progress`.
     - Optionally post a brief "Starting work" comment linking `conversation://<coordinator-conversation-id>`.
5. **Stage 2 — Implementer (`Model: "flash"`, `Workspace: "share"`):**
   - Dispatch using `implementer-prompt.md`, pointing strictly to `brief.md`, `report.md`, and `AGENTS.md`.
   - Record the implementer's `conversationId` so fix rounds 1–2 can resume it via `send_message`.
   - Implementer starts from `main@origin`, implements strictly from `brief.md`, writes tests, runs every applicable quality gate in `AGENTS.md`, writes `report.md`, and returns status (`DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, `BLOCKED`). It never self-approves or spawns subagents.
   - If `BLOCKED` or `NEEDS_CONTEXT`: post the blocker/questions + `conversation://<id>` on the issue and swap `in-progress` → `needs-clarification`.
6. **Stage 3 — Visual QA / Screenshotter (`Model: "flash"`, conditional on `frontend/**`):**
   - Check the diff file list; if any `frontend/**` file changed (or `brief.md` lists UI states), dispatch `visual-qa-prompt.md` against the Stage 2 workspace path.
   - Uses mocked `/api/**` + fake placeholder data only (never real credentials/IPs), captures Playwright PNGs for every required UI state, and writes `visual-report.md` listing exact PNG paths.
7. **Stage 4 — Verifier & Red-Teamer (`Model: "pro"`, read-only):**
   - Dispatch a fresh adversarial verifier using `verifier-prompt.md` with the issue text, `brief.md`, `report.md`, the Stage 2 workspace diff command (`jj --no-pager diff --git`), and all PNG paths (the verifier must open every PNG with `read_file`).
   - Checks: (a) spec compliance vs. issue + brief, (b) security/red-team/edge cases (SSRF, write-only secrets, credential hygiene, error states, regressions), (c) visual QA (layout, contrast, clipping, overflow, blank renders).
   - Writes `verify-round-<n>.md` ending with `VERDICT: PASS` or `VERDICT: FAIL` plus numbered blocking defects.
8. **Stage 5 — Fix Loop & Shipper:**
   - **On `FAIL`:**
     - Rounds 1–2: resume the Stage 2 Implementer via `send_message` with the path to `verify-round-<n>.md`.
     - Round 3 (escalation): dispatch a **fresh `pro` Implementer** against the same workspace with `brief.md` + `verify-round-2.md`.
     - After each fix, re-run applicable quality gates + Stage 3 Visual QA (if UI changed), then re-run a fresh Stage 4 `pro` Verifier.
     - If still `FAIL` after 3 rounds: post a concise blocker summary referencing the remaining defects + ``Conversation: `conversation://<coordinator-conversation-id>` `` on the GitHub issue, swap `in-progress` → `needs-clarification`, clean up any temporary workspace, and stop.
   - **On `PASS`:**
     - Instruct the shipping worker (or run in the Stage 2 workspace):
       1. If `frontend/**` changed, publish the inspected PNGs to the orphan `pr-assets` branch per `AGENTS.md` Section 3 (clean empty temp `jj` workspace rooted at `pr-assets@origin`).
       2. Describe `@`, create and push bookmark `issue-<num>-<short-slug>`.
       3. Open PR via `gh pr create -R <owner/repo> --head issue-<num>-<short-slug>` with `Closes #<num>`, summary, verification results, `## Screenshots` (if UI changed), and ``Conversation: `conversation://<implementer-or-coordinator-id>` ``. (Fall back to `gh api -X POST repos/<owner>/<repo>/pulls` if GraphQL writes fail.)
       4. Watch CI via `gh pr checks <pr-num> -R <owner/repo> --watch`; fix any CI failures and re-verify before finishing.
       5. Swap issue labels: `gh issue edit <num> -R <owner/repo> --remove-label in-progress --add-label in-review`.
       6. Forget/remove any temporary `jj` workspace and scratch dir `/tmp/issue-teamwork/issue-<num>/`.

## Devpod Automation Runner

`scripts/issue-teamwork-daemon.sh` provides a persistent, conversation-independent loop for always-on hosts (like the k3s devpod where `agy` CLI does not run `sidecar.json`):
- Uses `flock` so only one instance runs.
- Performs a zero-token `gh` pre-check before invoking `agy`.
- Spawns a fresh headless `agy -p --server --project <id> --mode auto` conversation only when `agent-ready > 0` and `in-progress < MAX_CONCURRENCY`.
- Supports `--once` for testing/cron integration.
