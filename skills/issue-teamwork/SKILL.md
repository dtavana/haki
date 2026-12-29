---
name: issue-teamwork
description: Autonomous GitHub issue triage and parallel PR delivery using a 5-stage tiered multi-subagent pipeline (Triage/Architect [pro] -> Implementer [flash] -> Visual QA [flash] -> Verifier/Red-Teamer [pro] -> Fix Loop & Shipper), Jujutsu (jj), GitHub CLI (gh), isolated workspaces, and a label state machine.
---

# Issue Teamwork

Autonomously discover, triage, architect, implement, visually inspect, red-team, and submit linked Pull Requests for GitHub issues labeled `agent-ready` — separating cheap/fast execution (`flash`) from high-tier reasoning & adversarial verification (`pro`).

Supports three invocation modes:
- **Single-issue mode** (recommended for automated runners): one top-level `agy` conversation per issue/PR lifecycle, already assigned `#<num>` (and typically pre-claimed with `in-progress`). Automated runners reuse the existing conversation via `--conversation <id>` on clarification re-runs (discovered from the Antigravity link in GitHub comments/PR body, falling back to a new conversation if not found locally).
- **Batch coordinator mode** (manual invocation): polls all `agent-ready` issues up to the concurrency cap and runs the pipeline for eligible issues.
- **PR review-feedback mode**: one top-level `agy` conversation per open PR with unaddressed human review comments, following sibling `pr-feedback-prompt.md` (evaluates feedback technically, fixes valid items in an isolated `jj` workspace rooted at `<head_ref>@origin`, pushes, watches CI, and replies inline). Automated runners reuse the issue/PR lifecycle conversation via `--conversation <id>` (discovered from PR comments, PR body, or linked issue comments, falling back to a new conversation if not found locally) so implementation, clarification re-runs, review feedback, and merge-conflict rebases share context.
- **PR conflict-resolution mode**: one top-level `agy` conversation per open conflicting PR (`mergeable == "CONFLICTING"` / `dirty`), following sibling `pr-rebase-prompt.md` (rebases onto `<base_ref>@origin` in an isolated `jj` workspace, resolves conflicts oldest-first, verifies with quality gates / Visual QA / `pro` Verifier, pushes, and watches CI). Automated runners reuse the issue/PR lifecycle conversation via `--conversation <id>` (same discovery and fallback as review-feedback mode) so context carries across the full lifecycle.

## Label State Machine

| Label | Meaning | Who sets it |
| :--- | :--- | :--- |
| `agent-ready` | Issue is scoped and ready for autonomous agent pickup | Human (or after answering clarification questions) |
| `in-progress` | Agent has claimed the issue and is actively implementing it | Runner / Agent |
| `needs-clarification` | Agent posted open questions or blockers on the issue and stopped | Agent |
| `in-review` | Linked PR is open with green CI awaiting human review | Agent |

Transitions:
- Clear issue: `agent-ready` → `in-progress` → `in-review`
- Ambiguous issue during triage: `agent-ready` / `in-progress` → `needs-clarification`
- Ambiguous or stuck after 3 fix rounds: `in-progress` → `needs-clarification`
- Human answers `needs-clarification` questions on GitHub → supervised runners automatically requeue `needs-clarification` → `agent-ready` after debounce (or a human can re-apply `agent-ready`) → agent re-triages on the next cycle.

## Prerequisites & Guardrails

- Read the repository's `AGENTS.md` for stack commands, quality gates, visual verification rules, security hygiene, and the exact `gh` binary path (e.g., `/usr/local/bin/gh` on the devpod).
- Use Jujutsu (`jj`) with `--no-pager` for all VCS operations; never mutate the user's active working copy (`@`).
- Run every `jj` mutation as its own shell command and read its output for conflicts or divergence.
- Always specify `Model` explicitly on every `invoke_subagent` call so workers do not silently inherit an expensive session default.
- Hand artifacts over as files inside a per-issue or per-PR scratch directory (`/tmp/issue-teamwork/issue-<num>/` or `/tmp/issue-teamwork/pr-<pr>/`), keeping coordinator context lean.

## Agent Comment Markers

