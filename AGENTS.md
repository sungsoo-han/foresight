# ForeSight Repository Guidelines (for Automated Reviewers & Coding Agents)

This file summarizes the non-negotiable engineering and product invariants for ForeSight. Automated reviewers (such as Cursor BugBot, CodeRabbit, and GitHub Copilot) and coding agents should flag violations of these rules on pull requests.

## Architecture Overview
- `engine/` (Python 3.12, FastAPI, SQLite): polite scrapers, data validation, Monte Carlo election model, automated extractive candidate profiles, and API server.
- `ui/` (React 18, TypeScript, Vite): desktop and responsive web frontend.
- `app/` (Tauri 2, Rust): macOS desktop shell that spawns the bundled Python engine as a sidecar.
- `docs/`: design specification (`SPEC.md`), decisions (`DECISIONS.md`), scoring rubric (`RUBRIC.md`), and backtests (`BACKTEST.md`).

## Invariants to Enforce

1. **No hardcoded election years:**
   - Cycle-dependent logic must use `engine/forecast/cycle.py` (`current_cycle()`, `adapt_sources()`, `adapt_weights()`) and `forecast.cycle_year` / `forecast.cycle_phase` in the UI.
   - Flag any new hardcoded `2028` strings in scrapers, model code, API responses, or UI labels.

2. **No secrets, credentials, or local state in the repo:**
   - Never allow API keys, tokens, passwords, password hashes, `.env` files, or SQLite `.db` files to be committed.
   - Secrets belong only in `~/.foresight/keys.env` or runtime environment variables.

3. **Security & access control:**
   - Every write route (`POST`) in `engine/forecast/api/app.py` must use `require_writer`, `require_direct_refresh`, or `require_admin`.
   - When `has_admin_password()` is true, `POST /api/refresh` must remain blocked (`403`); manual refreshes must go through `POST /api/refresh/emergency` with brute-force throttling.
   - In `ui/src/api.ts`, do not overwrite an explicit `Authorization` header with the Tauri engine token.
   - In `app/src-tauri/src/lib.rs`, `open_source` must only allow public `http(s)` URLs (never loopback, private IPs, or local schemes), and `reveal_in_finder` must restrict paths to PDFs inside `~/Downloads`.

4. **Data integrity & polite scraping:**
   - Never bypass HTTP rate limiting in `engine/forecast/http_client.py` or reduce per-host gaps in `engine/forecast/config/settings.yaml` without justification.
   - Market weights in the model must respect `market_cap` (never exceed 20%).
   - Candidate stances and profiles must remain rule-based and extractive from primary sources, with no LLM-generated opinions.

5. **Verification commands:**
   - Engine tests: `cd engine && pytest -q`
   - UI typecheck & builds: `cd ui && npm run typecheck && npm run build && VITE_ENGINE_URL=same-origin VITE_READ_ONLY=1 npx vite build --outDir dist-web`
