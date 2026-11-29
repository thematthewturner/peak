#!/bin/bash
# Started by Peak.app (its Contents/MacOS/peak stub). Lives in the repo so launch fixes arrive with an update.
#
# It runs Peak's Python from inside the app bundle, so macOS shows Peak's own name and icon in the Dock and menu
# bar (a Python run from elsewhere shows up as "python3"). The bundle gets a copy of the interpreter, links to its
# library and to the project's packages, and a pyvenv.cfg, which makes Contents/ a view of services/backend/.venv.
# If any of that fails it falls back to `uv run`, so Peak still opens.
set -uo pipefail

app="${PEAK_APP_BUNDLE:?run Peak.app, not this script}"
repo="${PEAK_REPO:?}"
uv="${PEAK_UV:?}"
logs="${PEAK_LOG_DIR:-$HOME/Library/Logs/Peak}"
mkdir -p "$logs"
launch_log="$logs/launcher.log"
if [[ -f "$launch_log" ]] && (( $(stat -f %z "$launch_log") > 1000000 )); then
  mv -f "$launch_log" "$launch_log.1"
fi
exec >>"$launch_log" 2>&1

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
PEAK_VERSION=$(git -C "$repo" describe --always --dirty 2>/dev/null || echo unknown)
export PEAK_VERSION
echo "$(date '+%Y-%m-%d %H:%M:%S') launch $PEAK_VERSION"

fail() {
  echo "fail: $1"
  /usr/bin/osascript -e 'on run argv' -e 'display alert (item 1 of argv) message (item 2 of argv) as critical' \
    -e 'end run' "Peak couldn't open" "$1" >/dev/null 2>&1
  exit 1
}

backend="$repo/services/backend"
cd "$backend" || fail "Peak's files aren't at $repo any more. Run scripts/install-mac.sh from the Peak folder."

# Keep the packages current (a no-op when nothing changed). Offline is fine if they're already installed.
if ! "$uv" sync --extra mac --quiet; then
  echo "uv sync failed"
  [[ -x "$backend/.venv/bin/python" ]] || fail "Peak couldn't set up its Python packages. Check the internet connection and open Peak again. Details: $launch_log"
fi

venv="$backend/.venv"
engine="$app/Contents/MacOS/peak-engine"
if real=$("$venv/bin/python" -c 'import os, sys; print(os.path.realpath(sys.executable))' 2>/dev/null) \
   && base=$(cd "$(dirname "$real")/.." && pwd -P) \
   && pyver=$(basename "$(ls -d "$venv"/lib/python3.* 2>/dev/null | head -1)") \
   && [[ -f "$base/lib/lib$pyver.dylib" ]]; then
  if mkdir -p "$app/Contents/lib" \
     && { cmp -s "$real" "$engine" || cp -f "$real" "$engine"; } \
     && ln -sfn "$base/lib/lib$pyver.dylib" "$app/Contents/lib/lib$pyver.dylib" \
     && ln -sfn "$venv/lib/$pyver" "$app/Contents/lib/$pyver" \
     && cp -f "$venv/pyvenv.cfg" "$app/Contents/pyvenv.cfg" \
     && "$engine" -c 'import peak' 2>/dev/null; then
    exec "$engine" -m peak.local "$@"
  fi
fi
echo "in-bundle Python unavailable; using uv run"
exec "$uv" run --extra mac python -m peak.local "$@"