In single-account GitHub workflows where the human and agent share the same GitHub login, append a hidden HTML marker on its own last line to **every** GitHub issue comment, PR comment, and inline review reply posted by the agent:
- Standard agent comments, progress notes, `needs-clarification` questions, blocker summaries, and inline PR thread replies:
  ```markdown
  <!-- agent:issue-teamwork -->
  ```
- Final top-level PR review-feedback summary comment (advances the watermark so completed comments are never reprocessed):
  ```markdown
  <!-- agent:issue-teamwork:addressed-through=<target_ts> -->
  ```
- Final top-level PR conflict-resolution summary comment (deduplicates rebase attempts for a given `<base_sha>:<head_sha>` pair until either branch moves):
  ```markdown
  <!-- agent:issue-teamwork:rebased-onto=<base_sha>:<head_sha> -->
  ```
- Fallback/blocker comment when PR conflict resolution stops or exits without finishing (prevents retry loops on the same `<base_sha>:<head_sha>` pair):
  ```markdown
  <!-- agent:issue-teamwork:failed-rebase=<base_sha>:<head_sha> -->
  ```
*(Automated runners also ignore legacy pre-marker comments, bot accounts, blank bodies, and `PENDING` reviews.)*

## Conversation Title & Clickable Antigravity Link

Never emit bare `conversation://<id>` links in GitHub comments or PR bodies.

1. **Set the top-level conversation title on fresh runs** via `ConversationService/UpdateConversation` so it is scannable in the Antigravity sidebar (when resuming an existing issue/PR lifecycle conversation, preserve the existing lifecycle title or update cleanly to `"Issue #<num> / PR #<pr>: <short title>"` rather than overwriting it with a transient action title like `"resolve merge conflicts"`):
   ```bash
   curl -sS -X POST \
     "http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/UpdateConversation" \
     -H "Content-Type: application/json" \
     -H "Connect-Protocol-Version: 1" \
     -H "x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN" \
     -d '{"conversationId": "'"$ANTIGRAVITY_CONVERSATION_ID"'", "annotations": {"title": "Issue #<num>: <short issue title>", "tags": ["issue-teamwork"]}}'
   ```
   *(Skip cleanly if `$ANTIGRAVITY_LS_ADDRESS` or `$ANTIGRAVITY_CSRF_TOKEN` is unset.)*
2. **Build a clickable conversation link** for every GitHub comment and PR footer:
   - If the prompt provides a Remote Control URL base (e.g. `https://antigravity.google.com/r/<instance-id>?p=c%2F`), format:
     ```markdown
     [Open conversation in Antigravity](<url-base><conversation-id>)
     ```
   - Otherwise, fall back to:
     ```markdown
     [Open Antigravity](https://antigravity.google.com) (`<conversation-id>`)
     ```
   - Never read or log secret tokens from daemon state files.

## 5-Stage Tiered Multi-Subagent Pipeline

Role prompt templates live alongside this file:
- `triage-prompt.md` — Stage 1 (Triage & Architect)
- `implementer-prompt.md` — Stage 2 (Implementer)
- `visual-qa-prompt.md` — Stage 3 (Visual & Interactive E2E QA / Screenshotter)
- `verifier-prompt.md` — Stage 4 (Verifier & Red-Teamer)
- `pr-feedback-prompt.md` — PR review-feedback mode
- `pr-rebase-prompt.md` — PR conflict-resolution mode

| Stage | Role | Model Tier | Workspace | Artifact |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Triage & Architect | `pro` | `inherit` (read-only) | `brief.md` or `questions.md` |
| 2 | Implementer | `flash` | `share` (isolated from `main@origin`) | `report.md` + working-copy diff |
| 3 | Visual & Interactive E2E QA / Screenshotter *(if `frontend/**` changed)* | `flash` | Same workspace as Stage 2 | `screenshots/*.png`, `*.gif` + `visual-report.md` |
| 4 | Verifier & Red-Teamer | `pro` | Read-only on diff + PNGs | `verify-round-<n>.md` (`PASS` / `FAIL`) |
| 5 | Fix Loop & Shipper | `flash` (r1–r2) → `pro` (r3) | Same workspace as Stage 2 | PR + green CI + `in-review` |

## Coordinator Loop

