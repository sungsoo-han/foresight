# UX/UI & Motion Polish Review — ForeSight

**Reviewer:** Gemini 4 Neon (PM / QC Partner)  
**Date:** 2026-11-25  
**Scope:** Claude Fable 5.2 UX/UI & motion polish pass (`ui/src/styles/motion.css`, `ui/src/motion.tsx`, `ui/src/useApi.ts`, `ui/src/components/{Skeleton,RefreshBar,SourceLink,PullHistory}.tsx`, `ui/src/links.ts`, and edits across `ui/src/App.tsx`, `ui/src/screens/*`, `ui/src/components/*`, `ui/src/styles/*`, `ui/index.html`) plus the two newly wired features: in-app source windows (`ui/src/links.ts` → `open_source` in `app/src-tauri/src/lib.rs`) and pull history / per-source reliability (`GET /api/pulls` and `GET /api/reliability` in `engine/forecast/api/app.py`, migration `001_forecast_job.sql`).  
**Constraint check:** Read-only review (wrote this file only); Mac app not launched; no `POST /api/refresh` executed against the live engine.

---

## 1. Automated Checks & Verification Summary

| Check | Command / Method | Result |
|---|---|---|
| TypeScript typecheck | `cd ui && npx tsc -b --noEmit` | **PASS** — 0 errors |
| Production UI build | `cd ui && npx vite build` | **PASS** — built in 348 ms (66 modules) |
| Read-only website build | `cd ui && VITE_READ_ONLY=1 npx vite build --outDir /tmp/foresight-ro-dist` | **PASS** — built in 319 ms |
| Engine test suite | `cd engine && .venv/bin/pytest -q` | **PASS** — 80 passed |
| Live DB pull-history inspection | Read-only SQLite query against `~/Library/Application Support/ForeSight/forecast.db` + offline `TestClient` on a temp copy | **FOUND ISSUE** — all 3 pre-migration forecasts have `job_id IS NULL`, splitting every historical pull into 2 rows (Finding #1) |
| Tauri 2 menu & IPC inspection | Checked `app/src-tauri/src/lib.rs`, `capabilities/default.json`, and installed `tauri-2.12.7` / `wry-0.57.4` source | **PASS on menu collision** (`Menu::default` does not bind `⌘1–⌘5`) and **PASS on remote IPC isolation** (`capabilities/default.json` limits to `["main"]` + Tauri blocks remote custom commands); **FOUND ISSUES** in `open_source` navigation/host guards & reader usability (Finding #2) |

---

## 2. UX & Editorial Coherence Assessment

Overall, the motion and UI polish hits Samuel's brief remarkably well:
- **Calm editorial aesthetic preserved:** All motion tokens (`--ease`, `--ease-data`, `--mark: #EFE9CD` wheat highlighter flash) stay strictly inside the beige/grey/muted-red-blue palette from `SPEC.md §10`. No bounce, shimmer, or heavy drop shadows. Faded grey headline tails remain on their own line across every screen, and portraits stay black-and-white with graceful fade-in over initials.
- **Lively, purposeful feedback:** The first-paint `#boot` shell in `index.html` eliminates white launch flashes; the first-launch checklist (`FirstNumbers`) with per-source progress glyphs and clean hand-off into the cascaded board feels genuinely alive; the toolbar `RefreshBar` + sidebar pulsing dots show progress without clutter; `useFlip` row gliding and `Flash` highlighter marks make refreshes legible; and `useApi` read-through caching eliminates flicker on repeat visits.
- **`prefers-reduced-motion` coverage is thorough:** Both `motion.css:172-179` (collapsing durations/delays and hiding runners, pulses, and pings) and JS guards (`reducedMotion()` in `motion.tsx` and `Forecast.tsx:32`) shut motion off cleanly while keeping state changes visible.
- **Main UX friction to fix before shipping:**
  1. **"Recent pulls" looks broken on Samuel's existing database:** Every pre-migration refresh appears twice — once as "Recalculated" (with forecast numbers, no sources) and once as "N of M sources" (with no forecast numbers), sometimes out of timestamp order. Accepting a few Notices also floods the 6-row visible panel with "Recalculated" rows.
  2. **Source reader windows are a dead end once you click a link inside them:** Clicking a `target="_blank"` link inside a cited article does nothing, and following a normal link leaves no way to go Back (no toolbar, and trackpad swipe-back is off by default in Wry).

---

## 3. Quality Control Findings

Ordered from most severe to least severe. Every finding below was directly verified in code, build output, or read-only database inspection.

### 1. [Important] "Recent pulls" splits every pre-migration refresh into two rows (one "Recalculated", one without a forecast), mis-orders timestamps, and misses display-only pulls
- **Files:** `engine/forecast/db/migrations/001_forecast_job.sql:1-3`, `engine/forecast/api/app.py:238-263`, `ui/src/components/PullHistory.tsx:8, 24, 59-64`, `ui/src/screens/Forecast.tsx:115`, `ui/src/screens/Settings.tsx:23`
- **Problem:**
  1. `001_forecast_job.sql` adds `forecasts.job_id` as `NULL` without backfilling existing forecasts against `fetch_log`. On Samuel's database (verified: 3 `fetch_log` jobs and 3 `forecasts` rows, all with `job_id IS NULL`), `GET /api/pulls` splits each past refresh into two separate entries: a `kind="recalc"` row labeled **"Recalculated"** (with leader + party odds, zero sources) and a `kind="pull"` row (with source counts, no leader or party odds). Half of "Recent pulls" is "Recalculated" rows.
  2. `app.py:262` sorts by `started_at`, whereas `PullHistory.tsx:59` renders `finished_at ?? started_at`. Because the model finishes mid-job before display sources (`wiki_bios`, `gdelt`) finish, Forecast #1 (`02:31:23Z`) sorts *above* Job `07a866644dcc` (`started_at=02:30:48Z`, `finished_at=02:31:59Z`), showing `02:31:23` above `02:31:59` in the list.
  3. Accepting status proposals in Notices (`app.py:110` calls `refresh.MODEL_HOOK(None)`) writes one `job_id IS NULL` row per click, quickly filling all 6 visible rows (`VISIBLE = 6`) with "Recalculated" rows and pushing real data pulls below the fold.
  4. `PullHistory` (`Forecast.tsx:115`) and `reliability` (`Settings.tsx:23`) only pass `version={forecast.created_at}` to `useApi`. When a refresh runs only display sources or retries failed sources without re-running the model (`refresh.py:429-435`), `forecast.created_at` does not change, so the pull that just finished does not appear until a later model refresh or page remount.
- **Concrete failure:** Verified on a read-only copy of Samuel's DB: `GET /api/pulls` returns `"Recalculated"` above its own headless `"8 of 10 sources"` pull with inverted displayed timestamps (`02:31:23Z` over `02:31:59Z`); retrying failed `fec`/`gdelt` sources leaves "Recent pulls" stale.
- **Fix:** Backfill `forecasts.job_id` (or pair `job_id IS NULL` forecasts within a pull's `[started_at, finished_at + 10s]` window in `app.py:pulls()`), sort by `finished_at ?? started_at`, keep notice recalculations out of (or collapsed in) "Recent pulls" so actual source pulls stay prominent, and include `job?.finished_at` in the `version` prop passed to `PullHistory` and `SettingsScreen`.

### 2. [Important] `open_source` lacks navigation/host guards and leaves source windows without `target="_blank"` or Back navigation; `sourceClick` breaks web modifier clicks
- **Files:** `app/src-tauri/src/lib.rs:162-180`, `ui/src/links.ts:62-82`
- **Problem:**
  1. `open_source` (`lib.rs:168-179`) checks `http`/`https` only on the initial URL and does not reject local hosts (`localhost`, `127.0.0.1`, `::1`, `tauri.localhost` — note `tauri-2.12.7/src/webview/mod.rs:2743` classifies `https://tauri.localhost/` as a local origin) and sets no `.on_navigation(...)` callback, so an external page can redirect to `http://127.0.0.1:<port>` or trigger macOS custom URI schemes (`smb://`, `ssh://`, `tel:`, etc.). *(Verified: `capabilities/default.json` restricts IPC to `["main"]` and Tauri 2 blocks custom commands from remote origins, so remote pages cannot invoke ForeSight commands.)*
  2. `WebviewWindowBuilder` sets no `.on_new_window(...)` handler, and `wry-0.57.4/src/lib.rs:878` defaults `back_forward_navigation_gestures` to `false`. Inside an opened source window, clicking any `target="_blank"` link silently does nothing, and following a normal link gives no way to go Back (no toolbar and swipe-back is off). Clicking links repeatedly also opens unbounded `source-0`, `source-1`, … windows without reusing or focusing an existing window.
  3. On the website (`ui/src/links.ts:77-82`), `sourceClick` unconditionally calls `e.preventDefault()` and `window.open(...)` even outside Tauri, breaking native browser `⌘`-click (background tab) and `Shift`-click (new window) on `<SourceLink>` and `<Cite>`.
- **Concrete failure:** Clicking a link inside a cited Wikipedia or news page that uses `target="_blank"` silently fails; navigating to a linked page traps the reader with no Back action; and `⌘`-clicking any citation on the web build forces focus to a new tab instead of opening in the background.
- **Fix:** In `lib.rs:open_source`, reject loopback/`*.localhost` hosts, add `.on_navigation(...)` allowing only public `http(s)` URLs, add `.on_new_window(...)` to navigate the reader (or open a guarded reader window), enable `.enable_back_forward_navigation_gestures(true)` (or reuse a single named reader window / focus existing URL windows), and cap total open source windows. In `links.ts:sourceClick`, return early when `!api.inTauri()` so native `<a target="_blank" rel="noopener noreferrer">` works on the web, and reject non-`http(s)` URLs before opening.

### 3. [Important] Stale-response cache poisoning and `keep: true` previous-screen flash in `useApi`
- **Files:** `ui/src/useApi.ts:23-45`
- **Problem:**
  1. Line 33 runs `cache.set(key, d)` **before** checking `if (live)`. If an older request (e.g., before a refresh bumped `version`, or before `reload()` bumped `nonce`) resolves after a newer request for the same `key`, the stale response overwrites `cache` with outdated data.
  2. With `keep: true` (`CandidatesScreen`, `IssuesScreen`), switching `A (loaded) → B (already cached) → C (uncached)` before B's background re-read settles leaves `state` still pointing at `A` (since B was read directly from `cache` on line 41), so `previous` (`state.data` on line 42) reverts the dimmed screen back to `A` instead of `B` while `C` loads.
- **Concrete failure:** A slow pre-refresh response arriving after a post-refresh response poisons the cache so revisiting that tab or chip shows pre-refresh numbers; rapid `A → B (cached) → C (uncached)` chip clicks visibly flash Candidate A back on screen while Candidate C loads.
- **Fix:** Move `cache.set(key, d)` inside `if (live)` (or track a per-key monotonic request counter so only the latest request updates `cache`), and track the last rendered `{ key, data }` in a ref so `previous` always equals what was just on screen.

### 4. [Important] Website build (`VITE_READ_ONLY=1`) issues: `⌘1–⌘5` / `⌘R` hijack browser shortcuts, stuck first-launch state on seed DB, and misleading toolbar controls
- **Files:** `ui/src/App.tsx:69-70, 113, 132-135, 148-160`, `ui/src/screens/Forecast.tsx:49`, `ui/src/components/Toolbar.tsx:17-22`, `ui/src/components/Sidebar.tsx:28`
- **Problem:**
  1. `App.tsx:148-160` binds `⌘1–⌘5` on `window` without checking `api.inTauri()`, and `Sidebar.tsx:28` sets `aria-keyshortcuts="Meta+1"`..`"Meta+5"` unconditionally even though it hides the tooltip outside Tauri. On macOS browsers, `⌘1–⌘5` are tab-switching shortcuts (and `App.tsx:134` intercepts `⌘R`/`Ctrl+R` page reload). *(Verified: `Menu::default` in `tauri-2.12.7/src/menu/menu.rs:142-240` does **not** bind `⌘1–⌘5`, so there is no native menu conflict in the Mac app.)*
  2. When `READ_ONLY` is true and the server returns `forecast.is_seed === true` (fresh server before its first scheduled pull finishes), `App.tsx:113` does not start a refresh, yet `Forecast.tsx:49` renders `<FirstNumbers job={null} />` stuck at 0% ("Starting up…") for 15 minutes with no polling or recovery.
  3. `Toolbar.tsx:17-22` keeps the macOS `⌘R` chip and `"Refresh stale sources (⌥-click to force every source)"` tooltip in `READ_ONLY` mode, and clicking Refresh (`App.tsx:70`) gives zero busy feedback.
- **Concrete failure:** On the website build, pressing `⌘1–⌘5` or `⌘R` clashes with browser shortcuts while screen readers advertise non-working `Meta+1..5` shortcuts; opening a freshly deployed website before the first scheduled pull leaves the visitor stuck on an infinite 0% progress bar.
- **Fix:** Gate `⌘1–⌘5` and `aria-keyshortcuts` on `api.inTauri()` (and optionally add them to the native menu in `lib.rs` to match `⌘R`); in `READ_ONLY` mode, poll `load()` every few seconds while `forecast.is_seed` is true (with a simple waiting state), hide `⌘R`, update the Refresh tooltip, and show a brief busy state during `load()`.

### 5. [Minor] `aria-live="polite"` is on a remounted element in `FirstNumbers`, and compass keyboard selection drops focus
- **Files:** `ui/src/screens/Forecast.tsx:252-254`, `ui/src/components/QuadrantChart.tsx:32, 89-90`, `ui/src/styles/app.css:243`
- **Problem:**
  1. `Forecast.tsx:253` puts `aria-live="polite"` on `<span key={status} className="fade-in" aria-live="polite">{status}</span>`. Remounting the live-region element itself causes VoiceOver to miss status updates (contrast `Toolbar.tsx:16`, which keeps `aria-live="polite"` on the persistent outer `<div>`).
  2. `QuadrantChart.tsx:32` reorders the selected `<g>` to the end of `<svg>` on selection; moving a focused DOM node drops keyboard focus in WebKit. Also `app.css:243` uses `stroke: var(--dem)` on `.q-dot:focus-visible .q-mark`, which is low-contrast on Democratic dots (`fill: var(--dem)`).
- **Concrete failure:** VoiceOver misses first-launch progress announcements; pressing Enter/Space on a compass dot loses keyboard focus, and focus rings on Democratic dots blend into the dot fill.
- **Fix:** Move `aria-live="polite"` onto the persistent parent wrapper in `Forecast.tsx:252`. Render the compass selection halo in a separate top layer (without moving dot `<g>` nodes) or restore focus after reorder, and use a contrasting focus stroke (`var(--ink)` with a light outline).

### 6. [Minor] `useFlip` measures layout on every render and can capture mid-animation coordinates; `useEnter` lacks cleanup
- **Files:** `ui/src/motion.tsx:31-66`
- **Problem:** `useFlip` has no dependency array, running `getBoundingClientRect()` on every row during every 700 ms refresh poll and 30 s toolbar tick. If a render fires during an active 480 ms FLIP transition (e.g., rapid Ranked ↔ By party toggles or a tick mid-flight), `getBoundingClientRect().top` records the mid-animation visual offset into `tops.current`, and prior `row.animate()` instances are not cancelled. `useEnter` also omits `return () => anim.cancel()`, causing overlapping animations under StrictMode.
- **Concrete failure:** Rapidly toggling Ranked ↔ By party (or a timer tick mid-transition) causes rows to jump from corrupted positions; unnecessary forced layouts run every 700 ms during refreshes.
- **Fix:** Cancel any active FLIP animation on a row before measuring/animating, scope `useFlip` to `[order]` plus a debounced resize handler, and return `() => anim.cancel()` from `useEnter`.

### 7. [Minor] Small polish, WebKit version-floor, and edge-case rough edges
- **Files:** `ui/src/components/Portrait.tsx:20, 30`, `ui/src/screens/Issues.tsx:18-26`, `ui/src/screens/Settings.tsx:107`, `engine/forecast/api/app.py:283-286`, `ui/src/screens/Forecast.tsx:180-200`, `app/src-tauri/tauri.conf.json:51`, `ui/vite.config.ts:10`, `ui/src/styles/app.css:134-135`, `ui/src/components/Dialog.tsx:9`
- **Problem:**
  1. `Portrait.tsx:20`: `engineBase()` is always async, so already-seen portraits flash initials for one frame on mount; `.catch(() => setFailed(true))` also lacks an `if (live)` guard.
  2. `Issues.tsx:18-26`: If loading another issue fails, `data` becomes `null` and the screen switches to the empty shell without the issue pill bar, leaving no way to pick another issue.
  3. `Settings.tsx:107`: `` ` · last ${ago(src.last_success)} ago` `` displays `"last just now ago"` right after a refresh.
  4. `app.py:283-286`: `/api/reliability` does not exclude `job_id = 'reparse'` (unlike `/api/pulls` at line 243).
  5. `ForecastSkeleton` (`Forecast.tsx:180-200`) omits `<aside className="forecast-side">`, causing a horizontal layout shift on `>= 1500px` screens if the skeleton appears on a slow connection.
  6. `tauri.conf.json:51` declares `minimumSystemVersion: "11.0"` and `vite.config.ts:10` targets `safari15`, whereas `Dialog.tsx:9` requires `<dialog>.showModal()` (Safari 15.4+ / macOS 12.3+) and `app.css:134-135` uses `@container` (Safari 16+ / macOS 13+; degrades safely).
- **Concrete failure:** Seeing `"last just now ago"` in Methodology immediately after refreshing; brief initials flash on cached portraits; trapped empty state if one issue fetch errors; crash opening dialogs on macOS 11 / 12.0–12.2 if ever installed there.
- **Fix:** Expose a synchronous cached `engineBaseSync()` helper in `api.ts` and guard `if (live)` in `Portrait.tsx:20`; keep the last-known `issues` pill list rendered on error in `Issues.tsx`; strip `"just now ago"` in `Settings.tsx:107`; filter `COALESCE(job_id, '') != 'reparse'` in `/api/reliability`; add a side-panel placeholder to `ForecastSkeleton`; and raise `minimumSystemVersion` in `tauri.conf.json` to `"13.0"` (and `target: "safari16"` in `vite.config.ts`) if macOS 11–12 is not a target.
