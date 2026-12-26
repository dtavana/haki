# haki

Personal Antigravity plugins, skills, agents, and rules synced across macOS,
Windows, and the k3s `devpod`.

## Architecture (Pattern A: `chezmoi` + `haki`)

- **`dtavana/dotfiles` (`chezmoi`)** bootstraps each machine by writing
  Antigravity's native discovery manifests (`rules.json`, `skills.json`,
  `agents.json`, `plugins.json`) under `~/.gemini/config/` (or
  `%USERPROFILE%\.gemini\config\` on Windows) pointing directly at this checkout,
  plus installing the periodic sync schedule.
- **`dtavana/haki` (this repo)** stays a live, `jj`-editable checkout. Adding
  or removing files under `rules/`, `skills/`, `agents/`, or `plugins/` is
  picked up automatically without re-running symlinks.
- **External plugins** listed in `external-plugins.json` are cloned into
  `~/.gemini/config/plugins/<name>` and safely fast-forwarded by
  `scripts/sync.py`.

## Repository Layout

```text
haki/
├── plugins/               # First-party Antigravity plugins
│   └── context-handoff/   # Automatic 85% HANDOFF.md checkpoint hook + skill
├── skills/                # Standalone personal skills (<name>/SKILL.md)
├── agents/                # Custom agents/subagents (<name>.md)
├── rules/                 # Global Antigravity rules
│   ├── haki-sync.md       # Surfaces new/edited customizations for sharing in haki
│   ├── pr.md              # Standard PR workflow (jj + gh)
│   └── vcs.md             # Enforce Jujutsu (jj) CLI
├── external-plugins.json  # Separate plugin repos cloned & fast-forwarded by sync.py
└── scripts/
    ├── install.sh         # Standalone manifest writer (for non-chezmoi setups)
    └── sync.py            # Cross-platform fast-forward sync for haki & external plugins
```

## Setup on a New Machine

### Recommended (`chezmoi` + `dotfiles`)

```bash
chezmoi init --apply dtavana/dotfiles
```

Ensure Git/SSH or `gh auth setup-git` has access to the private `dtavana/haki`
repo. If `haki` is not yet cloned during initial bootstrap, authenticate and
clone it to `~/Projects/haki` (macOS/Windows) or `~/src/haki` (k3s `devpod`):

```bash
gh auth login && gh auth setup-git
jj git clone https://github.com/dtavana/haki.git ~/Projects/haki
python3 ~/Projects/haki/scripts/sync.py
```

### Manual (without `chezmoi`)

```bash
jj git clone https://github.com/dtavana/haki.git ~/Projects/haki
~/Projects/haki/scripts/install.sh
```

## Cross-Platform Notes

- **Windows (`context-handoff` hook):** `plugins/context-handoff/hooks.json`
  invokes `python3`. On Windows, ensure `python3` resolves to your real Python
  installation (not the Microsoft Store alias stub) on `PATH`.
- **k3s `devpod`:** The container image runs `chezmoi update` and
  `python3 ~/src/haki/scripts/sync.py` periodically via the supervised
  `haki-sync` service.
- **Remote Agents (cloud):** Local `haki` customizations do not sync to
  Google-managed Remote Agents. Commit project rules/skills to `.agents/` in
  each repo, and upload standalone personal skills once via **Plugins > Skills > +**.
