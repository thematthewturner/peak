#!/usr/bin/env bash
# Creates (or refreshes) ~/Applications/Peak.app. It points at this checkout; nothing is copied, signed or uploaded.
# Usually run by scripts/install-mac.sh. PEAK_APP_DIR and PEAK_HOME override the app folder and data folder (tests).
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
uv_bin=$(command -v uv || true)
[[ -n "$uv_bin" ]] || { echo "Install uv first: brew install uv" >&2; exit 1; }
[[ -f "$repo/apps/web/out/index.html" ]] || { echo "Build the screens first: (cd apps/web && npm ci && npm run build)" >&2; exit 1; }

app_dir="${PEAK_APP_DIR:-$HOME/Applications}"
app="$app_dir/Peak.app"
bundle_id="${PEAK_BUNDLE_ID:-work.mturner.peak}"
version=$(git -C "$repo" describe --always 2>/dev/null || echo unknown)
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"

# The bundle's executable is a stub: the launch logic lives in the repo (scripts/peak-launch.sh) so it updates
# with git pull. Paths are fixed here because apps opened from Finder don't get the shell's PATH.
home_line=""
[[ -n "${PEAK_HOME:-}" ]] && home_line="export PEAK_HOME=$(printf '%q' "$PEAK_HOME")"
cat > "$app/Contents/MacOS/peak" <<SH
#!/bin/bash
export PEAK_APP_BUNDLE="\$(cd "\$(dirname "\$0")/../.." && pwd)"
export PEAK_REPO=$(printf '%q' "$repo")
export PEAK_UV=$(printf '%q' "$uv_bin")
$home_line
if [[ ! -f "\$PEAK_REPO/scripts/peak-launch.sh" ]]; then
  /usr/bin/osascript -e 'display alert "Peak couldn’t open" message "Peak’s files have moved. Run scripts/install-mac.sh from the Peak folder." as critical' >/dev/null 2>&1
  exit 1
fi
exec /bin/bash "\$PEAK_REPO/scripts/peak-launch.sh"
SH
chmod +x "$app/Contents/MacOS/peak"

cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Peak</string>
  <key>CFBundleDisplayName</key><string>Peak</string>
  <key>CFBundleIdentifier</key><string>$bundle_id</string>
  <key>CFBundleExecutable</key><string>peak</string>
  <key>CFBundleIconFile</key><string>Peak</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>2.0</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.education</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST

# Icon from the app's own 512 px icon (sips and iconutil ship with macOS).
icon_src="$repo/apps/web/public/icons/icon-512.png"
if command -v iconutil >/dev/null && [[ -f "$icon_src" ]]; then
  work=$(mktemp -d)
  set_dir="$work/Peak.iconset"
  mkdir -p "$set_dir"
  for s in 16 32 128 256 512; do
    sips -z $s $s "$icon_src" --out "$set_dir/icon_${s}x${s}.png" >/dev/null
    sips -z $((s*2)) $((s*2)) "$icon_src" --out "$set_dir/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$set_dir" -o "$app/Contents/Resources/Peak.icns" || echo "Icon not updated (iconutil failed); Peak still works." >&2
  rm -rf "$work"
fi

# Tell Finder and the Dock about the new name, icon and version now rather than at the next login.
touch "$app"
lsregister=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister
[[ -x "$lsregister" ]] && "$lsregister" -f "$app" >/dev/null 2>&1 || true
mkdir -p "$HOME/Library/Logs/Peak"
echo "Installed $app ($version). Open it from Finder or Spotlight, and drag it to the Dock to keep it there."
