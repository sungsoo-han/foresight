#!/bin/sh
# Dev placeholder sidecar: runs the engine from source. scripts/build_mac.sh replaces this
# with the PyInstaller binary for release builds. Walks up from wherever Tauri copied it
# until it finds the repo's engine/.venv.
d="$(cd "$(dirname "$0")" && pwd)"
while [ "$d" != "/" ]; do
  if [ -x "$d/engine/.venv/bin/python" ]; then exec "$d/engine/.venv/bin/python" -m forecast "$@"; fi
  d="$(dirname "$d")"
done
echo "forecast-engine dev wrapper: engine/.venv not found" >&2; exit 1
