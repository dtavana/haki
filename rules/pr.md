---
trigger: model_decision
description: Required before pushing changes, creating or updating Pull Requests, or checking CI — enforces no direct push to main, pre-PR verification, jj bookmarks, explicit gh pr create --head, UI screenshot checks, and gh pr checks --watch.
---

# Pull Request (PR) Workflow Standard

All Pull Request (PR) operations must adhere to a standardized workflow combining Jujutsu (`jj`) for revision control and GitHub CLI (`gh`) for PR management and CI verification.

## Core Rules

1. **No Direct Push to Main**: Never push directly to `main` (or default branch). All changes must be proposed via feature bookmarks and Pull Requests.
2. **Pre-PR Local Verification**: All local quality gates (linters, type checks, unit tests) must pass before pushing to remote. Pushing unverified code is strictly prohibited.
3. **Dedicated Jujutsu Bookmarks**: Every PR requires a dedicated bookmark on Jujutsu tracking the working revision (`@`).
4. **Explicit PR Head Reference**: Always pass `--head <bookmark-name>` explicitly when invoking `gh pr create` to ensure GitHub maps the correct remote branch.
5. **CI Monitoring**: Immediately monitor remote checks with `gh pr checks --watch` after PR creation to ensure CI pipeline completion.
6. **Report PR Link**: Return the resulting PR URL and verification status to the user.
7. **Prevent Pager Hangs**: Always use the `--no-pager` flag for non-interactive jj commands (e.g., `jj --no-pager status`, `jj --no-pager diff`).
8. **Visual Verification for UI Changes**: For PRs that modify user-facing UI, capture and visually inspect rendered screenshots (using fake/placeholder data—never real credentials) and embed them in a `## Screenshots` section of the PR description. Follow the repository's `AGENTS.md` for hosting details, defaulting to an orphan `pr-assets` branch so `main` stays binary-free.

---

## Workflow Steps

### Step 1: Up-to-Date Base Revision
Ensure your change is based on the latest remote `main`:

- **Starting a new change**:
  ```bash
  jj git fetch
  jj new main@origin
  ```
- **Rebasing an existing working revision onto latest main**:
  ```bash
  jj git fetch
  jj rebase -r @ -d main@origin
  ```

### Step 2: Local Quality Gates & Linters
Before pushing or describing, run local tests, formatters, and linters according to the repository's toolchain:
```bash
# Example test / lint execution (repository-dependent)
just test       # or npm test, pytest -q, cargo test, make lint
jj --no-pager diff --stat
```

### Step 3: Change Description (Conventional Commits)
Provide a clear, semantic commit message on `@` adhering to Conventional Commits format:
```bash
jj describe -m "<type>(<scope>): <concise description>

<detailed description of changes and rationale>"
```

### Step 4: Bookmark Creation & Push
Create a bookmark for the feature branch pointing to `@` and push it to the remote Git repository:
- **Create bookmark**:
  ```bash
  jj bookmark create <name>
  ```
- **Push bookmark**:
  ```bash
  jj git push --bookmark <name>
  ```

### Step 5: Pull Request Creation
Create the Pull Request using GitHub CLI, specifying `--head` explicitly:
```bash
gh pr create --head <name> --title "<title>" --body "<body summary>"
```
For UI-facing changes, include a `## Screenshots` section in the PR body (as many screenshots as needed to show the changed states).

### Step 6: Monitor CI Checks
Watch remote GitHub Actions / CI checks until completion:
```bash
gh pr checks --watch
```

### Step 7: Return PR URL to User
Retrieve the URL (if not returned directly from `gh pr create`) and report the PR link and check status to the user:
```bash
gh pr view --json url -q .url
```

---

## Handling Failures & Amendments

When local tests fail, review feedback requires changes, or CI checks fail on GitHub:

1. **Fix Issues on Working Copy (`@`)**:
   Make edits directly to the affected files. Review status and diffs:
   ```bash
   jj --no-pager status
   jj --no-pager diff
   ```
2. **Re-run Local Quality Gates**:
   Verify that all linters and tests pass locally before updating remote:
   ```bash
   just test
   ```
3. **Update Change Description (if necessary)**:
   ```bash
   jj describe -m "<updated message>"
   ```
4. **Push Updates to Remote**:
   Because Jujutsu updates the revision in place, push the bookmark to update the remote branch and PR:
   ```bash
   jj git push --bookmark <name>
   ```
5. **Re-run & Watch CI Checks**:
   Confirm that all CI checks pass on the updated revision:
   ```bash
   gh pr checks --watch
   ```
