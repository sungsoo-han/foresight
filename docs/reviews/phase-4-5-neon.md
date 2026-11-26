# Final Review (Phases 4 & 5) — ForeSight

**Reviewer:** Gemini 4 Neon (PM / QC Partner)  
**Date:** 2026-11-25  
**Scope:** Phase 4 (Content: 29 profiles, 29 × 12 stances, rubric, compass) + Phase 5 (UI screens, accessibility, Settings/keys security, portraits, Tauri shell & Mac `.dmg` packaging) + verification of all 13 Phase 3 fixes and Samuel's standing instructions.  
**Constraint check:** Read-only review; no application files modified; Mac app not launched; no live scrape/refresh run.

---

## 1. Automated Checks & Verification Summary

| Check | Command / Method | Result |
|---|---|---|
| Engine test suite | `cd engine && .venv/bin/pytest -q` | **PASS** — 80 passed (1 benign Starlette `httpx`/`httpx2` warning) |
| Content validator | `engine/.venv/bin/python scripts/check_content.py` | **PASS** — `checked 29 candidates: OK` |
| TypeScript typecheck | `cd ui && npx tsc -b --noEmit` | **PASS** — 0 errors |
| Phase 3 review fixes (13/13) | Line-by-line code inspection (`core.py`, `run.py`, `weights.py`, `inputs.py`, `why.py`, `content.py`, `candidates.py`, `weights.yaml`, `BACKTEST.md`, `DECISIONS.md`, `PROGRESS.md`) | **PASS — 13/13 fixed**, including the incumbency-aware Time-for-Change re-fit (`47.62 + 0.101·approval + 0.573·GDP + 4.01·first_term_incumbent`, excl. 2020; LOO RMSE 2.06, Brier 0.090) |
| Standing instructions | Codebase grep, config audit, visual inspection of `docs/screenshots/*.png` | **PASS** — 0 hard-coded candidate names in code; ForeSight rename complete (`com.foresight.app`, `~/Library/Application Support/ForeSight`, `~/.foresight/keys.env`, `ForeSight/1.0`); `cycle_year` in `settings.yaml`; subtle red/blue party accents on beige; consistent B&W Pillow portraits; 4-quadrant compass matching reference; Settings screen with source rationale; FEC weekly until filing; GDELT sequential rotation (3/run, 6 s gap) & 6 h 429 back-off |
| Mac packaging | Checked `scripts/build_mac.sh`, `app/src-tauri/{src/lib.rs,tauri.conf.json,capabilities/default.json}`, bundle outputs | **Built** — 39 MB PyInstaller sidecar, `ForeSight.app`, 42 MB `ForeSight_1.0.0_aarch64.dmg` (note: stale `Bellwether.app` / `Forecast 2028.app` still sit in `target/release/bundle/macos/`) |
| Quality control findings | Full Phase 4 + 5 audit + offline `TestClient` + visual screenshot review | **0 Blockers, 5 Important, 3 Minor** (Section 4) |

---

## 2. Phase 3 Review Fixes Verification (13/13)

