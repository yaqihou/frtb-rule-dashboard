#!/usr/bin/env bash
# Idempotently install .opencode symlinks to source-of-truth module assets.
#
# Convention after the module-layout cleanup:
#   - Ingestion skills/agents live under ingestion-pipeline/{skills,agents}/.
#   - Query-layer skills/agents live under query-layer/{skills,agents}/.
#   - .opencode keeps only compatibility symlinks for agent discovery.
#
# This script is safe to re-run. It will:
#   - create the .opencode/skills/ directory if missing,
#   - create each link if missing,
#   - replace an existing symlink only if it points elsewhere,
#   - refuse to clobber a non-symlink path.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$REPO_ROOT"

mkdir -p .opencode/skills
mkdir -p .opencode/agent

declare -a LINKS=(
  ".opencode/skills/frtb-dictionary-extraction|../../ingestion-pipeline/skills/frtb-dictionary-extraction"
  ".opencode/skills/frtb-progressive-alignment|../../ingestion-pipeline/skills/frtb-progressive-alignment"
  ".opencode/skills/frtb-comparison-writer|../../query-layer/skills/frtb-comparison-writer"
  ".opencode/agent/frtb-pipeline-orchestrator.md|../../ingestion-pipeline/agents/frtb-pipeline-orchestrator.md"
  ".opencode/agent/frtb-comparison-writer.md|../../query-layer/agents/frtb-comparison-writer.md"
)

for item in "${LINKS[@]}"; do
  dst="${item%%|*}"
  src="${item#*|}"
  resolved_src="$(cd "$(dirname "${dst}")" && cd "$(dirname "${src}")" && pwd)/$(basename "${src}")"

  if [[ ! -e "${resolved_src}" ]]; then
    echo "skip ${dst}: source ${src} does not exist yet" >&2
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
