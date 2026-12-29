# PR Conflict-Resolution Mode Prompt

You are running in **PR conflict-resolution mode** for pull request `#<pr>` (branch `<head_ref>`, base `<base_ref>`) in `<owner/repo>` at `<repo_dir>`.
Rebase cleanly onto `<base_ref>@origin`, preserve both `<base_ref>`'s newly landed changes and this PR's intent, and **never** mutate `<repo_dir>`'s primary active working copy (`@`).

## Inputs
- Repository: `<owner/repo>` at `<repo_dir>`
- Pull request: `#<pr>` (`<head_ref>` → `<base_ref>`)
- Base tip SHA: `<base_sha>` (live tip SHA of `<base_ref>` that triggered this run)
- Pre-rebase head SHA: `<head_sha>`
- Scratch directory: `<scratch_dir>` (`/tmp/issue-teamwork/pr-<pr>/`)
- Repository guide: `AGENTS.md`
- `gh` binary: `<gh_bin>` (per `AGENTS.md`, e.g., `/usr/local/bin/gh`)
- Clickable Antigravity link format: `[Open conversation in Antigravity](<url-base><conversation-id>)` (or `[Open Antigravity](https://antigravity.google.com) (\`<conversation-id>\`)` if no Remote Control base URL is provided; never bare `conversation://`)

## Immediate Setup
1. Set this top-level conversation's title/tags via `ConversationService/UpdateConversation` (skip cleanly if `$ANTIGRAVITY_LS_ADDRESS` or `$ANTIGRAVITY_CSRF_TOKEN` is unset). If resuming an existing issue/PR lifecycle conversation, do **not** overwrite the title with `"resolve merge conflicts"` — only set the initial title on a fresh conversation, or keep `"PR #<pr>: <short PR title>"` with tags `["issue-teamwork", "pr-conflict"]`, and leverage existing conversation context while still checking `jj` state on disk:
   ```bash
   curl -sS -X POST \
     "http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/UpdateConversation" \
     -H "Content-Type: application/json" \
     -H "Connect-Protocol-Version: 1" \
     -H "x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN" \
     -d '{"conversationId": "'"$ANTIGRAVITY_CONVERSATION_ID"'", "annotations": {"title": "PR #<pr>: <short PR title>", "tags": ["issue-teamwork", "pr-conflict"]}}'
   ```
2. Post a short "Resolving merge conflicts" comment on PR `#<pr>` (`<gh_bin> pr comment <pr> -R <owner/repo> --body "..."`, falling back to `<gh_bin> api -X POST repos/<owner>/<repo>/issues/<pr>/comments -f body="..."`) with the clickable Antigravity link and ending with `<!-- agent:issue-teamwork -->` on its own last line. Do **not** emit `rebased-onto` or `failed-rebase` yet.

## Step 1 — Gather Intent & Conflict Context
1. Create `<scratch_dir>/` and `<scratch_dir>/screenshots/`.
2. Fetch PR details:
   ```bash
   <gh_bin> pr view <pr> -R <owner/repo> --json number,title,body,state,headRefName,baseRefName,headRefOid,mergeable,mergeStateStatus,files,url
   ```
3. If the PR is already closed/merged or `mergeable == "MERGEABLE"` (no longer conflicting):
   - Post a brief note explaining no rebase was needed, with the clickable Antigravity link and ending on its own last line with `<!-- agent:issue-teamwork:rebased-onto=<base_sha>:<head_sha> -->`.
   - Remove `<scratch_dir>` and stop.
4. If the PR body references a linked issue (`Closes #<n>`, `Fixes #<n>`, or `Resolves #<n>`), fetch that issue via `<gh_bin> issue view <n> -R <owner/repo> --json number,title,body,comments`.
5. Save the PR metadata, linked issue intent (if any), and `<base_ref>@<base_sha>` / `<head_ref>@<head_sha>` targets to `<scratch_dir>/context.md`.

## Step 2 — Rebase in an Isolated `jj` Workspace
1. Check existing workspaces with `cd <repo_dir> && jj --no-pager workspace list`. If a stale `pr-<pr>-ws` exists from an interrupted prior run, run `cd <repo_dir> && jj --no-pager workspace forget pr-<pr>-ws` as its own command and `rm -rf <scratch_dir>/ws`.
2. Run each `jj` mutation as its own shell command and read every line of output for conflicts or divergence:
   1. `cd <repo_dir> && jj --no-pager git fetch`
   2. Check tracking: `cd <repo_dir> && jj --no-pager bookmark list --tracked <head_ref>`. If the output is empty, track it so the branch commits are mutable (never use `--ignore-immutable`):
      `cd <repo_dir> && jj --no-pager bookmark track <head_ref>@origin`
   3. Create the isolated workspace:
      `cd <repo_dir> && jj --no-pager workspace add --name pr-<pr>-ws -r <head_ref>@origin <scratch_dir>/ws`
   4. Inspect the branch stack and verify mutability:
      ```bash
      cd <scratch_dir>/ws && jj --no-pager log -r '<base_ref>@origin..<head_ref>' -T builtin_log_oneline
      cd <scratch_dir>/ws && jj --no-pager log -r '(<base_ref>@origin..<head_ref>) & immutable()' -T builtin_log_oneline
      ```
      If any commit in that range is unexpectedly immutable, post a blocker comment explaining why, include the clickable Antigravity link, end with `<!-- agent:issue-teamwork:failed-rebase=<base_sha>:<head_sha> -->`, clean up `pr-<pr>-ws` and `<scratch_dir>`, and stop.
   5. Rebase the PR stack onto `<base_ref>@origin` using `-o` (never `-A`, so sibling branches and workspaces descending from `<base_ref>@origin` are untouched):
      `cd <scratch_dir>/ws && jj --no-pager rebase -r '<base_ref>@origin..@' -o <base_ref>@origin`

