#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPOS_DIR="${ROOT_DIR}/repos"

mkdir -p \
  "${REPOS_DIR}/01-ceti-whale-ai" \
  "${REPOS_DIR}/02-bioacoustics-pam" \
  "${REPOS_DIR}/03-marine-robotics" \
  "${REPOS_DIR}/04-sea-turtles"

clone_if_missing() {
  local url="$1"
  local dest="$2"
  if [ -d "${dest}/.git" ]; then
    echo "[skip] ${dest}"
  else
    echo "[clone] ${url} -> ${dest}"
    git clone --depth 1 "${url}" "${dest}"
  fi
}

# 1. Project CETI
clone_if_missing "https://github.com/Project-CETI/wham.git" "${REPOS_DIR}/01-ceti-whale-ai/wham"
clone_if_missing "https://github.com/Project-CETI/coda-vowel-phonology.git" "${REPOS_DIR}/01-ceti-whale-ai/coda-vowel-phonology"
clone_if_missing "https://github.com/Project-CETI/whale-tag-embedded.git" "${REPOS_DIR}/01-ceti-whale-ai/whale-tag-embedded"
clone_if_missing "https://github.com/Project-CETI/data-ingest.git" "${REPOS_DIR}/01-ceti-whale-ai/data-ingest"

# 2. Bioacoustics & PAM
clone_if_missing "https://github.com/PAMGuard/PAMGuard.git" "${REPOS_DIR}/02-bioacoustics-pam/PAMGuard"
clone_if_missing "https://github.com/PAMGuard/pypamguard.git" "${REPOS_DIR}/02-bioacoustics-pam/pypamguard"
clone_if_missing "https://github.com/MarineBioAcousticsRC/Triton.git" "${REPOS_DIR}/02-bioacoustics-pam/Triton"
clone_if_missing "https://github.com/MarineBioAcousticsRC/Wheres-Whaledo.git" "${REPOS_DIR}/02-bioacoustics-pam/Wheres-Whaledo"

# 3. Marine Robotics
clone_if_missing "https://github.com/peakyquest/Awesome_Marine_Robots.git" "${REPOS_DIR}/03-marine-robotics/Awesome_Marine_Robots"
clone_if_missing "https://github.com/AlePuglisi/ROV-Ricketts-ros2.git" "${REPOS_DIR}/03-marine-robotics/ROV-Ricketts-ros2"

# 4. Sea Turtles
clone_if_missing "https://github.com/CMCC-Foundation/SeaTurtleModelingFramework.git" "${REPOS_DIR}/04-sea-turtles/SeaTurtleModelingFramework"
clone_if_missing "https://github.com/ocean-monitoring-gateway/dataset-seaturtle-swio-2021.git" "${REPOS_DIR}/04-sea-turtles/dataset-seaturtle-swio-2021"
clone_if_missing "https://github.com/doriantsai/turtle_tracker.git" "${REPOS_DIR}/04-sea-turtles/turtle_tracker"

echo "Done! Next run: python3 app/build_db.py && python3 app/server.py"
