---
trigger: always_on
description: Enforce Jujutsu (jj) for all version control operations instead of Git
---

# Jujutsu (jj) Version Control Standard

All version control operations across all workspaces must strictly use Jujutsu (`jj`) instead of Git CLI commands.

## Core Rules

1. **Mandatory CLI Usage**: Always use `jj` CLI commands instead of `git` commands for all VCS tasks.
2. **Prevent Pager Hangs**: Always pass the `--no-pager` flag (e.g. `jj --no-pager status`, `jj --no-pager diff`, `jj --no-pager log`) to prevent interactive pager hangs in agent tools and non-interactive environments.
3. **Collocated Repositories**: Respect collocated repositories (`.jj` alongside `.git`). Do not bypass `jj` even if `.git` is present.

---

## Command Reference

### Status & Inspection
- **Working copy status**:
  ```bash
  jj --no-pager status
  ```
- **Inspect changes**:
  ```bash
  jj --no-pager diff
  ```
- **Commit / revision history**:
  ```bash
  jj --no-pager log
  ```

### Change Management & Commits
- **Set or edit change description (commit message)**:
  ```bash
  jj describe -m "<message>"
  ```
- **Finalize change and start a new working copy**:
  ```bash
  jj commit -m "<message>"
  ```
- **Create a new empty change on top of current revision**:
  ```bash
  jj new
  ```

### Bookmarks (Branches)
- **Create bookmark**:
  ```bash
  jj bookmark create <name>
  ```
- **Move / update bookmark to current revision**:
  ```bash
  jj bookmark set <name>
  ```
- **List bookmarks**:
  ```bash
  jj --no-pager bookmark list
  ```

### Git Remote Operations
- **Fetch from remote**:
  ```bash
  jj git fetch
  ```
- **Push to remote**:
  ```bash
  jj git push
  ```

### Operational History & Undo
- **View operation history**:
  ```bash
  jj --no-pager op log
  ```
- **Undo last operation**:
  ```bash
  jj op undo
  ```
