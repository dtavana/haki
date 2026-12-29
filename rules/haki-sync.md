---
trigger: model_decision
description: Required when creating, editing, or relocating Antigravity skills, rules, agents, hooks, or plugins — decides where they belong (haki, external repo, project .agents/, or local config) and documents the direct-push-to-main exception for haki.
---

# Haki Customization Sync Standard

Personal Antigravity customizations are shared across machines (macOS, Windows, and k3s `devpod`) via the private `haki` repository (`https://github.com/dtavana/haki`), wired into `~/.gemini/config/` through `chezmoi` discovery manifests (`rules.json`, `skills.json`, `agents.json`, `plugins.json`).

## Core Rules

1. **Never Silently Write Only Locally**: Whenever creating or editing a global/personal skill, rule, custom agent, custom plugin, or portable hook on any machine, do **not** save it solely inside local `~/.gemini/config/`.
2. **Always Surface Where It Belongs**: Before or right after drafting the customization, ask the user which destination fits best:
   - **`haki`** (`~/Projects/haki` on macOS/Windows, `~/src/haki` on k3s `devpod`) — shared across all machines.
   - **Dedicated external repo** listed in `haki/external-plugins.json` — for standalone or public plugins.
   - **Current project's `.agents/`** — for repository-specific customizations (also loads automatically on Remote Agents).
   - **Machine-local `~/.gemini/config/` only** — for OS/hardware-specific MCP servers or temporary local experiments.
3. **Direct Push Exception for `haki`**: When adding or updating items in `haki`, author them directly in the local `haki` checkout and commit/push directly to `main` using `jj`:
   ```bash
   jj --no-pager status
   jj describe -m "<type>(<scope>): <concise description>"
   jj bookmark set main -r @
   jj git push --bookmark main
   jj new
   ```
   *(This is an explicit personal-dotfiles exception to the Pull Request workflow in `pr.md`. All other repositories continue to require feature bookmarks and PRs.)*
4. **Remote Agents Reminder**: Local `haki` skills do not sync automatically to Google-managed Remote Agents. If a newly added standalone skill should also be available in Remote Agents, remind the user to upload it once via **Plugins > Skills > +**.
