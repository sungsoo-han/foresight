# <img src="app/src-tauri/icons/icon.png" alt="ForeSight logo" width="32" height="32" align="absmiddle" /> ForeSight

ForeSight is an open-source desktop and web application for tracking and forecasting U.S. elections (currently configured for the **2028 presidential race**). It combines prediction markets, public polling, economic fundamentals, congressional voting records, and primary-source policy statements into one place, showing likely probability ranges rather than false precision and explaining in plain English why each number moved.

## Why I Built ForeSight

This project exists to help people make informed decisions whenever they participate in the political process. Right now, ForeSight focuses on the U.S. presidential election, with the goal of expanding to congressional midterms and other races over time.

The current media environment is more fragmented than at any point in modern history. Voters are increasingly divided along conservative and liberal lines across a wide range of issues, and public trust in government and media institutions is at an all-time low. ForeSight is designed to help with two practical questions: understanding where the candidates actually stand on the record, and understanding why a particular candidate is likely to win.

Garry Kasparov once observed:

> "The point of modern propaganda isn't only to misinform or push an agenda. It is to exhaust your critical thinking, to annihilate truth."

Much of today's pushback against institutional propaganda has taken a populist form rather than a libertarian one. Instead of asking readers to sort through dozens of competing outlets and debate the incentives behind each source, ForeSight brings together the most neutral parameters and public datasets available into one transparent tool. Every number is computed from explicit, inspectable rules and linked back to primary sources, with no paid data dependencies and no AI-generated commentary. Feature ideas and data-source suggestions are always welcome.

## Why It Is Open Source

Any forecasting or political information tool should be open to inspection. Making ForeSight open source allows anyone to verify how probabilities, issue positions, and compass placements are calculated, run the application on their own machine, and contribute improvements. If you want to test different assumptions, add a data source, fix a scraper, or expand coverage to new races, feel free to fork the repository and submit a pull request.

## What Is Inside

- **UI (`ui/`):** React, TypeScript, and Vite, packaged as a macOS desktop app with **Tauri 2** (`app/`). The same responsive interface can also be served as a mobile-friendly website.
- **Engine (`engine/`):** Python 3.12 and FastAPI. Handles polite data collection, SQLite storage, the Monte Carlo forecasting model, automated extractive candidate profiles, and plain-English explanations.
- **Documentation (`docs/`):** Architecture specification (`docs/SPEC.md`), design decisions (`docs/DECISIONS.md`), issue-scoring rubric (`docs/RUBRIC.md`), and historical backtests (`docs/BACKTEST.md`).

## Quick Start (Run Locally)

### Prerequisites

- Python 3.12
- Node.js 20+
- Rust (stable) and Xcode Command Line Tools (only required for the macOS desktop app)

### Run in the Browser

```sh
cd engine
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cd ..

scripts/dev.sh web
```

This starts the Python engine and opens the web interface at `http://localhost:5173`.

### Run the macOS Desktop App

```sh
scripts/dev.sh
```

To build a standalone macOS `.app` and `.dmg`:

```sh
scripts/build_mac.sh
```

To install or update your local `/Applications/ForeSight.app` copy while preserving your local database and settings:

```sh
scripts/install_local.sh
```

Note: Local builds are unsigned. On first launch, right-click **ForeSight.app**, select **Open**, and confirm (or allow it under **System Settings > Privacy & Security**).

## Data, Scheduling, and Privacy

- Local application data lives in `~/Library/Application Support/ForeSight/` on macOS (or `~/.foresight/` on Linux/Windows).
- By default, scheduled refreshes run every **4 hours** (six times per day), and rolling pull/snapshot records are retained locally for up to **24 hours**.
- All core data sources are free and public (Kalshi, Polymarket, Wikipedia polling tables, Voteview roll calls, GovInfo congressional bills, FRED/DBnomics economic data, and Wikipedia pageviews).
- Optional API keys (such as free `FRED_API_KEY`, `FEC_API_KEY`, `FORESIGHT_CONTACT`, or an optional paid `DDHQ_API_KEY`) can be configured in `~/.foresight/keys.env` (file mode `0600`) or through the app's **Settings** screen. Keys are never stored in the repository.

## Self-Hosting as a Website

You can serve both the API and the static UI from a single read-only server process that refreshes automatically on the 4-hour schedule:

```sh
# 1. Build the read-only web UI
cd ui
VITE_ENGINE_URL=same-origin VITE_READ_ONLY=1 npx vite build --outDir dist-web
cd ..

# 2. Start the read-only scheduled server
cd engine
FORECAST_STATIC_DIR=../ui/dist-web \
  .venv/bin/python -m forecast --host 0.0.0.0 --port 8080 --read-only --schedule
```

### Password-Protected Manual Refresh (Optional)

In read-only web mode, public visitors cannot trigger live scrapes. If you want an admin-only emergency refresh button in the toolbar, generate a salted `scrypt` password hash and store it in `~/.foresight/keys.env` (or as an environment variable, never in git):

```sh
cd engine
.venv/bin/python -c 'from forecast.api.security import hash_admin_password; print("FORECAST_ADMIN_PASSWORD_HASH=" + hash_admin_password("YOUR_PASSWORD"))'
```

## Contributing

Contributions are welcome, including code, scraper maintenance, new issue-scoring rules, anchor roll-call votes, and data-source proposals.

- Candidate rosters, issue definitions, and scoring rules live in `engine/forecast/config/` and `engine/forecast/content/`.
- Scoring rules must remain general and evidence-based (no candidate-specific overrides), and rule changes should include regression tests.
- Run the test suite before opening a pull request:

```sh
cd engine && .venv/bin/pytest
```

*Disclaimer: ForeSight is an independent, non-partisan open-source research project. Forecast probabilities are statistical estimates based on public data and are not financial, betting, or voting advice.*
