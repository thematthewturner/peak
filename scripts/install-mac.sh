#!/usr/bin/env bash
# Install or repair Peak on this Mac, start to finish. Safe to run again at any time: it never removes her data,
# and it only adds questions when the bank is empty (or you pass --bank).
#
#   scripts/install-mac.sh                       install with the default question bank location
#   scripts/install-mac.sh --bank PATH.jsonl     use (and import) a specific Question Bank export
#   scripts/install-mac.sh --no-open             don't open Peak at the end
#   --app-dir DIR / --home DIR                   another Applications or data folder (for testing)
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
bank="${PEAK_BANK:-$HOME/Documents/projects/sat-questions/data/collegeboard_qbank.jsonl}"
bank_given=0
open_after=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --bank)
      [[ -f "$2" ]] || { echo "No question bank file at $2" >&2; exit 2; }
      bank="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"; bank_given=1; shift 2 ;;
    --no-open) open_after=0; shift ;;
    --app-dir) export PEAK_APP_DIR="$2"; shift 2 ;;
    --home) export PEAK_HOME="$2"; shift 2 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1 (try --help)" >&2; exit 2 ;;
  esac
done

say() { printf '\n==> %s\n' "$*"; }
die() { printf '\nPeak install stopped: %s\n' "$*" >&2; exit 1; }
warn() { printf '    note: %s\n' "$*"; }

[[ "$(uname)" == Darwin ]] || die "this installs the Mac app; see README.md for development."
case "$repo" in
  "$HOME/Library/Mobile Documents"*|"$HOME/Documents"*|"$HOME/Desktop"*)
    warn "Peak's code is in a folder iCloud may sync ($repo). ~/code/peak is safer; see docs/MAC.md." ;;
esac

say "Tools"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
for tool in uv node; do
  if ! command -v "$tool" >/dev/null; then
    command -v brew >/dev/null || die "Homebrew is needed first. Install it from https://brew.sh, then run this again."
    echo "    installing $tool with Homebrew"
    brew install "$tool"
  fi
done
node_major=$(node -p 'process.versions.node.split(".")[0]')
(( node_major >= 20 )) || die "Node $node_major is too old; run: brew upgrade node"
echo "    uv $(uv --version | cut -d' ' -f2), node $(node --version)"

say "Python packages"
(cd "$repo/services/backend" && uv sync --extra mac --quiet) || die "couldn't install Python packages (internet?)."

say "Screens"
(cd "$repo/apps/web" && npm ci --no-audit --no-fund --loglevel=error && npm run build --silent >/dev/null) \
  || die "the screens didn't build. Run (cd apps/web && npm run build) to see why."
echo "    built apps/web/out"

say "Question bank"
local_cmd=(uv run --quiet --extra mac --directory "$repo/services/backend" python -m peak.local)
# Read-only: counting never upgrades the database (an import, below, backs it up first).
ready=$("${local_cmd[@]}" count | sed -n 's/.*"questions_ready": \([0-9]*\).*/\1/p' | tail -1)
ready=${ready:-0}
if [[ -f "$bank" ]] && { (( ready == 0 )) || (( bank_given )); }; then
  echo "    importing $(basename "$bank")"
  "${local_cmd[@]}" import "$bank" | tail -1
elif (( ready > 0 )); then
  echo "    $ready questions ready"
else
  warn "no question bank found at $bank. Peak opens without questions until you run:"
  warn "  scripts/install-mac.sh --bank /path/to/collegeboard_qbank.jsonl"
fi

say "App"
"$repo/scripts/install-mac-app.sh" | sed 's/^/    /'

say "Check"
if "${local_cmd[@]}" doctor | sed 's/^/    /'; then :; else warn "a check failed above; Peak may not open until it's fixed."; fi

if (( open_after )); then
  open "${PEAK_APP_DIR:-$HOME/Applications}/Peak.app"
  echo
  echo "Peak is opening. Drag it from the Dock's open apps into the Dock to keep it there."
fi
