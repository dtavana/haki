# haki

Personal Antigravity plugins, skills, and hooks synced across machines.

## Repository Layout

```text
haki/
├── plugins/               # First-party Antigravity plugins (symlinked to ~/.gemini/config/plugins/)
│   └── context-handoff/   # Automatic 85% HANDOFF.md checkpoint hook + skill
├── skills/                # Standalone skills (symlinked to ~/.gemini/config/skills/)
├── rules/                 # Global Antigravity rules (symlinked to ~/.gemini/config/rules/)
├── external-plugins.json  # Separate plugin repos cloned independently on install
└── scripts/
    └── install.sh         # Links plugins/skills/rules and clones missing external plugins
```

## Setup on a New Machine

```bash
jj git clone https://github.com/dtavana/haki.git ~/Projects/haki
~/Projects/haki/scripts/install.sh
```

`install.sh` symlinks everything under `plugins/`, `skills/`, and `rules/` into
`~/.gemini/config/` (without overwriting existing non-symlink entries) and
clones any missing repositories listed in `external-plugins.json` using `jj`
so external plugins keep their own independent Git/Jujutsu histories.
