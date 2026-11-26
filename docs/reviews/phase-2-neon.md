# Phase 2 Review — Forecast 2028

**Reviewer:** Gemini 4 Neon (PM / QC Partner)  
**Date:** 2026-11-25  
**Scope:** Phase 2 (Data layer) + verification of all 12 Phase 1 review fixes (`engine/forecast/scrapers/`, `clean/validate.py`, `db/`, `refresh.py`, `freshness.py`, `api/`, `__main__.py`, `app/src-tauri/src/lib.rs`, `ui/src/`, `engine/tests/`).

---

## 1. Automated Verification Results

| Check | Command | Result |
|---|---|---|
| Engine unit & API tests | `cd engine && .venv/bin/pytest -v` | **PASS** — 67 passed in 1.51s (1 benign Starlette `httpx`/`httpx2` deprecation warning) |
| UI TypeScript check | `cd ui && npx tsc -b --noEmit` | **PASS** — 0 errors |
| Tauri Rust check | `cd app/src-tauri && cargo check` | **PASS** — 0 warnings, 0 errors |
| Pollster alias audit | Python check on `engine/forecast/config/pollsters.csv` | **PASS** — 540 rows, 0 colliding aliases |
| Dynamic roster / no hard-coding | `grep` across `engine/forecast/`, `ui/src/`, `app/src-tauri/src/` | **PASS** — zero candidate-specific logic in code (only config YAML + one docstring example) |
| Offline fixture & edge-case audit | Python scripts against all saved fixtures + mocked fetch/TestClient | **FOUND 2 BLOCKERS, 4 IMPORTANT, 4 MINOR** (Section 4) |

*(No live requests were made to external websites.)*

---

## 2. Phase 1 Review Fixes Verification

All **12 of 12** findings from `docs/reviews/phase-1-neon.md` were verified as fixed:

1. **Fail-fast engine startup & UI error handling:** Fixed (`app/src-tauri/src/lib.rs:25-30, 138-159`; `ui/src/api.ts:39-45`; `ui/src/App.tsx:27-37, 94`).
2. **Socket bind before `FORECAST_ENGINE_READY` / TOCTOU port race:** Fixed (`engine/forecast/__main__.py:46-60`; `app/src-tauri/src/lib.rs:70-104`).
3. **`restart_engine` generation counter race:** Fixed (`app/src-tauri/src/lib.rs:33, 55-60, 93-95, 126-134`).
4. **CORS allowlist, per-launch bearer token, read-only mode:** Fixed (`engine/forecast/api/security.py:15-38`; `engine/forecast/api/app.py:44-45, 63, 83, 109`; `app/src-tauri/src/lib.rs:45-51, 73, 139`; `ui/src/api.ts:10, 20-27, 50`).
5. **Full-name `slugify()` + `have.add(c.id)` in `load_registry`:** Fixed (`engine/forecast/candidates.py:95-110`; `engine/forecast/clean/validate.py:116-133`).
6. **`pollsters.csv` alias collisions:** Fixed (`scripts/seed_pollsters.py:36-38`, regenerated `pollsters.csv` has 0 colliding aliases).
7. **Window dragging ACL permission:** Fixed (`app/src-tauri/capabilities/default.json:6` adds `core:window:allow-start-dragging`).
8. **`tokio::sync::watch` replacing 150 ms OS-thread polling loop:** Fixed (`app/src-tauri/src/lib.rs:23, 36, 140-158`).
9. **StrictMode listener leak, restart `.catch()`, URL trim, conditional `Content-Type`, `READ_ONLY` refresh:** Fixed (`ui/src/App.tsx:40, 82-89, 108`; `ui/src/api.ts:26, 49`).
10. **Test isolation (`keys_file()` + `settings.cache_clear()`):** Fixed (`engine/forecast/paths.py:45-51`; `engine/tests/conftest.py:18-21`).
11. **Tauri WebView CSP / devCsp:** Fixed (`app/src-tauri/tauri.conf.json:27-30`).
12. **Voteview freshness threshold alignment:** Fixed (`engine/forecast/config/settings.yaml:22` sets `[46080, 86400]`).

---

## 3. Spec §4.3 / §5.1–5.5 & Phase 2 Acceptance Check

