#!/usr/bin/env bash
# Update Peak to the latest version: pull, rebuild, refresh the app. Her data is backed up the next time Peak
# opens, before any database change, and her history is kept.
#
#   scripts/update-mac.sh            update, and reopen Peak if it was open
#   (any install-mac.sh option, e.g. --bank PATH, is passed through)
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$repo"

home="${PEAK_HOME:-$HOME/Library/Application Support/Peak}"
args=("$@")
for ((i = 0; i < ${#args[@]}; i++)); do
  [[ "${args[i]}" == "--home" && $((i + 1)) -lt ${#args[@]} ]] && home="${args[i + 1]}"
done
bundle_id="${PEAK_BUNDLE_ID:-work.mturner.peak}"

# Peak holds a lock on its data folder while it's open, so this finds exactly that Peak and no other.
peak_pids() { lsof -t "$home/peak.lock" 2>/dev/null || true; }

if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo "Peak's folder has local edits, so it won't update over them:" >&2
  git status --short --untracked-files=no >&2
  exit 1
fi

was_open=0
if [[ -n "$(peak_pids)" ]]; then
  was_open=1
  echo "==> Closing Peak"
  osascript -e "tell application id \"$bundle_id\" to quit" >/dev/null 2>&1 || true
  for _ in $(seq 1 20); do [[ -z "$(peak_pids)" ]] && break; sleep 0.5; done
  if [[ -n "$(peak_pids)" ]]; then
    echo "Peak is still open. Quit it (Peak menu > Quit Peak) and run this again." >&2
    exit 1
  fi
fi

echo "==> Getting the latest Peak"
before=$(git rev-parse --short HEAD)
git pull --ff-only --quiet
echo "    $before -> $(git rev-parse --short HEAD)"

if (( was_open )); then
  exec "$repo/scripts/install-mac.sh" "$@"
fi
exec "$repo/scripts/install-mac.sh" --no-open "$@"