1. **Identify target issue(s):**
   - **Single-issue mode:** You were invoked for one specific issue `#<num>`. Fetch its JSON (`gh issue view <num> -R <owner/repo> --json number,title,body,labels,comments`). Rename this conversation (above), ensure it has `in-progress` (removing `agent-ready` if still set), and jump straight to step 3.
   - **Batch coordinator mode:** Discover open work and PRs:
     ```bash
     gh issue list -R <owner/repo> --state open --label agent-ready --limit 30 --json number,title,body,labels,comments
     gh issue list -R <owner/repo> --state open --label in-progress --limit 30 --json number,title,labels
     gh pr list -R <owner/repo> --state open --limit 50 --json number,title,body,headRefName,isDraft
     ```
     Enforce concurrency cap (**2** parallel issues by default). Skip any issue that already has `in-progress` or an open linked PR (matching `Closes #<num>`, `Fixes #<num>`, `Resolves #<num>`, `#<num>` word boundary in title/body, or head branch prefix `issue-<num>-`). If `slots <= 0` or no eligible `agent-ready` issues remain, stop quietly with no chat noise.
2. **Claim issue & post mandatory "Starting work" comment:**
   - Ensure labels reflect `in-progress` (`gh issue edit <num> -R <owner/repo> --remove-label agent-ready --add-label in-progress`).
   - **Always post a brief "Starting work" comment** on the GitHub issue right away so the reviewer has a clickable link to watch progress live:
     ```bash
     gh issue comment <num> -R <owner/repo> --body "Starting work on #<num> (triage & architecture → implementation → verification).

     <clickable Antigravity link>

     <!-- agent:issue-teamwork -->"
     ```
   - *(In single-issue mode, run this immediately after renaming the conversation so the link is posted before Stage 1 begins.)*
3. **Create per-issue scratch dir:** `/tmp/issue-teamwork/issue-<num>/` (and `screenshots/` inside it). Save the issue JSON to `issue.json`.
4. **Stage 1 — Triage & Architect (`Model: "pro"`, `Workspace: "inherit"`):**
   - Dispatch using `triage-prompt.md` with `issue.json` and path to `AGENTS.md`.
   - If the architect returns `NEEDS_CLARIFICATION`:
     - Post the numbered questions from `questions.md` on the GitHub issue with the clickable Antigravity link, ending with `<!-- agent:issue-teamwork -->`, and ask the human to reply (which auto-requeues under supervised runners) or re-add `agent-ready`.
     - Swap labels: `gh issue edit <num> -R <owner/repo> --remove-label agent-ready --remove-label in-progress --add-label needs-clarification`.
     - Do **not** spam chat unless explicitly requested.
   - If the architect returns `READY` with `brief.md`: continue to Stage 2.
