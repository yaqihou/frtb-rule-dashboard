#!/usr/bin/env bash
# Idempotently install symlinks from .opencode/ to source-of-truth skills under .agents/.
#
# Convention (see DR02 / DR03 of sprint workspace/2026-05-24-llm-dictionary-extraction/):
#   - Skills are authored under .agents/skills/<name>/ (canonical source).
#   - .opencode/skills/<name> is a symlink into .agents/skills/<name>.
#   - Agent files are authored directly under .opencode/agent/ (no symlinks; OpenCode does
#     not hot-reload agent files anyway).
#
# This script is safe to re-run. It will:
#   - create the .opencode/skills/ directory if missing,
#   - create each link if missing,
#   - replace an existing symlink only if it points elsewhere,
#   - refuse to clobber a non-symlink directory (so existing real skill dirs are left alone;
#     migrating them is an explicit, manual decision).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

mkdir -p .opencode/skills

# Source path is relative to the link's parent directory (.opencode/skills/).
# That parent is two levels deep from the repo root, so we go up two and into .agents/.
declare -a LINKS=(
  "frtb-dictionary-extraction"
)

for name in "${LINKS[@]}"; do
  src="../../.agents/skills/${name}"
  dst=".opencode/skills/${name}"

  if [[ ! -e ".agents/skills/${name}" ]]; then
    echo "skip ${dst}: source .agents/skills/${name} does not exist yet" >&2
    continue
  fi

  if [[ -L "${dst}" ]]; then
    current="$(readlink "${dst}")"
    if [[ "${current}" == "${src}" ]]; then
      echo "ok   ${dst} -> ${src}"
      continue
    fi
    echo "fix  ${dst}: was -> ${current}; relinking to ${src}"
    rm "${dst}"
    ln -s "${src}" "${dst}"
    continue
  fi

  if [[ -e "${dst}" ]]; then
    echo "skip ${dst}: exists and is not a symlink; refusing to clobber" >&2
    continue
  fi

  ln -s "${src}" "${dst}"
  echo "new  ${dst} -> ${src}"
done
