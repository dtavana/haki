---
trigger: always_on
description: Enforce Jujutsu (jj) for all version control operations instead of Git
---

# Jujutsu (jj) Version Control Standard

- Use `jj` exclusively instead of `git` in all repositories (including colocated `.jj` + `.git` repos).
- Always pass `--no-pager` immediately after `jj` (e.g., `jj --no-pager status`, `jj --no-pager diff --git`) to prevent pager hangs.
- Load the `jj-sensei` `wisdom` skill before the first `jj` command in a session for full command conventions and guardrails.
