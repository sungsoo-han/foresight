#!/usr/bin/env bash
# Build ForeSight and install (or update) it in /Applications, then reopen it.
# Your data stays in ~/Library/Application Support/ForeSight and is never touched by an update.
#   scripts/install_local.sh            → build + install + reopen
#   scripts/install_local.sh --no-build → install the last build only
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/app/src-tauri/target/release/bundle/macos/ForeSight.app"
DEST="/Applications/ForeSight.app"

[ "${1:-}" = "--no-build" ] || "$ROOT/scripts/build_mac.sh" --app-only

was_running=0
if pgrep -f "ForeSight.app/Contents/MacOS/foresight" >/dev/null; then
  was_running=1
  osascript -e 'tell application "ForeSight" to quit' >/dev/null 2>&1 || true
  for _ in $(seq 1 20); do pgrep -f "ForeSight.app/Contents/MacOS/foresight" >/dev/null || break; sleep 0.5; done
  pkill -f "ForeSight.app/Contents/MacOS/foresight" 2>/dev/null || true
fi

rm -rf "$DEST.new" && ditto "$APP" "$DEST.new"
rm -rf "$DEST" && mv "$DEST.new" "$DEST"
xattr -dr com.apple.quarantine "$DEST" 2>/dev/null || true
# Make Finder and the Dock pick up a changed icon straight away.
touch "$DEST"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$DEST" >/dev/null 2>&1 || true
echo "Installed $(defaults read "$DEST/Contents/Info.plist" CFBundleShortVersionString 2>/dev/null) to $DEST"
[ "${NO_OPEN:-0}" = "1" ] || TMPDIR="$(getconf DARWIN_USER_TEMP_DIR 2>/dev/null || echo /tmp)" open -a "$DEST"