- **Polite fetching (`scrapers/base.py`, `settings.yaml`):** Honest User-Agent (`Forecast2028/1.0 (personal research app)`), on-disk `requests-cache` SQLite cache (verified thread-safe via `SQLiteDict._lock` and non-mutating `CachedSession.request`), per-host lock + minimum gap (3.0 s default, 1.0 s Kalshi/Polymarket, 5.5 s GDELT), 15 s timeout, `[2, 6, 18]` s retry backoff on network errors / 5xx / 429 and no retry on other 4xx.
- **SQLite schema & migrations (`db/schema.sql`, `db/store.py`, `db/content.py`):** All Spec §5.2 tables plus Phase 2 state/proposal/provisional/bio/Voteview/GDELT tables, WAL mode, busy timeout, UTC ISO-8601 timestamps, YAML mirror sync with mtime check.
- **Freshness colors (`freshness.py`, `settings.yaml`):** Thresholds match Spec §5.5 for markets, polls/approval, economy/FEC, manual inputs, and content (with Voteview override); markets turn red after 2 consecutive failures; failed sources keep last good values.
- **Status changes never automatic:** Verified (`status.py` and `fec.py` only insert into `status_proposals`; `status_overrides` is written only on explicit `POST /api/notices/status:...?accept=true`).
- **FEC money missing-before-filing:** Verified (`fec.py` fetches totals/by-size only for tracked filers; non-filers stay absent/NULL).
- **POST route security (`api/security.py`, `api/app.py`):** All mutating POST routes (`/api/refresh`, `/api/notices/{key:path}`, `/api/manual`) require `require_writer` (read-only 403 + `hmac.compare_digest` bearer token 401); CORS restricted to explicit allowlist. *(See Finding #4 for API key redaction in public error fields.)*
- **Validation & parser compliance:** Two **blockers** found in the Wikipedia parsers/cleaners that corrupt real fixture data feeding the Phase 3 general-election model (Findings #1 and #2), plus four important bugs in provisional candidate handling, secret redaction, and dismissed notices (Findings #3–#6).

---

## 4. Quality Control Findings

Ordered from most severe to least severe. Every finding below was directly verified against the codebase and saved fixtures.

### 1. [Blocker] `parse_approval_page` ingests statewide, cabinet-official, and race-subgroup tables and overwrites nationwide presidential approval
- **Files:** `engine/forecast/scrapers/wiki_polls.py:99-121`, `engine/forecast/clean/validate.py:218-242`, `engine/forecast/refresh.py:136-149`
- **Problem:** `parse_approval_page` parses every table on `Opinion_polling_on_the_second_Trump_presidency` that has `Poll source`, `Date`, `Approve`, and `Disapprove` columns without checking the section heading path. On the saved Wikipedia fixture, 47 non-national / non-job-approval tables match those headers: 19 `Statewide job approval ratings` tables (`Alaska`…`Wisconsin`), 15 `Support for Trump cabinet officials` tables (`Marco Rubio`, `Pete Hegseth`, `Elon Musk`, `Mehmet Oz`, etc.), 1 pre-inauguration transition table, and 3 `Trump job approval by race` subgroup tables (`With White / Black / Hispanic Americans`) at the bottom of the page. Because `clean_approval` deduplicates with last-write-wins (`dedup[row["poll_key"]] = row` at `validate.py:238-241`), the bottom table (`With Hispanic Americans`) overwrites every nationwide `The Economist/YouGov` poll sharing that end date. Additionally, `clean_approval` omits Spec §5.3's `start_date <= end_date` check and `store_approval` omits the `wiki_revision` monotonicity guard on upsert.
- **Concrete failure:** Verified on `engine/tests/fixtures/approval/Opinion_polling_on_the_second_Trump_presidency.html`: 238 rows are stored instead of 191 nationwide rows. In the recent 60-day window feeding G1 Fundamentals (30% of the general-election model):
  - `The Economist/YouGov` 2026-11-06 is overwritten from nationwide `36% / 62%` (net `-26`) to Hispanic-only `32% / 64%` (net `-32`, 6 points off).
  - `The Economist/YouGov` 2026-10-26 is overwritten from nationwide `41% / 58%` (net `-17`) to Hispanic-only `38% / 60%` (net `-22`, 5 points off).
  - California-only `SurveyUSA` 2026-10-24 (`27% / 67%`, net `-40`) is injected as a national approval poll.
  - Across the full history, 29 nationwide Economist/YouGov polls are overwritten by Hispanic-only numbers and 47 statewide/cabinet rows pollute `approval_polls`.
- **Fix:** Filter `parse_approval_page` to tables under `"Nationwide job approval ratings"` (`path and "nationwide job approval" in path[0].lower()`) and exclude any heading containing `"transition"`. Add `start_date <= end_date` validation in `clean_approval` and `WHERE COALESCE(excluded.wiki_revision,0) >= COALESCE(approval_polls.wiki_revision,0)` in `store_approval`. Add a parser test verifying statewide/cabinet/race-subgroup tables are excluded and nationwide Economist/YouGov numbers survive.

### 2. [Blocker] Three-way general-election polls pass `clean_polls` as two-way matchups and overwrite real head-to-head polls
- **Files:** `engine/forecast/clean/validate.py:172, 185-188`, `engine/tests/test_validation.py:142-146`
- **Problem:** `clean_polls` checks `if len(mapped) != 2 or parties != {"D", "R"}:` using only *tracked* candidates (`mapped`), ignoring untracked third-party candidates (`Rodgers (I)`, `Smith (I)`) present in `numeric`. As a result, any three-way poll with two tracked major-party candidates and an untracked independent passes as a two-way D-vs-R matchup and—because it appears in a later table with the same `(poll_key, candidate_id)` and equal revision—overwrites the real two-way poll in `best[k]` (`validate.py:208-213`). The unit test `test_general_needs_two_way_d_vs_r` missed this because it only asserted `{r["matchup"]} == {"harris-vs-vance"}` (inside that test, `three` actually overwrote `ok` from `45/49` to `40/44`). Separately, `validate.py:172` (`if r.race != "general" and sum(numeric.values()) > 105:`) exempts general-election polls from Spec §5.3's `sum <= 105` rule.
- **Concrete failure:** Verified on `engine/tests/fixtures/wiki_polls/2028_United_States_presidential_election.html`: all 6 three-way `The Bulwark/Pablo Torre Finds Out/YouGov` polls (Oct 10–14, 2026) enter the clean rows and overwrite the real two-way polls from the same survey:
  - `buttigieg-vs-vance`: overwritten from `38%–36%` (**D+2**) to `34%–35%` (**R+1**, flipping the winner).
  - `newsom-vs-vance`: overwritten from `41%–36%` (**D+5**) to `37%–34%` (**D+3**).
  - `aoc-vs-vance`: overwritten from `40%–38%` (**D+2**) to `35%–35%` (**Even**).
- **Fix:** In `clean_polls`, require `len(numeric) == 2` as well as `len(mapped) == 2 and parties == {"D", "R"}` for `r.race == "general"`. Remove the `r.race != "general"` exemption on the `sum(numeric.values()) > 105` check. Update `test_general_needs_two_way_d_vs_r` to assert the exact stored shares (`45.0` and `49.0`) and row count (`2`).

### 3. [Important] Provisional candidates' auto-generated surname `short` poisons `Registry._alias` for base candidates and polls
- **Files:** `engine/forecast/db/content.py:70-74`, `engine/forecast/candidates.py:46-66`
- **Problem:** `provisional_candidates()` sets `short=r["name"].split()[-1]` (bare surname), and `Registry.__init__` indexes `c.short` as an alias and deletes any colliding alias as ambiguous. Because provisional candidates are auto-created from markets at ≥1%, their bare surname either deletes a base candidate's surname alias or hijacks surname-only poll columns.
- **Concrete failure:** Verified with `content.current_registry()`:
  - Adding `Ben Shapiro` (`short="Shapiro"`, present in the saved Kalshi `KXPRESNOMR-28` fixture) causes `reg.resolve("Shapiro (D)")` to return `None`, silently dropping Josh Shapiro's head-to-head polls (`2028_United_States_presidential_election.html` Table 16 uses `"Shapiro (D)"`).
  - Adding `Sarah Huckabee Sanders` (already auto-added on the builder's first live refresh, `short="Sanders"`) causes `reg.resolve("Sanders (I)")` to resolve to `sarah_huckabee_sanders`, misattributing surname-only Bernie Sanders poll columns to her.
- **Fix:** Do not index bare surnames as aliases for provisional candidates—omit `self.short` from `Candidate.all_names()` when `self.provisional` is `True` (or only match provisional candidates on full name / explicit aliases).

### 4. [Important] Secret API keys (`FRED_API_KEY`, `FEC_API_KEY`) leak in plaintext into `cache/failed/`, `source_state.last_error`, and unauthenticated `/api/sources`
- **Files:** `engine/forecast/scrapers/base.py:84, 125, 130, 133`, `engine/forecast/refresh.py:320, 323-325`
- **Problem:** `fred.py:51` and `fec.py:59, 76, 79` send secret API keys in the query string (`api_key=...`). On HTTP 4xx/5xx or invalid JSON, `base.py:125, 130` writes `r.url` verbatim to `cache/failed/*.txt`. On network errors (`ConnectionError`/`Timeout`), `requests` embeds the query string in `str(err)`, which `base.py:133` raises inside `FetchError`, `refresh.py:323-325` persists to `source_state.last_error` and `fetch_log.error`, and `GET /api/sources` / `GET /api/forecast` expose without authentication (including in Phase 6 public website mode).
- **Concrete failure:** Verified with mocked HTTP 500 and `ConnectionError` on `fred`: the `api_key` secret was written verbatim to `cache/failed/fred_*.txt` and returned inside `FetchError` (`source_state.last_error`).
- **Fix:** Redact `api_key` (and `token`/`key`) query parameter values in a helper in `base.py` before passing URLs to `save_failed()` or formatting exception strings into `FetchError`.

### 5. [Important] Dismissed "New name in markets" notices resurrect on the next refresh
- **Files:** `engine/forecast/db/store.py:104-112`, `engine/forecast/refresh.py:107-109`, `engine/forecast/api/app.py:98-99`
- **Problem:** Hiding an `unmatched:` notice sets `unmatched_names.context = 'dismissed'` (`app.py:99`). On the next refresh, `store_markets` calls `store.log_unmatched(name, f"{sid}:{market}", price, "new name in markets")`, and `store.py:111` updates `context=COALESCE(excluded.context, context)`, overwriting `'dismissed'` back to `'new name in markets'`.
- **Concrete failure:** Verified via `TestClient`: dismissing `unmatched:Dwayne 'The Rock' Johnson` removed it from `GET /api/notices`, and the next `store.log_unmatched(...)` call immediately brought it back.
- **Fix:** In `store.py:111`, preserve `'dismissed'` on conflict: `context=CASE WHEN context='dismissed' THEN 'dismissed' ELSE COALESCE(excluded.context, context) END`.

### 6. [Important] Provisional candidates are written to `market_prices` with `candidate_id = NULL` on their first refresh
- **Files:** `engine/forecast/clean/validate.py:83-93`, `engine/forecast/refresh.py:87-106, 386-388`
- **Problem:** `store_markets` inserts `market_prices` rows (`refresh.py:93`) before inserting newly discovered provisional candidates (`refresh.py:102-106`), so every new ≥1% market candidate has `candidate_id = NULL` on the refresh that discovers them. Despite the comment at `refresh.py:387` (`"Provisional candidates found in this refresh join the model immediately"`), the model cannot look up their market prices by `candidate_id` until a subsequent refresh.
- **Concrete failure:** Verified via `refresh.store_markets`: `stephen_miller` was inserted into `provisional_candidates`, while his `market_prices` row from that refresh was stored with `candidate_id=None`.
- **Fix:** Compute and insert provisional candidates from `c.new_names` *before* `store.insert_many("market_prices", c.rows)`, and backfill `row["candidate_id"]` on matching rows in `c.rows` (matching normalized `raw_name`).

### 7. [Minor] FEC fuzzy fallback matches wrong people by first-name prefix, misses suffixed names, and does not guard missing `candidate_id`
- **Files:** `engine/forecast/scrapers/fec.py:21-33`
- **Problem:** `parts[1].lower().startswith(first)` (`fec.py:26`) lacks a word boundary, so short first names match unrelated filers; `cand.name.split()[-1]` evaluates to `"jr."` for `"Donald Trump Jr."`; and `c.get("candidate_id")` is not checked for `None` before inserting into `fec_filings` (`NOT NULL` PK).
- **Concrete failure:** Verified on `fec.parse_search`: `"KHANNA, ROBERT"` matched `khanna` (Ro Khanna), `"RUBIO, MARCOS"` matched `rubio` (Marco Rubio), `"TRUMP, DONALD JR"` went unmatched, and `candidate_id=None` produced an invalid `FecRecord`.
- **Fix:** Skip rows without `candidate_id`, compare normalized first tokens (`first_tokens[0] == first`) instead of `startswith`, and strip generational suffixes (`jr`, `sr`, `ii`, `iii`) when extracting surnames.

### 8. [Minor] `LayoutChanged` logs `repr(ScrapeResult)` instead of raw HTTP response, and `voteview` skips `layout_guard`
- **Files:** `engine/forecast/refresh.py:290, 321-322`
- **Problem:** When `LayoutChanged` fires, `refresh.py:322` saves `repr(res)` (e.g., `ScrapeResult(source_id='wiki_polls', records=[], ...)`) instead of the raw HTML/JSON response required by Spec §5.3. Also, `voteview` is excluded from `layout_guard` at line 290, so an empty CSV with valid headers would succeed with 0 rows instead of keeping the last good data.
- **Concrete failure:** After a layout-change failure on a 0-record scrape, `cache/failed/` contains no raw response payload for debugging.
- **Fix:** Attach a raw response sample (or failed page HTML/JSON) to `ScrapeResult` for `save_failed` on `LayoutChanged`, and include `voteview` in `layout_guard` whenever `bioguide_ids` is non-empty.

### 9. [Minor] Unsynchronized `job.errors` mutation during concurrent refresh polling, plus `store.put_state` / `conn()` housekeeping
- **Files:** `engine/forecast/refresh.py:371-376`, `engine/forecast/api/app.py:73`, `engine/forecast/db/store.py:42-49, 124-132`
- **Problem:** Worker threads insert keys into `job.errors[sid] = err` while `GET /api/refresh/{job_id}` iterates `dict(j.errors)` without a lock, risking `RuntimeError: dictionary changed size during iteration` in CPython. Separately, `store.put_state` reads `get_state()` outside `_write_lock`, and `store.conn()` runs `migrate(c)` on every new worker thread and does not close replaced connections when `db_path()` changes.
- **Concrete failure:** Polling `/api/refresh/{job_id}` concurrently with a failing scraper can raise HTTP 500 (`RuntimeError`).
- **Fix:** Guard `job.sources`/`job.errors` mutations and snapshot reads with a lock; perform the `get_state` read inside `with tx()` in `put_state`; track migrated DB paths in a set so `migrate()` runs once per DB path and close old thread-local connections when switching paths.

### 10. [Minor] `ManualData.tsx` submits stale fields after switching input type; `Notices.tsx` drops errors and exposes write controls in `READ_ONLY` mode
- **Files:** `ui/src/components/ManualData.tsx:37-41, 58, 83-84`, `ui/src/components/Notices.tsx:11-14, 22-28`, `ui/src/components/Sidebar.tsx:32-39`
- **Problem:** Changing `"What"` in `ManualData.tsx:58` leaves previous type-specific values in `form`, so switching from `"In-party favorability"` to `"Party favorability gap"` submits stale `candidate_id`/`favorable`/`unfavorable` fields that get persisted to `manual_inputs.yaml` and SQLite; approval inputs also lack `min="20" max="80"`. In `Notices.tsx:11-14`, `act()` has no `catch` block, and `Sidebar.tsx` / `Notices.tsx` still show write actions when `READ_ONLY` is true.
- **Concrete failure:** Switching input types mid-entry saves polluted fields into `manual_inputs.yaml`; clicking Accept/Dismiss in read-only mode or on an API error causes an unhandled rejection with no UI feedback.
- **Fix:** Clear type-specific fields on type change in `ManualData.tsx` (and strip unused fields in `save()`/`validate_manual`), add `min="20" max="80"` to approval inputs, add error handling to `Notices.tsx:act()`, and hide write controls when `READ_ONLY` is true.