1. **`GET /api/candidates/{id}` crash with 30-day `since` (`app.py:164-166`, `why.py:15-16, 126`):** Fixed — `ref_date` is passed separately and `moves_since` filters numeric values.
2. **`someone_else_party` divide-by-zero / `NaN` (`core.py:84`):** Fixed — falls back to `se["floor"]` when `tracked_market_sum <= 0` and caps at `0.95`.
3. **Dead-signal weight leakage (`core.py:164-165`):** Fixed — `available` checks `np.any(central_z[kk] != 0)`.
4. **Time-for-Change re-fit (`weights.yaml:30-31`, `inputs.py:195-197`, `BACKTEST.md:13`, `DECISIONS.md #16`):** Fixed — uses Abramowitz's `first_term_incumbent` dummy fitted on 1948–2024 excluding 2020 (`47.62, 0.101, 0.573, +4.01`; `first_term_incumbent_running: false` for 2028). Party race is now 68% D (60–75%) vs markets 69%.
5. **Dirichlet centered on uncapped weights (`core.py:67-68`):** Fixed — applies `cap_rows` to `b` before drawing from Dirichlet.
6. **`what_moved` roster residual (`run.py:101-113`):** Fixed — measures roster shift directly only when candidate sets differ, drops the catch-all bucket, and normalizes same-sign swaps.
7. **Missing `status == "nominee"` lock & 2-candidate `<3` collapse (`core.py:54, 195-199`, `BACKTEST.md:41`):** Fixed — locks `P_nom = 1.0` for `nominee`; `need = max(2, min(3, X.shape[1]))` fixes 2016 D backtest (Clinton 86%, Brier 0.020).
8. **Confirmed provisional candidate bare-surname aliasing (`db/content.py:74`, `candidates.py:50`):** Fixed — `from_market=True` keeps bare-surname aliasing disabled even after confirming.
9. **Party-odds identity drift (`core.py:290-299`):** Fixed — per-party proportional rescaling preserves the identity.
10. **Non-top-10 ranges & `market_pres` (`run.py:262-265`, `app.py:179-180, 190`):** Fixed on `/api/candidates/{id}` and `candidate_daily`. *(Note: `GET /api/candidates` list endpoint still leaves `p_pres=None` for #11+ — tracked as Finding #2 below.)*
11. **`half_life()` config read, early-state `n_eff_sample`, H2H electability noise (`weights.py:106-109`, `inputs.py:173`, `core.py:176, 227-252`):** Fixed.
12. **Empty-bullet slot stealing & negative-favorability sign (`why.py:60, 112-114`):** Fixed.
13. **Phase 3 documentation (`PROGRESS.md`, `DECISIONS.md`):** Fixed.

---

## 3. Phase 4 Content Audit (Profiles, Stances, Rubric)

- **Coverage:** All 29 candidates in `candidates.yaml` have a profile (`status: draft`) and all 12 issue stances. `docs/RUBRIC.md` and `engine/forecast/content/RUBRIC.md` are identical.
- **Manual spot-check (11 profiles + 8 stance files read in detail):** `harris`, `vance`, `aoc`, `rubio`, `ossoff`, `beshear` (profiles + all 12 stances each), plus `carlson`, `talarico`, `massie`, `walz`, `desantis` profiles and `massie`/`mcentee` stances.
  - **Neutrality & freshness:** Tone is notably even-handed and encyclopedic across both parties, with weaknesses attributed to named reporting. Facts reflect November 2026 events (2026 midterm outcomes, Ossoff/Rubio/Walz/Haley/Talarico/Trump Jr. declinations, Carlson leaving the GOP, Massie primary loss, 2025–26 legislation and foreign policy).
  - **Sentence citations:** Every prose sentence in `intro`, `record`, `path_to_win`, and `biggest_weakness` across all 29 profiles carries a valid `[n]` marker pointing to a real `http(s)` URL. All 7 politely spot-checked live URLs (PBS, CNBC, House, CNN, WVXU, Ossoff Senate press releases) returned HTTP 200.
  - **Rubric scoring consistency:** Programmatic sweep of all 29 stance files confirms scores track `RUBRIC.md` anchors consistently (including the gun-control-positive / gun-rights-negative social convention and the +2/+1 tariff convention). One minor exception: `beshear` `tax` has a written stance with both scores `null` (defensible given mixed gas-tax freeze vs. opposing corporate subsidies). `mcentee` has no public economic stances (3 social issues scored only), so he is honestly omitted from the compass.
  - **Content issues found:**
    - 20 of 29 profiles put `[n]` markers inside `compass_why`, which renders literally on the Compass screen (Finding #3).
    - `ossoff` stances link two Spanish-language `/es/` versions of Senate press releases (`stances/ossoff.yaml:69, 77`); 11 profiles list unused source entries in `sources` (Finding #8).

---

## 4. Quality Control Findings

Ordered from most severe to least severe. Every finding below was directly verified against the codebase, screenshots, or offline `TestClient` runs.

### 1. [Important] Accepting a "declined" or "withdrawn" status proposal hides the candidate from the Candidates index, contradicting the UI footnote
- **File:** `ui/src/screens/Candidates.tsx:24-25, 54-55`
- **Problem:** `byParty` filters with `list.filter((c) => c.party === p && (c.in_top10 || !out(c)))` where `out(c)` checks `declined`/`withdrawn`. Directly underneath, lines 54–55 state: *"People who have said they won't run stay listed once you accept that change in Notices, with their history kept."*
- **Concrete failure:** Once Samuel accepts any of the 6 pending "declined" proposals in Notices (Ossoff, Rubio, Walz, Haley, Talarico, Trump Jr.) and refreshes, they drop out of the top 10 (`in_top10 = false`) and `out(c)` becomes `true`, making them vanish from the Candidates index and chip strip with no way to open their profile or view their history.
- **Fix:** Keep declined/withdrawn candidates in the Candidates index (for example, listed below active contenders in each party column with their `declined`/`withdrawn` tag) instead of filtering them out.

### 2. [Important] Non-top-10 candidates show `—` instead of ranges on the Candidates index, and "See on the compass" opens an invisible dot
- **Files:** `engine/forecast/api/app.py:126-143`, `ui/src/screens/Compass.tsx:13, 18-19`
- **Problem:**
  1. `GET /api/candidates` (`app.py:139, 142`) sets `p_pres=b.p_pres if b else None` from the top-10 `board` only (ignoring `latest_details()["details"]["candidates"]`, which stores `p_pres`, `p_pres_lo`, `p_pres_hi` for all active candidates) and sorts #11+ alphabetically despite the Candidates headline saying *"by party and chance to win."*
  2. `CompassScreen` defaults to `onlyTop = true` (`Compass.tsx:13, 18`). Navigating from a non-top-10 profile via *"See {short} on the compass"* selects that candidate in the side panel (`sel`), while `pts` filters to `in_top10` only.
- **Concrete failure:** Visible in `docs/screenshots/candidates-index.png` (Kemp, DeSantis, Haley, Hawley, etc. all show `—` in alphabetical order). Clicking *"See Shapiro on the compass"* displays Shapiro in the right panel while his dot is absent from the chart until the user clicks *"Everyone tracked"*.
- **Fix:** In `app.py:candidates()`, populate `p_pres` for non-top-10 candidates from `latest_details()` and sort by descending median probability before alphabetical fallback. In `Compass.tsx`, automatically switch `onlyTop` to `false` (or include `sel` in `pts`) whenever `pick` is not in the top 10.

### 3. [Important] Raw `[n]` citation markers appear on the Compass screen (20/29 profiles), and adjacent `[1][4]` profile citations fuse visually into `14`
- **Files:** `ui/src/screens/Compass.tsx:41`, `engine/forecast/profiles.py:89`, `engine/forecast/content/profiles/*.yaml` (20 files, incl. `harris.yaml:10`, `ossoff.yaml:10`), `ui/src/components/Cite.tsx:13-15`, `scripts/check_content.py:11`
- **Problem:** (a) 20 profile YAMLs include `[n]` markers in `compass_why`, and `Compass.tsx:41` renders `{sel.why}` verbatim without stripping or linking them. `check_content.py` doesn't validate `compass_why`. (b) `Cite.tsx:14` renders adjacent markers like `[1][4]` and `[1][6]` as consecutive `<sup><a>` elements with only 1 px padding and no separator.
- **Concrete failure:** Visible in `docs/screenshots/compass.png` (Harris's compass card reads `...single-payer health care. [7][8]`) and `docs/screenshots/profile-harris.png` (`PATH TO WIN ... 14` and `BIGGEST WEAKNESS ... 16` on a profile with only 8 sources).
- **Fix:** Strip `[n]` markers from `compass_why` in `profiles.py:compass_point()` (and/or remove them from the 20 YAML files and enforce in `check_content.py`). In `Cite.tsx`, display brackets (`[1]`) or insert a comma/space between adjacent superscripts so `[1][4]` reads `1, 4` or `[1][4]`.

### 4. [Important] `restart_engine` orphans the old PyInstaller Python process in the packaged Mac app
- **Files:** `engine/forecast/__main__.py:35`, `app/src-tauri/src/lib.rs:72, 126-134, 161-166`
- **Problem:** In the packaged `--onefile` build, Tauri spawns PyInstaller's bootloader, which spawns the Python worker with `--parent-pid <Tauri PID>`. In `__main__.py:35`, the watchdog evaluates `(pid is not None and not alive(pid)) or (pid is None and os.getppid() != parent)`. Because `pid` is always set, `os.getppid() != parent` is never checked. When `restart_engine` runs `stop_engine()`, `child.kill()` terminates the PyInstaller bootloader while Tauri remains alive.
- **Concrete failure:** Clicking *"Restart engine"* leaves the old Python engine running in the background holding its socket and SQLite connection until ForeSight quits completely, alongside the newly spawned engine.
- **Fix:** Change `__main__.py:35` to `if (pid is not None and not alive(pid)) or os.getppid() != parent: os._exit(0)` so the worker exits within 2 s whenever either Tauri quits or its PyInstaller parent is killed.

### 5. [Important] `GET /api/settings` exposes the host data path in read-only mode, and `set_api_key` creates `keys.env` non-atomically before `chmod(0600)`
- **Files:** `engine/forecast/api/app.py:252-255, 266-272`, `engine/forecast/config_loader.py:52-61`, `ui/src/screens/Settings.tsx:56`
- **Problem:** (a) Under `FORECAST_READ_ONLY=1` (hosted website mode), unauthenticated `GET /api/settings` still returns `data_dir=str(data_dir())` and `Settings.tsx:56` displays it. (b) `set_api_key` writes `kf.write_text(...)` directly (creating a new file with default umask `0644`) before calling `kf.chmod(0o600)`. (c) `app.py:269` only rejects `\n\r= `, allowing tabs, quotes, or other control characters into `keys.env`.
- **Concrete failure:** Verified via offline `TestClient`: `GET /api/settings` leaks the local filesystem path when `FORECAST_READ_ONLY=1`; `POST /api/settings/keys` with `"abc\tdef"` returns HTTP 200; and on initial save `keys.env` is briefly world-readable and non-atomic.
- **Fix:** Return `data_dir=""` (and hide the *"Your data"* row in `Settings.tsx`) when `read_only()` is true. In `set_api_key`, create a sibling temp file via `os.open(..., os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)` (ensuring `~/.foresight` is `0o700`) and atomically `os.replace`. Validate key values against printable non-whitespace ASCII without `=` or quotes.

### 6. [Minor] `Markdown.tsx` doesn't render `*italic*`, leaving literal asterisks in the Compass rubric dialog
- **Files:** `ui/src/components/Markdown.tsx:6`, `engine/forecast/content/RUBRIC.md:19, 91, 102`
- **Problem:** `inline()` only parses `**bold**` and `` `code` ``, not `*italic*`.
- **Concrete failure:** Clicking *"How dots are placed"* on the Compass screen shows raw `*inferred*`, `*up*`, `*down*`, and `*right-populist*`.
- **Fix:** Add `*[^*]+*` → `<em>...</em>` to `inline()` in `Markdown.tsx`.

### 7. [Minor] Accessibility, state-hygiene, and UX rough edges across Forecast, Issues, Candidates, Settings, and Notices
- **Files:** `ui/src/screens/Forecast.tsx:31-58, 63, 96`, `ui/src/screens/Issues.tsx:12, 17`, `ui/src/screens/Candidates.tsx:16-21`, `ui/src/screens/Settings.tsx:65-68`, `engine/forecast/api/app.py:261`, `ui/src/components/Notices.tsx:12-17`
- **Problem:**
  - `Forecast.tsx:96`: `<button role="row">` inside `role="table"` replaces the button role in screen readers and lacks `role="cell"` on children; line 56 renders `(27%–41%)` with two `%` signs instead of `rangeTxt()`; line 63 hard-codes `2028` in the RealClearPolling URL instead of `forecast.cycle_year`.
  - `Issues.tsx:17`: `data.issue_label.toLowerCase()` renders `"AI & tech"` as `"Where they stand on ai & tech."`.
  - `Candidates.tsx:17-21` & `Issues.tsx:12`: fetch errors are never cleared on later successful loads, and rapid clicks lack stale-request cancellation.
  - `Settings.tsx:65-68`: `SourceCard.toggle` has no `catch` handler (silent unhandled rejection on error), and `app.py:261` allows `POST /api/settings/sources/ddhq?enabled=true` without a `DDHQ_API_KEY` (verified HTTP 200).
  - `Notices.tsx:14`: Accepting a status change or hiding a provisional candidate does not re-run the model or note *"Applies on next refresh"* (unlike `ManualData.tsx:42`), so the Forecast board still shows declined candidates until Samuel presses ⌘R.
- **Fix:** Use a semantic `<table>` with a `<button>` inside the candidate name cell (or proper `role="cell"`), use `rangeTxt()` and `forecast.cycle_year`, preserve `"AI"` casing in `Issues.tsx`, clear errors and ignore stale responses in `Candidates.tsx`/`Issues.tsx`, catch toggle errors + guard `ddhq` without a key in `app.py:261`, and tell the user to refresh (or trigger a fast local model re-run) after accepting a notice.

### 8. [Minor] Non-atomic portrait writes, stale `.app` bundles in `target/release/bundle/macos/`, and minor content cleanup
- **Files:** `engine/forecast/portraits.py:63`, `app/src-tauri/target/release/bundle/macos/`, `engine/forecast/content/stances/ossoff.yaml:69, 77`, `engine/forecast/content/profiles/*.yaml` (11 files)
- **Problem:**
  - `portraits.py:63` writes directly via `p.write_bytes(...)`; concurrent `prefetch` and `/api/photo/{cid}` requests on first launch can race and serve a partial JPEG.
  - `app/src-tauri/target/release/bundle/macos/` still contains older `Bellwether.app` and `Forecast 2028.app` alongside `ForeSight.app`.
  - `stances/ossoff.yaml:69, 77` points to `/es/` Spanish press-release URLs; 11 profiles contain unused `sources` entries (mostly cited only in `compass_why`).
- **Fix:** Write portraits to a temp file and atomically `os.replace`, delete the two stale `.app` bundles from `target/release/bundle/macos/`, swap the two `/es/` links to English URLs, and prune unused source entries when Samuel reviews the drafts.
