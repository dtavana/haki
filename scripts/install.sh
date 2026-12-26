#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="${HOME}/.gemini/config"

mkdir -p "${CONFIG_DIR}/plugins"

write_manifest() {
  local name="$1"
  local subdir="$2"
  local dest="${CONFIG_DIR}/${name}.json"
  local rel_path

  if [[ "${REPO_ROOT}" == "${HOME}/"* ]]; then
    rel_path="~/${REPO_ROOT#"${HOME}/"}/${subdir}"
  else
    rel_path="${REPO_ROOT}/${subdir}"
  fi

  python3 - "${dest}" "${rel_path}" <<'PY'
import json
import sys
from pathlib import Path

dest = Path(sys.argv[1])
entry_path = sys.argv[2]
payload = {"entries": [{"path": entry_path}]}
dest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(f"Wrote {dest} -> {entry_path}")
PY
}

write_manifest "rules" "rules"
write_manifest "skills" "skills"
write_manifest "agents" "agents"
write_manifest "plugins" "plugins"

python3 "${REPO_ROOT}/scripts/sync.py" --only-external --config-dir "${CONFIG_DIR}"
