#!/usr/bin/env bash
set -euo pipefail

# Persistent devpod automation runner for issue-teamwork.
# Performs a zero-token gh pre-check and only invokes `agy` when eligible
# `agent-ready` issues exist and concurrency slots are free.

REPO="${ISSUE_TEAMWORK_REPO:-dtavana/3d-print-queue}"
REPO_DIR="${ISSUE_TEAMWORK_REPO_DIR:-/home/dev/src/3d-print-queue}"
PROJECT_ID="${ISSUE_TEAMWORK_PROJECT_ID:-43afc471-ab1b-4147-9c17-124614e5caf4}"
MAX_CONCURRENCY="${ISSUE_TEAMWORK_MAX_CONCURRENCY:-2}"
INTERVAL_SECONDS="${ISSUE_TEAMWORK_INTERVAL_SECONDS:-1800}"
GH_BIN="${GH_BIN:-/usr/local/bin/gh}"
AGY_BIN="${AGY_BIN:-/home/dev/.local/bin/agy}"
SKILL_PATH="${ISSUE_TEAMWORK_SKILL_PATH:-/home/dev/src/haki/skills/issue-teamwork/SKILL.md}"
LOCK_FILE="${ISSUE_TEAMWORK_LOCK_FILE:-/tmp/issue-teamwork-daemon.lock}"
PRINT_TIMEOUT="${ISSUE_TEAMWORK_PRINT_TIMEOUT:-45m}"

ONCE=0
if [[ "${1:-}" == "--once" ]]; then
  ONCE=1
fi

log() {
  printf '[%s] %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*"
}

# Ensure single running daemon instance.
exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  log "another issue-teamwork-daemon instance is already running (lock: $LOCK_FILE); exiting"
  exit 0
fi

build_prompt() {
  cat <<EOF
Follow ${SKILL_PATH} (and its sibling prompt templates triage-prompt.md, implementer-prompt.md, visual-qa-prompt.md, verifier-prompt.md) for repository ${REPO} at ${REPO_DIR}:

1. Poll open issues and open PRs using ${GH_BIN}:
   - ${GH_BIN} issue list -R ${REPO} --state open --label agent-ready --limit 30 --json number,title,body,labels,comments
   - ${GH_BIN} issue list -R ${REPO} --state open --label in-progress --limit 30 --json number,title,labels
   - ${GH_BIN} pr list -R ${REPO} --state open --limit 50 --json number,title,body,headRefName,isDraft
2. Enforce concurrency cap of ${MAX_CONCURRENCY} parallel in-progress issues. Skip any issue that already has an open linked PR.
3. Run the 5-stage tiered multi-subagent pipeline for each eligible issue (up to available slots):
   - Stage 1: Triage & Architect (Model: pro, Workspace: inherit) -> questions.md or brief.md.
     If NEEDS_CLARIFICATION: post numbered questions + \`Conversation: \\\`conversation://\$ANTIGRAVITY_CONVERSATION_ID\\\`\` on GitHub and swap agent-ready -> needs-clarification.
   - Stage 2: Implementer (Model: flash, Workspace: share) -> isolated from main@origin, run AGENTS.md quality gates, write report.md.
   - Stage 3: Visual QA / Screenshotter (Model: flash, conditional on frontend/** changes) -> mocked Playwright PNGs with placeholder data only.
   - Stage 4: Verifier & Red-Teamer (Model: pro, read-only) -> inspect diff, security/edge cases, and every PNG via read_file.
   - Stage 5: Fix Loop (flash r1-r2, escalate to pro r3) -> on PASS upload PNGs to pr-assets, push issue-<num>-<slug>, open PR with \`Closes #<num>\` + conversation link, watch CI, swap in-progress -> in-review. If stuck after 3 rounds, comment blocker + conversation link and swap in-progress -> needs-clarification.
4. Never touch ${REPO_DIR}'s primary active working copy (@). Stop quietly if nothing is eligible.
EOF
}

run_cycle() {
  local ready_count in_progress_count
  if ! ready_count="$("$GH_BIN" issue list -R "$REPO" --state open --label agent-ready --limit 30 --json number --jq 'length' 2>&1)"; then
    log "error querying agent-ready issues for $REPO: $ready_count"
    return 1
  fi
  if ! in_progress_count="$("$GH_BIN" issue list -R "$REPO" --state open --label in-progress --limit 30 --json number --jq 'length' 2>&1)"; then
    log "error querying in-progress issues for $REPO: $in_progress_count"
    return 1
  fi

  if [[ "$ready_count" -eq 0 ]]; then
    log "idle: 0 agent-ready, $in_progress_count/$MAX_CONCURRENCY in-progress ($REPO)"
    return 0
  fi

  if [[ "$in_progress_count" -ge "$MAX_CONCURRENCY" ]]; then
    log "throttled: $ready_count agent-ready, $in_progress_count/$MAX_CONCURRENCY in-progress ($REPO)"
    return 0
  fi

  if ! "$AGY_BIN" server status >/dev/null 2>&1; then
    log "agy server not ready yet; deferring dispatch to next cycle"
    return 0
  fi

  local prompt
  prompt="$(build_prompt)"
  log "dispatching fresh agy conversation: $ready_count agent-ready, $in_progress_count/$MAX_CONCURRENCY in-progress ($REPO)"

  if (
    cd "$REPO_DIR"
    "$AGY_BIN" -p --server --project "$PROJECT_ID" --mode auto --print-timeout "$PRINT_TIMEOUT" "$prompt" </dev/null
  ); then
    log "agy run completed successfully"
  else
    log "agy run exited with status $?"
    return 1
  fi
}

if [[ "$ONCE" -eq 1 ]]; then
  run_cycle
  exit $?
fi

log "starting issue-teamwork-daemon for $REPO (interval=${INTERVAL_SECONDS}s, max_concurrency=${MAX_CONCURRENCY})"
while true; do
  run_cycle || log "cycle failed; continuing after sleep"
  sleep "$INTERVAL_SECONDS"
done