## Step 3 — Resolve Conflicts (Oldest-First) & Verify
1. Inspect conflicted commits:
   ```bash
   cd <scratch_dir>/ws && jj --no-pager log -r 'conflicts() & (<base_ref>@origin..@)' -T builtin_log_oneline
   ```
2. **Empty-after-rebase check:** if `<base_ref>@origin..<head_ref>` now has an empty diff (all changes already landed on `<base_ref>`), do not force-push an empty commit — post a note explaining this with the clickable Antigravity link, ending with `<!-- agent:issue-teamwork:rebased-onto=<base_sha>:<head_sha> -->`, clean up `pr-<pr>-ws` and `<scratch_dir>`, and stop.
3. Dispatch the Implementer (`Model: "flash"`, escalating to `"pro"` on round 3; `Workspace: "inherit"`, working exclusively inside `<scratch_dir>/ws`) using `implementer-prompt.md` with `<scratch_dir>/context.md` and `AGENTS.md`:
   - Walk conflicted revisions **oldest-first** (`roots(conflicts() & (<base_ref>@origin..<head_ref>))`): run `jj --no-pager edit <change-id>` as its own command before resolving that revision (never resolve markers only on a child `@` while leaving an ancestor conflicted).
   - Use `jj --no-pager resolve --list` and read both sides, `<base_ref>@origin` history, and `<scratch_dir>/context.md` so neither `<base_ref>`'s newly merged changes nor this PR's intended behavior is dropped.
   - For generated lockfiles (`Cargo.lock`, `package-lock.json`, etc.), accept one side and regenerate with the project toolchain rather than hand-merging conflict markers.
   - If resolving the conflict requires a genuine human product/UX decision between contradictory features, return `STATUS: BLOCKED` describing the tradeoff clearly instead of guessing.
   - Once `jj --no-pager log -r 'conflicts() & (<base_ref>@origin..<head_ref>)'` is empty, position `@` on `<head_ref>` (`jj --no-pager edit <head_ref>` as its own command), fix any post-rebase compile, type, or test breakages, run every applicable `AGENTS.md` quality gate, and write `<scratch_dir>/report.md`.
4. If the Implementer returns `BLOCKED`: post a concise explanation of the blocker/tradeoff + clickable Antigravity link ending with `<!-- agent:issue-teamwork:failed-rebase=<base_sha>:<head_sha> -->`, clean up `pr-<pr>-ws` and `<scratch_dir>`, and stop.
5. If any conflicted or modified file is under `frontend/**` (or UI styles/layout changed on `<base_ref>` affecting this PR's screens), dispatch Stage 3 Visual QA (`Model: "flash"`, `visual-qa-prompt.md`) against `<scratch_dir>/ws`.
6. Dispatch a fresh Stage 4 Verifier & Red-Teamer (`Model: "pro"`, read-only, `verifier-prompt.md`) against `jj --no-pager diff --git -r '<base_ref>@origin..<head_ref>'`, `<scratch_dir>/context.md`, `<scratch_dir>/report.md`, and any regenerated PNGs. The verifier must confirm:
   - Zero unresolved conflicts or stray conflict markers
   - No dropped changes from `<base_ref>@origin`
   - Full preservation of the PR's original intent
   - All applicable `AGENTS.md` quality gates passed
   - Clean screenshots (if regenerated)
   Allow up to 3 fix rounds (`flash` rounds 1–2, escalate to `pro` round 3). If still `FAIL`, post a blocker summary + clickable Antigravity link ending with `<!-- agent:issue-teamwork:failed-rebase=<base_sha>:<head_sha> -->`, clean up `pr-<pr>-ws` and `<scratch_dir>`, and stop.

## Step 4 — Push Rebased Branch, Update Screenshots (if regenerated), & Watch CI
1. If screenshots were regenerated, publish updated PNGs to `pr-assets/pr-<pr>/` per `AGENTS.md` Section 3 (clean empty temp `jj` workspace rooted at `pr-assets@origin`) and update the PR description's `## Screenshots` section if needed (fall back to `<gh_bin> api --method PATCH repos/<owner>/<repo>/pulls/<pr>` if `gh pr edit` fails).
2. In `<scratch_dir>/ws`, verify the bookmark target and push (each `jj` mutation as its own command):
   - `jj --no-pager bookmark list --tracked <head_ref>`
   - `jj --no-pager git push --bookmark <head_ref> --dry-run` (confirm ONLY `<head_ref>` updates)
   - `jj --no-pager git push --bookmark <head_ref>`
3. Watch CI with `<gh_bin> pr checks <pr> -R <owner/repo> --watch`. If any check fails, fix on `<head_ref>` in `<scratch_dir>/ws`, re-run affected gates, push, and re-watch until green.

## Step 5 — Report & Clean Up
1. Post one top-level PR summary comment covering:
   - The base commit rebased onto (`<base_ref>@<short-sha>`)
   - Each conflicted file and how it was resolved
   - CI check status
   - The clickable Antigravity link
   - Ending on its own last line with the exact prompt values:
     ```markdown
     <!-- agent:issue-teamwork:rebased-onto=<base_sha>:<head_sha> -->
     ```
2. Clean up:
   - `cd <repo_dir> && jj --no-pager workspace forget pr-<pr>-ws` (its own command)
   - `rm -rf <scratch_dir>`
