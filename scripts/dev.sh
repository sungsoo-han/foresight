#!/usr/bin/env bash
# Dev mode: engine (from source, fixed port) + Vite UI + Tauri window.
#   scripts/dev.sh          -> all three
#   scripts/dev.sh web      -> engine + UI in the browser (http://localhost:5173), no Tauri
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${FORECAST_ENGINE_PORT:-8765}"
TOKEN="${FORECAST_ENGINE_TOKEN:-$(openssl rand -hex 24)}"
export FORECAST_ENGINE_PORT="$PORT" VITE_ENGINE_PORT="$PORT" FORECAST_ENGINE_TOKEN="$TOKEN" VITE_ENGINE_TOKEN="$TOKEN"
export PATH="$HOME/.cargo/bin:$PATH"

[ -x "$ROOT/engine/.venv/bin/python" ] || { echo "Run: cd engine && python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'"; exit 1; }
[ -d "$ROOT/ui/node_modules" ] || (cd "$ROOT/ui" && npm install)
[ -d "$ROOT/app/node_modules" ] || (cd "$ROOT/app" && npm install)

# Tauri needs a sidecar at the target-triple name even in dev (the engine runs from source here).
TRIPLE="$(rustc -vV 2>/dev/null | sed -n 's/^host: //p')"
SIDE="$ROOT/app/src-tauri/binaries/forecast-engine-$TRIPLE"
[ -e "$SIDE" ] || cp "$ROOT/app/src-tauri/binaries/forecast-engine-dev.sh" "$SIDE"

pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT INT TERM

(cd "$ROOT/engine" && exec .venv/bin/python -m forecast --port "$PORT" --schedule) & pids+=($!)
(cd "$ROOT/ui" && exec npx vite --port 5173 --strictPort) & pids+=($!)

for _ in $(seq 1 50); do curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null && break; sleep 0.2; done

if [ "${1:-}" = "web" ]; then
  echo "Engine on :$PORT, UI on http://localhost:5173"; wait
else
  (cd "$ROOT/app" && npx tauri dev --no-watch)
fi