5. **Stage 2 — Implementer (`Model: "flash"`):**
   - **Workspace isolation:** For `JJ_Git` repositories, `invoke_subagent(Workspace: "share")` is unsupported. Check `jj --no-pager workspace list` first; if a stale `issue-<num>-ws` exists from an interrupted prior run, forget it (`jj --no-pager workspace forget issue-<num>-ws` as its own command) and `rm -rf /tmp/issue-teamwork/issue-<num>/ws`. Then run each `jj` mutation as its own command:
     1. `jj --no-pager git fetch`
     2. `jj --no-pager workspace add --name issue-<num>-ws -r main@origin /tmp/issue-teamwork/issue-<num>/ws`
     Pass `<workspace_path>` (`/tmp/issue-teamwork/issue-<num>/ws`) to Stage 2 with `Workspace: "inherit"`. (For non-`JJ_Git` repos where `share` is supported, use `Workspace: "share"` directly.)
   - Dispatch using `implementer-prompt.md`, pointing strictly to `brief.md`, `report.md`, `AGENTS.md`, and `<workspace_path>` when pre-created.
   - Record the implementer's `conversationId` so fix rounds 1–2 can resume it via `send_message`.
   - Implementer starts from `main@origin`, implements strictly from `brief.md`, writes tests, runs every applicable quality gate in `AGENTS.md`, writes `report.md`, and returns status (`DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, `BLOCKED`). It never self-approves or spawns subagents.
   - If `BLOCKED` or `NEEDS_CONTEXT`: post the blocker/questions + clickable Antigravity link (ending with `<!-- agent:issue-teamwork -->`) on the issue and swap `in-progress` → `needs-clarification`.
6. **Stage 3 — Visual & Interactive E2E QA / Screenshotter (`Model: "flash"`, conditional on `frontend/**`):**
   - Check the diff file list; if any `frontend/**` file changed (or `brief.md` lists UI states or interactive E2E scenarios), dispatch `visual-qa-prompt.md` against the Stage 2 workspace path.
   - Uses mocked `/api/**` + fake placeholder data only (never real credentials/IPs), runs the required interactive Playwright E2E scenarios (asserting DOM/network invariants under realistic latency and concurrent SSE events where applicable), records interactive E2E flows to `.gif` alongside PNGs for every required UI state, and writes `visual-report.md` with E2E pass/fail results and exact PNG/GIF paths.
7. **Stage 4 — Verifier & Red-Teamer (`Model: "pro"`, read-only):**
   - Dispatch a fresh adversarial verifier using `verifier-prompt.md` with `issue.json`, `brief.md`, `report.md`, the Stage 2 workspace diff command (`jj --no-pager diff --git`), and all PNG paths (the verifier must open every PNG with `read_file`).
   - Checks: (a) spec compliance vs. issue + brief, (b) security/red-team/edge cases (SSRF, write-only secrets, credential hygiene, error states, regressions), (c) visual QA (layout, contrast, clipping, overflow, blank renders).
   - Writes `verify-round-<n>.md` ending with `VERDICT: PASS` or `VERDICT: FAIL` plus numbered blocking defects.
8. **Stage 5 — Fix Loop & Shipper:**
   - **On `FAIL`:**
     - Rounds 1–2: resume the Stage 2 Implementer via `send_message` with the path to `verify-round-<n>.md`.
     - Round 3 (escalation): dispatch a **fresh `pro` Implementer** against the same workspace with `brief.md` + `verify-round-2.md`.
     - After each fix, re-run applicable quality gates + Stage 3 Visual QA (if UI changed), then re-run a fresh Stage 4 `pro` Verifier.
     - If still `FAIL` after 3 rounds: post a concise blocker summary referencing the remaining defects + clickable Antigravity link (ending with `<!-- agent:issue-teamwork -->`) on the GitHub issue, swap `in-progress` → `needs-clarification`, clean up any temporary workspace, and stop.
   - **On `PASS`:**
     - In the Stage 2 workspace:
       1. If `frontend/**` changed, publish the inspected PNGs and GIFs to the orphan `pr-assets` branch per `AGENTS.md` Section 3 (clean empty temp `jj` workspace rooted at `pr-assets@origin`).
       2. Describe `@`, create and push bookmark `issue-<num>-<short-slug>`.
       3. Open PR as a **draft** via `gh pr create --draft -R <owner/repo> --head issue-<num>-<short-slug>` with `Closes #<num>`, summary, verification results, `## Screenshots` (embedding both PNGs and GIFs if UI changed), and the clickable Antigravity link. (Fall back to `gh api -X POST repos/<owner>/<repo>/pulls` with `-f draft=true` if GraphQL writes fail.)
       4. Watch CI via `gh pr checks <pr-num> -R <owner/repo> --watch`; fix any CI failures and re-verify before continuing.
       5. Wait for live PR preview (when available): if `/usr/local/bin/devpod-pr-previews` is executable and `${PR_PREVIEWS_ENABLED:-true}` is `true`, run `/usr/local/bin/devpod-pr-previews --once --pr <pr-num> --wait` so the preview pod is deployed, verified accessible (`/api/health` HTTP `200`), and its URL is commented on the PR **before** marking ready for review. If preview deployment or health check fails, report the failure rather than silently marking ready without a working preview.
       6. Mark the PR ready for review (`gh pr ready <pr-num> -R <owner/repo>`) and swap issue labels: `gh issue edit <num> -R <owner/repo> --remove-label in-progress --add-label in-review`.
       7. Forget/remove any temporary `jj` workspace and scratch dir `/tmp/issue-teamwork/issue-<num>/`.
