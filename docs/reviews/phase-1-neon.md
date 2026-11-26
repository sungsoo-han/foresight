# Phase 1 Review — Forecast 2028

**Reviewer:** Gemini 4 Neon (PM / QC Partner)  
**Date:** 2026-11-25  
**Scope:** Phase 1 (Skeleton) + config files written for later phases (`engine/`, `ui/`, `app/src-tauri/`, `scripts/`, `docs/`).

---

## 1. Automated Verification Results

| Check | Command | Result |
|---|---|---|
| Engine unit tests | `cd engine && .venv/bin/pytest -v` | **PASS** — 2 passed in 0.18s (1 benign Starlette `httpx`/`httpx2` deprecation warning) |
| UI TypeScript check | `cd ui && npx tsc -b --noEmit` | **PASS** — 0 errors |
| UI production build | `cd ui && npx vite build` (to `/tmp`) | **PASS** — built in 250ms; `@tauri-apps/api` cleanly code-split behind `inTauri()` |
| Tauri Rust check | `cd app/src-tauri && cargo check` | **PASS** — 0 warnings, 0 errors |
| Config integrity | Python validation script on YAML/CSV + fixtures | **PASS** on YAML cross-refs; **FAIL** on `pollsters.csv` alias collisions & `slugify()` collisions (see Findings #5 & #6) |

---

## 2. Spec & Instruction Compliance Check

### Phase 1 Acceptance Check (Spec §12)
- **Folder layout (§2.3):** Matches spec cleanly across `app/`, `ui/`, `engine/`, `scripts/`, `docs/`.
- **Engine skeleton:** FastAPI app runs with `--port 0` / `--port N`, serves `/api/health` and seed `/api/forecast` from `config/seed_snapshot.yaml` (all 10 candidates and party odds match Spec §3.3 verbatim).
- **UI shell:** Vite + React 18 + TS, `tokens.css` matches Spec §10.1 color tokens exactly, Newsreader and Inter `.woff2` fonts bundled locally for offline use, toolbar + 220px sidebar + 4 screens + faded-grey-tail headline verified in `docs/screenshots/phase1-forecast.png`.
- **Tauri 2 shell:** 1280×820 window (min 1024×700), overlay title bar, `Forecast` menu with `⌘R` / `⇧⌘R`, dev mode (`FORECAST_ENGINE_PORT`) and sidecar mode implemented. *(Window dragging is currently broken due to a missing capability permission — see Finding #7.)*

### Non-Negotiable Rules (Spec §0) & Samuel's Overrides
1. **Mac app first, website later:** Separable HTTP/JSON boundary, dynamic Tauri imports, responsive `<900px` top tab bar in `app.css`. *(See Findings #4 and #9 for CORS and website auto-refresh adjustments needed before Phase 6.)*
2. **Python does all data work:** Confirmed; UI only talks to `/api/*`.
3. **No AI API costs:** Confirmed; zero AI SDKs or calls anywhere in `pyproject.toml`, `package.json`, or source.
4. **Free data only:** Confirmed; `sources.yaml` has `ddhq.enabled: false` and `realclearpolling.enabled: false`.
5. **Dynamic roster / no hard-coded candidate names (Samuel's override):** Confirmed in application code. `grep` across `engine/forecast/`, `ui/src/`, `app/src-tauri/src/`, and `scripts/` found zero hard-coded candidate logic (only an inline format comment `# "Vance (R)"` in `candidates.py:71`). All candidate data lives in `config/*.yaml`.
6. **Market cap ≤ 20%:** Confirmed in `weights.yaml` (`market_cap: 0.20`, all anchor market weights = `0.20`).
7. **Ranges & someone else:** Supported in `schemas.py`, `types.ts`, and `seed.py`.
8. **Politeness & resilience settings:** `settings.yaml` matches Spec §0.10 and §4.3 (`Forecast2028/1.0 (personal research app)`, 3.0s default host gap, 1.0s API gap, 15s timeout, `[2, 6, 18]` retry backoff, 6 workers, `layout_guard_ratio: 0.5`).
9. **Visual style (Samuel's override):** Beige/light warm grey tokens, Newsreader serif, faded grey tail `.tail`, muted compass quadrant tints + darker quadrant label inks ready in `tokens.css`.

### Config Audit vs Spec Tables
- **`weights.yaml` vs Spec §6.2, §6.3, §6.4, §6.5, §6.7, §8, S8, S9:** Every single weight anchor, date, sum (1.00), `market_cap` (0.20), `longshot_exponent` (1.15), `softmax_k` (1.6), `fundamentals` coefficients (`47.3`, `0.107`, `0.54`, `-4.3`), `mood` weights (`0.4/0.2/0.2/0.2`, shrink `0.8`), `electability` cap (`3.0`) & shrink anchors, `simulation` parameters (`20000 / 1000 / 2000`, `sigma_now: 8.0`, `sigma_election_day: 3.0`, `ec_gap_mean: 1.0`, `ec_gap_sd: 2.0`, `third_party: 0.01`, `dirichlet_concentration: 60`, `k_lognormal_sd: 0.15`), `poll_half_life_days` (`14` / `7`), `endorsement_points`, and `structural_points` matches the spec exactly. *(Note for Phase 3: Spec S8 specifies that the 25-point `president` endorsement applies to Republicans only — enforce that in the model code.)*
- **`settings.yaml` vs Spec §4.1, §4.3, §5.3, §5.5:** All refresh intervals, freshness thresholds, and validation parameters match the spec. *(Minor spec-inherited quirk: `voteview` refreshes every 30 days (`43200` min) while its `content` freshness group turns amber at 14 days (`20160` min) — see Finding #12.)*
- **`seed_snapshot.yaml` vs Spec §3.3:** All 10 candidates and party odds match the spec table exactly.
- **`candidates.yaml`, `endorsements.yaml`, `structural.yaml`, `calendar.yaml`:** 29 candidates; all `candidate_id` references in `endorsements.yaml`, `structural.yaml`, and `seed_snapshot.yaml` resolve cleanly; zero ambiguous aliases among the 29 base candidates.
- **`schemas.py` vs `types.ts`:** Hand-mirrored TypeScript interfaces match every Pydantic model and field name.

---

## 3. Quality Control Findings

Findings are ordered from most severe to least severe. No Phase 1 blockers were found for continuing into Phase 2, **provided** Findings #1–#7 are fixed before or during early Phase 2 (especially #5 and #6 before Phase 2 scrapers/DB ingest, and #4 before adding mutating `POST` routes).

### 1. [Important] Engine startup failure traps the UI on "Loading…" for 60s, then forever
- **Files:**
  - `app/src-tauri/src/lib.rs:65-68, 86-101, 137-140`
  - `ui/src/api.ts:32-43`
  - `ui/src/App.tsx:23-30`
- **Problem:**
  1. In `lib.rs:86-101`, `engine_port` loops for the full 60-second timeout even if `start_engine` already failed in `setup()` (`last_error` set, `child` is `None`) or the sidecar terminated immediately (`CommandEvent::Terminated`).
  2. When `engine_port` eventually rejects, `ui/src/api.ts:33` awaits `engineBase()` *outside* the `try { ... } catch { throw new EngineDown(...) }` block, so a raw Tauri error string propagates instead of `EngineDown`.
  3. `ui/src/App.tsx:27-29` only sets `engineDown = true` when `e instanceof EngineDown`, silently dropping all other errors.
- **Concrete failure:** If the sidecar binary is missing or crashes on boot, the user stares at `"Loading…"` for 60 seconds and then remains stuck on `"Loading…"` permanently — `EngineDownScreen` and its `"Restart engine"` button never render.
- **Recommended fix:**
  - Track a terminal failure/exit state in `Engine` (e.g., `failed: bool` or a `watch` channel) so `engine_port` returns `Err(last_error)` immediately when `start_engine` fails or the child terminates before ready.
  - Move `const base = await engineBase();` inside the `try/catch` in `ui/src/api.ts:33` so Tauri startup failures throw `EngineDown`, and ensure `App.tsx:load()` handles non-`EngineDown` failures explicitly instead of swallowing them.

### 2. [Important] `FORECAST_ENGINE_READY` fires *before* Uvicorn opens the TCP socket, plus TOCTOU port race
- **Files:**
  - `engine/forecast/__main__.py:38-52`
  - `app/src-tauri/src/lib.rs:23-28, 38-58`
- **Problem:**
  - Verified directly in the venv's `uvicorn.server.Server.startup`: Uvicorn executes `await self.lifespan.startup()` (which triggers FastAPI's `@app.on_event("startup")` in `__main__.py:47-49`) **before** calling `loop.create_server(...)` to bind and listen on the TCP socket.
  - Additionally, both `lib.rs:23-28` (`free_port()`) and `__main__.py:38-41` bind port `0`, immediately close the socket, and pass that port number to Uvicorn — a TOCTOU race during cold PyInstaller startup.
- **Concrete failure:** Tauri can mark `ready = true` and release the UI's first `GET /api/forecast` before the socket is accepting connections (causing `ECONNREFUSED` / `EngineDown` on launch). If another process claims the port in the race window, Uvicorn prints `FORECAST_ENGINE_READY` and then exits with `OSError: Address already in use`.
- **Recommended fix:** Let Tauri pass `--port 0` (drop Rust's `free_port()`), bind a real `socket.socket` in `__main__.py` and pass it directly to `uvicorn.Server(config).run(sockets=[sock])` (closing the TOCTOU window), and print `FORECAST_ENGINE_READY port=<port>` only after the listening socket is active (or have `lib.rs` parse `port=` from stdout and verify TCP connect / `GET /api/health` before setting `ready = true`). Also replace deprecated `@app.on_event("startup")` with FastAPI `lifespan` or a `uvicorn.Server` hook.

### 3. [Important] `restart_engine` race allows the killed sidecar's `Terminated` event to clobber the new sidecar
- **Files:** `app/src-tauri/src/lib.rs:48-82, 103-107`
- **Problem:** `restart_engine` calls `stop_engine` (`child.kill()`) and immediately calls `start_engine`, overwriting `state.child` with the new process. Moments later, the old sidecar's async reader task receives `CommandEvent::Terminated` and unconditionally executes `*st.ready = false; *st.child = None;` (lines 66–67). `start_engine` also never clears `state.last_error`.
- **Concrete failure:** Restarting the engine from the UI can race with the old process's exit event, flipping `ready` back to `false` for the healthy new sidecar and dropping its `CommandChild` handle so `stop_engine` on app exit leaks an orphaned engine process.
- **Recommended fix:** Add a monotonic `generation: u64` counter to `Engine`, increment it in `start_engine` (clearing `last_error`), capture it in the reader task, and ignore `Stdout`/`Stderr`/`Terminated` events whose generation does not match the current generation.

### 4. [Important] Permissive CORS (`allow_origins=["*"]`) is unsafe for local mutating endpoints and the Phase 6 website
- **Files:** `engine/forecast/api/app.py:13`
- **Problem:** `CORSMiddleware` sets `allow_origins=["*"]`, `allow_methods=["*"]`, `allow_headers=["*"]`. Even on `127.0.0.1`, any untrusted website open in Samuel's browser (Safari/Firefox do not enforce Private Network Access, and dev mode uses predictable port `8765`) can issue cross-origin `POST` requests with `Content-Type: application/json`. Worse, `app.py` is designed to be deployed directly for the Phase 6 website, where `ui/src/api.ts` already plans mutating routes (`POST /api/manual`, `POST /api/notices/{key}`, `POST /api/refresh?force=true`).
- **Concrete failure:** Once Phase 2 adds mutating endpoints, any web page visited while the Mac app is running—or any external client on the Phase 6 public site—can inject fake manual inputs, accept/dismiss candidate notices, or force-refresh upstream scrapers and burn API quotas.
- **Recommended fix:**
  1. Replace `allow_origins=["*"]` with an explicit local allowlist (`tauri://localhost`, `https://tauri.localhost`, `http://tauri.localhost`, `http://localhost:5173`, `http://127.0.0.1:5173`), extendable via an env var (`FORECAST2028_CORS_ORIGINS`) for Phase 6.
  2. Before exposing mutating `POST` routes in Phase 2, add a per-launch shared bearer token passed from Tauri to the sidecar (and handed to the UI via IPC) for desktop mode, plus a read-only mode flag (`FORECAST2028_READ_ONLY=1`) for the public website deployment.

### 5. [Important] `slugify()` uses only the surname, causing immediate ID collisions on real 2028 market fixtures
- **Files:** `engine/forecast/candidates.py:93-108`
- **Problem:** `slugify(name)` returns only the last word (`parts[-1]`). Verified directly against the saved live fixtures in `engine/tests/fixtures/`:
  - Kalshi `KXPRESNOMR-28` has `'Donald J. Trump'` at `1.4%` (`>= 1%`) and Polymarket `republican-presidential-nominee-2028` has `'Ivanka Trump'` at `1.1%` (`>= 1%`) — **both** slugify to `"trump"`.
  - Kalshi `KXPRESNOMR-28` has `'Ben Shapiro'`, which slugifies to `"shapiro"`, colliding directly with base candidate `Josh Shapiro` (`id: shapiro`).
  - Further collisions exist in the fixtures for Obama, Murphy, Scott, and Kennedy.
  - Additionally, `load_registry()` (`candidates.py:96-98`) checks `if c.id not in have:` without calling `have.add(c.id)`, so duplicate IDs in `extra` are not deduplicated.
- **Concrete failure:** On the very first Phase 2 live refresh with provisional candidate auto-creation (DECISIONS.md #1), real ≥1% market candidates sharing a surname will collide on primary key in `provisional_candidates` or silently drop/overwrite each other.
- **Recommended fix:** Slugify using the full normalized name (e.g., `"_".join(parts)[:32]` → `donald_j_trump`, `ivanka_trump`, `ben_shapiro`), add collision suffixing if a generated slug already exists, and call `have.add(c.id)` inside `load_registry()`.

### 6. [Important] `scripts/seed_pollsters.py` creates 37 colliding aliases in `pollsters.csv`
- **Files:** `scripts/seed_pollsters.py:36`, `engine/forecast/config/pollsters.csv:2-541`
- **Problem:** `seed_pollsters.py:36` blindly splits joint pollster names on `/` and adds each half to `aliases`. Verified on `pollsters.csv`:
  - **37 aliases** collide with standalone primary pollsters — e.g., `University of Massachusetts Department of Political Science/YouGov` (`grade_weight=0.856`, `house_lean=0.0`) claims alias `YouGov`, colliding with standalone `YouGov` (`1.0`, `+2.89`); `The New York Times/Siena College` (`1.0`, `+1.08`) claims `Siena College`, colliding with standalone `Siena College` (`0.928`, `+0.31`).
  - **8 aliases** are claimed by multiple different pollsters (`The Washington Post` by 3 rows; `Global Strategy Group` by 5 rows).
- **Concrete failure:** In Phase 2/3, pollster weighting and house-lean adjustment will either apply the wrong grade/lean to major standalone pollsters (`YouGov`, `Siena College`, `CBS News`, `Public Opinion Strategies`) or discard their alias as ambiguous and fall back to the `0.5` unknown-pollster default.
- **Recommended fix:** Stop splitting `/` joint pollsters into individual partner names in `seed_pollsters.py`, drop any alias that equals another pollster's primary name or appears more than once, and regenerate `pollsters.csv`.

### 7. [Important] Mac window cannot be dragged by its overlay toolbar (`core:window:allow-start-dragging` missing)
- **Files:** `app/src-tauri/capabilities/default.json:6`, `ui/src/components/Toolbar.tsx:7-9`, `app/src-tauri/tauri.conf.json:19-20`
- **Problem:** The window uses `"titleBarStyle": "Overlay"` with `"hiddenTitle": true` and relies on `data-tauri-drag-region` on the toolbar to drag the window. Verified against `app/src-tauri/gen/schemas/acl-manifests.json`: `core:default` (`core:window:default`) does **not** grant `core:window:allow-start-dragging`.
- **Concrete failure:** Clicking and dragging the toolbar in the native Mac app is blocked by Tauri's ACL, leaving the window immovable.
- **Recommended fix:** Add `"core:window:allow-start-dragging"` to `permissions` in `app/src-tauri/capabilities/default.json`.

### 8. [Minor] `tokio_sleep` in `lib.rs` spawns a new OS thread every 150 ms
- **Files:** `app/src-tauri/src/lib.rs:109-116`
- **Problem:** Each 150 ms wait tick spawns both a new `std::thread::spawn` and a `spawn_blocking` task (up to 400 OS threads during a 60 s wait).
- **Concrete failure:** Unnecessary OS thread churn during sidecar startup or timeouts.
- **Recommended fix:** Replace the polling loop with a `tokio::sync::watch` / `Notify` signaled by the sidecar event task (or at minimum drop the inner `std::thread::spawn` and sleep directly in `spawn_blocking`).

### 9. [Minor] React StrictMode listener leak, unhandled restart rejection, and Phase 6 website refresh behavior
- **Files:** `ui/src/App.tsx:59-79, 96`, `ui/src/api.ts:20-21, 38`
- **Problem:**
  - `App.tsx:73-78` registers the Tauri `menu-refresh` listener asynchronously without a `cancelled` flag; under `<React.StrictMode>` (`main.tsx:8`), the first mount's cleanup runs before the promise resolves, leaking a duplicate listener.
  - `App.tsx:59-63` calls `POST /api/refresh` every 15 minutes even in web mode; in Phase 6 (website), where the server refreshes on a schedule (Spec §12), every open browser tab should poll `GET /api/forecast` instead of triggering server refreshes.
  - `App.tsx:96` calls `api.restartEngine().then(...)` without `.catch()`, causing an unhandled promise rejection if restart fails.
  - `api.ts:21` does not trim a trailing `/` from `VITE_ENGINE_URL` (would produce `//api/...` 404s), and `api.ts:38` sends `Content-Type: application/json` on `GET` requests (triggering unnecessary CORS preflights).
- **Concrete failure:** Duplicate `⌘R` handler in dev; client tabs hammering `POST /api/refresh` on the future website; unhandled rejection on banner restart failure.
- **Recommended fix:** Add a `cancelled` flag to the Tauri listener effect, `.catch()` on line 96, strip trailing slashes on `VITE_ENGINE_URL`, only attach `Content-Type: application/json` when `init?.body` is set, and plan a read-only/web flag so website clients refresh via `GET /api/forecast`.

### 10. [Minor] Test isolation gaps in `paths.py` and `config_loader.py`
- **Files:** `engine/forecast/paths.py:45-46`, `engine/forecast/config_loader.py:34-36`, `engine/tests/conftest.py:11-14`
- **Problem:** `keys_file()` hard-codes `Path.home() / ".forecast2028" / "keys.env"`, ignoring `FORECAST2028_HOME`. Meanwhile `settings()` is decorated with `@functools.lru_cache(maxsize=1)` and is never cleared between tests.
- **Concrete failure:** Once Samuel saves real FRED/FEC keys in `~/.forecast2028/keys.env`, tests will silently read his live keys; tests overriding `settings.yaml` in `tmp_path` will read stale cached settings from earlier tests.
- **Recommended fix:** Allow `keys_file()` to honor `FORECAST2028_HOME` (or a `FORECAST2028_KEYS_FILE` env var) and call `settings.cache_clear()` in `conftest.py`'s `isolated_home` fixture.

### 11. [Minor] Tauri WebView CSP is disabled (`"csp": null`)
- **Files:** `app/src-tauri/tauri.conf.json:24`
- **Problem:** `"csp": null` turns off Content Security Policy in the WebView.
- **Concrete failure:** Low immediate risk in Phase 1, but once Phase 2/4 renders externally sourced Wikipedia text/URLs, any XSS bug would have unrestricted access to Tauri IPC commands.
- **Recommended fix:** Define a restrictive CSP allowing `'self'` and `http://127.0.0.1:*` (e.g., `"default-src 'self'; connect-src 'self' http://127.0.0.1:*; img-src 'self' http://127.0.0.1:* data:; style-src 'self' 'unsafe-inline'"`).

### 12. [Minor] Voteview refresh interval (30 days) exceeds its `content` green freshness threshold (14 days)
- **Files:** `engine/forecast/config/settings.yaml:21, 30`
- **Problem:** `voteview` has `group: content` and `refresh_min: 43200` (30 days), while `freshness.content` turns amber at `20160` min (14 days). (Inherited from a mismatch between Spec §4.1 S13 and §5.5.)
- **Concrete failure:** In Phase 2+, Voteview's sidebar dot will sit in amber for 16 out of every 30 days during normal operation, creating false-alarm staleness noise.
- **Recommended fix:** Either lower `voteview.refresh_min` to `10080`–`14400` (7–10 days) or give Voteview its own freshness thresholds (e.g., `[43200, 86400]`) and record the choice in `docs/DECISIONS.md`.
