"""Run the engine: python -m forecast [--port N] [--host 127.0.0.1] [--watch-parent] [--read-only].

The engine binds and listens on its own socket first (port 0 = any free port), then prints
`FORECAST_ENGINE_READY port=<port>` so the Tauri shell can hand the port to the UI with no race.
FORECAST_ENGINE_TOKEN (env) protects the POST routes; FORECAST_READ_ONLY=1 (or --read-only) turns them off
for the public website."""
from __future__ import annotations

import argparse
import os
import socket
import sys


def _watch_parent(pid: int | None = None) -> None:
    """Exit when the Mac app goes away. The app passes its own PID (--parent-pid): in the packaged build
    PyInstaller's launcher sits between the app and this process, so our direct parent is not the app."""
    import threading
    import time

    parent = os.getppid()

    def alive(p: int) -> bool:
        try:
            os.kill(p, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True

    def loop() -> None:
        while True:
            time.sleep(2)
            # Either the app is gone, or our launcher (PyInstaller bootloader) was killed by "Restart engine".
            if (pid is not None and not alive(pid)) or os.getppid() != parent:
                os._exit(0)

    threading.Thread(target=loop, daemon=True, name="parent-watch").start()


def _setup_logging() -> None:
    """engine.log in the data folder (rotated at 1 MB). FORECAST_LOG_LEVEL=info also logs every request."""
    import logging
    from logging.handlers import RotatingFileHandler

    from .paths import data_dir
    level = os.environ.get("FORECAST_LOG_LEVEL", "warning").upper()
    h = RotatingFileHandler(data_dir() / "engine.log", maxBytes=1_000_000, backupCount=2)
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    # `kill -USR1 <pid>` writes every thread's stack to engine.log (for diagnosing a stuck refresh).
    import faulthandler
    import signal
    faulthandler.register(signal.SIGUSR1, file=open(data_dir() / "engine.log", "a"), all_threads=True)
    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).setLevel(level)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--schedule", action="store_true",
                    help="refresh due sources on a wall-clock schedule inside the engine (Mac app sidecar and website server).")
    ap.add_argument("--read-only", action="store_true")
    ap.add_argument("--watch-parent", action="store_true",
                    help="exit when the launching process goes away")
    ap.add_argument("--parent-pid", type=int, default=None, help="exit when this process (the Mac app) goes away")
    args = ap.parse_args()
    if args.parent_pid or args.watch_parent:
        _watch_parent(args.parent_pid)
    _setup_logging()
    if args.read_only:
        os.environ["FORECAST_READ_ONLY"] = "1"

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((args.host, args.port))
    sock.listen(128)
    port = sock.getsockname()[1]

    import uvicorn

    from .api.app import create_app
    app = create_app(schedule=args.schedule)
    # Any automated profile missing or built by older rules: build it now, in the background (top candidates first).
    import threading
    from . import refresh
    threading.Thread(target=refresh.build_missing_profiles, daemon=True, name="profiles-startup").start()
    config = uvicorn.Config(app, log_level=os.environ.get("FORECAST_LOG_LEVEL", "warning").lower(), log_config=None)
    server = uvicorn.Server(config)
    # The socket is already listening, so connections queue in its backlog until Uvicorn accepts them.
    print(f"FORECAST_ENGINE_READY port={port}", flush=True)
    server.run(sockets=[sock])


if __name__ == "__main__":
    sys.exit(main())
