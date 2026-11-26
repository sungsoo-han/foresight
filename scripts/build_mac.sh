#!/usr/bin/env bash
# Release build: PyInstaller engine → Tauri sidecar → tauri build → .app and .dmg (unsigned).
# Output: app/src-tauri/target/release/bundle/{macos,dmg}/
# Unsigned builds: first launch with right-click → Open (see README).
#   scripts/build_mac.sh            → .app and .dmg
#   scripts/build_mac.sh --app-only → .app only (skips the .dmg step, which briefly opens a Finder window)
set -euo pipefail
BUNDLES="app,dmg"; [ "${1:-}" = "--app-only" ] && BUNDLES="app"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$HOME/.cargo/bin:$PATH"
TRIPLE="$(rustc -vV | sed -n 's/^host: //p')"
PY="$ROOT/engine/.venv/bin/python"

echo "▸ 1/4 Building the engine with PyInstaller ($TRIPLE)"
cd "$ROOT/engine"
rm -rf build dist
"$PY" -m PyInstaller --noconfirm --clean --onefile --name forecast-engine \
  --paths "$ROOT/engine" \
  --add-data "forecast/config:forecast/config" \
  --add-data "forecast/content:forecast/content" \
  --add-data "forecast/db/schema.sql:forecast/db" \
  --add-data "forecast/db/migrations:forecast/db/migrations" \
  --add-data "forecast/assets:forecast/assets" \
  --collect-submodules uvicorn --collect-submodules forecast --collect-submodules reportlab \
  --hidden-import requests_cache --hidden-import lxml.etree --hidden-import lxml.html \
  --exclude-module scipy --exclude-module matplotlib --exclude-module tkinter --exclude-module IPython \
  --exclude-module pytest --exclude-module PyInstaller \
  launcher.py >/dev/null
cp dist/forecast-engine "$ROOT/app/src-tauri/binaries/forecast-engine-$TRIPLE"
ls -lh "$ROOT/app/src-tauri/binaries/forecast-engine-$TRIPLE"

echo "▸ 2/4 Smoke-testing the engine binary"
"$ROOT/app/src-tauri/binaries/forecast-engine-$TRIPLE" --port 0 > /tmp/f28-smoke.log 2>&1 &
SP=$!
for _ in $(seq 1 120); do grep -q FORECAST_ENGINE_READY /tmp/f28-smoke.log && break; sleep 0.5; done
PORT="$(sed -n 's/.*FORECAST_ENGINE_READY port=//p' /tmp/f28-smoke.log | head -1)"
curl -sf "http://127.0.0.1:$PORT/api/health" && echo
kill "$SP" 2>/dev/null || true

echo "▸ 3/4 Building the UI"
cd "$ROOT/ui" && npm ci --no-audit --no-fund >/dev/null && npm run build >/dev/null

echo "▸ 4/4 Building the Mac app"
# CI=true makes the .dmg step skip its Finder AppleScript (which opened a window and launched the app).
cd "$ROOT/app" && npm ci --no-audit --no-fund >/dev/null && CI=true npx tauri build --bundles "$BUNDLES"
ls -lh "$ROOT/app/src-tauri/target/release/bundle/"*/
