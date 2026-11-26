# ForeSight

A Mac app that forecasts who wins the next US presidential election (configured for **2028**). It blends betting
markets, polls and fundamentals into one probability per candidate, shows a likely range instead of a fake-precise
number, and explains in plain English why each number moved. No paid data, no AI services.

- **UI:** React + TypeScript + Vite (`ui/`), shown in a **Tauri 2** window (`app/`). The same UI can be served as a website.
- **Engine:** Python 3.12 + FastAPI on `127.0.0.1` (`engine/`): scrapers, SQLite history, the model, explanations.
- **Docs:** the build spec (`docs/SPEC.md`), every change from it (`docs/DECISIONS.md`), phase notes (`docs/PROGRESS.md`),
  the compass rubric (`docs/RUBRIC.md`), the backtest (`docs/BACKTEST.md`), and the reviews by Gemini 4 Neon (`docs/reviews/`).

## Install the app (no Python needed)

1. Build it (below) or take `app/src-tauri/target/release/bundle/dmg/ForeSight_1.0.0_aarch64.dmg`.
2. Open the `.dmg` and drag **ForeSight** to Applications.
3. The build is unsigned: the first time, **right-click → Open**, then **Open** again. (Or System Settings → Privacy &
   Security → "Open Anyway".)
4. On first launch the app fetches everything (about a minute: Wikipedia is fetched politely, 3 s between requests),
   then refreshes every 15 minutes while open. Press **⌘R** to refresh, **⇧⌘R** to refresh every source.

Data lives in `~/Library/Application Support/ForeSight/` (database, cache, portraits, your manual inputs).
Optional free API keys (FRED, FEC) can be pasted in **Settings**; they're stored in `~/.foresight/keys.env` (mode 0600).

## Keep your installed copy up to date

```sh
scripts/install_local.sh    # build → quit the open ForeSight → replace /Applications/ForeSight.app → reopen
```

Your data (history, manual numbers, accepted notices, keys) lives in `~/Library/Application Support/ForeSight` and
`~/.foresight/`, so updates never touch it.

## Develop

Prerequisites: Python 3.12, Node 20+, Rust (stable), Xcode command-line tools.

```sh
cd engine && python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]' && cd ..
scripts/dev.sh          # engine + UI + Tauri window
scripts/dev.sh web      # engine + UI in the browser at http://localhost:5173
```

Tests (kept to the spec's acceptance checks; most checking is done live): `cd engine && .venv/bin/pytest`.
Backtest report: `engine/.venv/bin/python -m forecast.model.backtest` → `docs/BACKTEST.md`.

## Build the Mac app

```sh
scripts/build_mac.sh    # PyInstaller engine → Tauri sidecar → tauri build → .app and .dmg
```

## A new election cycle

Everything cycle-specific is config in `engine/forecast/config/`: `settings.yaml` (`app.cycle_year`), `sources.yaml`
(market tickers and slugs, Wikipedia pages), `calendar.yaml`, `weights.yaml` (dates), `candidates.yaml`. Candidates are
never hard-coded: anyone at 1%+ in the markets is added automatically as provisional.

## Website later

Run the engine on a server with `python -m forecast --host 0.0.0.0 --port 8000 --read-only --schedule`
(`FORECAST_ALLOWED_ORIGINS=https://your.site`), and build the UI with `VITE_ENGINE_URL=https://api.your.site VITE_READ_ONLY=1 npm run build`.
Below 900 px the sidebar becomes a top tab bar.
