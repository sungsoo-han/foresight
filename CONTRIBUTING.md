# Contributing to ForeSight

Thank you for your interest in contributing to ForeSight. Whether you are fixing a scraper, adding a neutral public data source, improving the UI, or helping expand coverage to congressional midterms and other races, contributions are welcome.

## Project Principles

All contributions should preserve ForeSight's core principles:

1. **Neutrality and primary sources:** Every probability, issue stance, and compass score must come from explicit, inspectable rules and public primary sources (voting records, bills, polling averages, economic indicators, prediction markets, or attributed public statements). Do not add AI-generated commentary or partisan editorializing.
2. **Dynamic election cycles:** Do not hardcode a specific election year (such as `2028`) into logic or UI copy. Use `current_cycle()` in `engine/forecast/cycle.py` and `forecast.cycle_year` in the UI so the app rolls forward cleanly across cycles.
3. **Polite data collection:** Respect rate limits and per-host request gaps configured in `engine/forecast/config/settings.yaml`. Prefer official, free, public APIs with no paid dependencies required to run the app.
4. **No secrets in the repository:** Never commit API keys, passwords, password hashes, or local database files.

## Local Development Setup

### Prerequisites
- Python 3.12+
- Node.js 20+
- Rust (stable) and Xcode Command Line Tools (only needed if working on the macOS Tauri wrapper in `app/`)

### Engine (Python / FastAPI)
```sh
cd engine
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

### UI (React / TypeScript / Vite)
```sh
cd ui
npm ci
npm run typecheck
npm run build
```

To run the engine and UI together locally:
```sh
# Terminal 1
cd engine && .venv/bin/python -m forecast --port 8765

# Terminal 2
cd ui && npm run dev
```

## Pull Request Process

1. Fork the repository and create a descriptive branch off `main`.
2. Keep pull requests focused on one clear change.
3. Add or update unit tests in `engine/tests/` for backend, scraper, model, or rubric changes.
4. Run both test suites before opening your PR:
   - `cd engine && .venv/bin/pytest`
   - `cd ui && npm run typecheck && npm run build`
5. Include screenshots for any UI changes and primary-source links for any candidate, stance, or rubric updates.
6. All contributions are licensed under the Apache License 2.0 (see `LICENSE`).
