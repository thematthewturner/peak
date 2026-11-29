#!/usr/bin/env bash
# Update Peak to the latest version: pull, rebuild, refresh the app. Her data is backed up the next time Peak
# opens, before any database change, and her history is kept.
#
#   scripts/update-mac.sh            update and reopen Peak if it was open
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$repo"

if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo "Peak's folder has local edits, so it won't update over them:" >&2
  git status --short --untracked-files=no >&2
  exit 1
fi

was_open=0
if pgrep -f "peak-engine -m peak.local|python -m peak.local" >/dev/null; then
  was_open=1
  echo "==> Closing Peak"
  osascript -e 'tell application id "work.mturner.peak" to quit' >/dev/null 2>&1 || true
  for _ in $(seq 1 20); do pgrep -f "peak-engine -m peak.local|python -m peak.local" >/dev/null || break; sleep 0.5; done
  if pgrep -f "peak-engine -m peak.local|python -m peak.local" >/dev/null; then
    echo "Peak is still open. Quit it (Peak menu > Quit Peak) and run this again." >&2
    exit 1
  fi
fi

echo "==> Getting the latest Peak"
before=$(git rev-parse --short HEAD)
git pull --ff-only --quiet
echo "    $before -> $(git rev-parse --short HEAD)"

if (( was_open )); then
  "$repo/scripts/install-mac.sh" "$@"
else
  "$repo/scripts/install-mac.sh" --no-open "$@"
fi
