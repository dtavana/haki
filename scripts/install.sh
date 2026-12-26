#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="${HOME}/.gemini/config"
PLUGINS_DIR="${CONFIG_DIR}/plugins"
SKILLS_DIR="${CONFIG_DIR}/skills"
RULES_DIR="${CONFIG_DIR}/rules"

mkdir -p "${PLUGINS_DIR}" "${SKILLS_DIR}" "${RULES_DIR}"

link_entry() {
  local src="$1"
  local dest="$2"
  local label="$3"

  if [[ -L "${dest}" ]]; then
    rm -f "${dest}"
    ln -s "${src}" "${dest}"
    echo "Updated ${label} symlink: $(basename "${src}") -> ${src}"
  elif [[ -e "${dest}" ]]; then
    echo "Warning: ${dest} exists and is not a symlink; skipping."
  else
    ln -s "${src}" "${dest}"
    echo "Linked ${label}: $(basename "${src}") -> ${src}"
  fi
}

link_directory_entries() {
  local src_parent="$1"
  local dest_parent="$2"
  local label="$3"

  [[ -d "${src_parent}" ]] || return 0
  shopt -s nullglob
  for src in "${src_parent}"/*; do
    [[ -d "${src}" ]] || continue
    link_entry "${src}" "${dest_parent}/$(basename "${src}")" "${label}"
  done
  shopt -u nullglob
}

link_file_entries() {
  local src_parent="$1"
  local dest_parent="$2"
  local label="$3"

  [[ -d "${src_parent}" ]] || return 0
  shopt -s nullglob
  for src in "${src_parent}"/*.md; do
    [[ -f "${src}" ]] || continue
    link_entry "${src}" "${dest_parent}/$(basename "${src}")" "${label}"
  done
  shopt -u nullglob
}

link_directory_entries "${REPO_ROOT}/plugins" "${PLUGINS_DIR}" "plugin"
link_directory_entries "${REPO_ROOT}/skills" "${SKILLS_DIR}" "skill"
link_file_entries "${REPO_ROOT}/rules" "${RULES_DIR}" "rule"

EXT_MANIFEST="${REPO_ROOT}/external-plugins.json"
if [[ -f "${EXT_MANIFEST}" ]]; then
  while IFS=$'\t' read -r ext_name ext_repo; do
    [[ -z "${ext_name}" || -z "${ext_repo}" ]] && continue
    dest="${PLUGINS_DIR}/${ext_name}"
    if [[ -e "${dest}" || -L "${dest}" ]]; then
      echo "External plugin already present, skipping: ${ext_name} (${dest})"
    else
      echo "Cloning external plugin: ${ext_name} from ${ext_repo}..."
      jj git clone "${ext_repo}" "${dest}"
    fi
  done < <(python3 - "${EXT_MANIFEST}" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as fh:
    data = json.load(fh)

for item in data.get("plugins", []):
    name = str(item.get("name", "")).strip()
    repo = str(item.get("repository", "")).strip()
    if name and repo:
        print(f"{name}\t{repo}")
PY
  )
fi
