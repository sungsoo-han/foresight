# Progress

Short plain-English notes after each phase.

## Phase 1 — Skeleton (Nov 25, 2026) ✅

**Works**
- Folder layout per spec 2.3; git repo initialised.
- Engine: FastAPI app (`python -m forecast --port N`, `--port 0` picks a free port) serving `/api/health` and a
  seed `/api/forecast` built from spec 3.3's snapshot (`config/seed_snapshot.yaml`, flagged `is_seed`).
- UI: Vite + React 18 + TypeScript, design tokens from spec 10.1, Newsreader + Inter bundled locally
  (`ui/src/fonts`), toolbar (title, "Updated…", Refresh with spinner, ⌘R chip), sidebar (4 nav items,
  data-sources panel), four screens; the Forecast screen lists the 10 seed candidates from the engine.
- Tauri 2 shell: window 1280×820 (min 1024×700), overlay title bar with native traffic lights, Forecast menu
  with Refresh (⌘R) and Refresh Everything (⇧⌘R). Starts the engine as a sidecar on a free port, waits for its
  ready line, hands the port to the UI (`engine_port` command), stops it on quit. In dev
  (`scripts/dev.sh`) the engine runs from source on a fixed port.
- Checked: the native window loads `/api/forecast` from the engine (engine access log); sidecar mode starts the
  engine on a random port and the engine exits when the app is killed (parent-process watchdog).
- Tests: 2 passing (API skeleton, alias map).

**Doesn't yet / notes**
- Screenshots: macOS Screen Recording permission isn't granted to this terminal, so native-window capture
  fails. Screenshots are taken of the same UI in headless Chrome (`docs/screenshots/phase1-forecast.png`).
  To capture the real window, grant Screen Recording to the terminal and use `screencapture -l <window id>`.
- Refresh returns 404 until Phase 2 (shown as a calm banner).

**Changed from the spec:** engine readiness handshake and parent watchdog (DECISIONS.md #8).

## Phase 2 — Data layer (Nov 25, 2026) ✅

**Works**
- `scrapers/base.py`: on-disk HTTP cache (requests-cache), one request at a time per host with ≥3 s gaps (1 s for
  Kalshi/Polymarket, 5.5 s for GDELT), 15 s timeout, retries 2/6/18 s on network errors, 5xx and 429, honest generic
  User-Agent, failed responses saved to `cache/failed/`.
- SQLite schema (spec 5.2 plus `source_state`, `status_proposals`, `status_overrides`, `provisional_candidates`,
  bios, Voteview, GDELT tables) with a migration runner.
- Scrapers: Kalshi, Polymarket, Wikipedia polls (national, statewide, head-to-head), approval, FRED (DBnomics fallback),
  FEC, Wikipedia bios, Voteview, GDELT, running status, DDHQ (off).
- Validation for every rule in 5.3, the alias map, `unmatched_names`, `rejected_records`, the layout-change guard, and
  provisional candidates from the markets (Samuel's dynamic roster).
- `refresh.py`: due-source selection, 6 workers, model step as soon as model inputs land, display-only sources after.
  `/api/refresh`, `/api/refresh/{id}`, `/api/sources`, `/api/notices` (accept/dismiss), `/api/manual`, `/api/candidates`,
  `/api/photo/{id}`.
- UI: "Manual data" form (S5) and a Notices dialog with Accept / Dismiss.
- Security from Neon's Phase 1 review: per-launch token on POST routes, CORS allowlist, read-only mode for the website.

**Checked**
- A forced refresh against the live sources filled every table: 115 market rows, 2,281 poll rows, 238 approval polls,
  1,129 economy observations, 29 bios, 70 Voteview rows, 22 endorsements, 6 status proposals, 4 provisional
  candidates (Trump, Stephen Miller, Sarah Huckabee Sanders, Abdul El-Sayed). FEC totals are empty because no tracked
  candidate has filed yet (correct). GDELT returned 429/timeouts (rate limit), so it failed gracefully.
- Model-input sources finish in about 35 s on a forced full refresh (Wikipedia's 3 s politeness gap dominates);
  a normal refresh (markets only) takes a few seconds.
- With the network cut (dead proxy), every source failed gracefully, kept its last good data and turned amber (markets
  turn red after a second failure, per 5.5); the app kept serving.
- 67 tests pass (27 parser tests on saved real responses plus edge cases, 32 validation tests, API tests).

**Doesn't yet / notes**
- The forecast is still the seed snapshot until Phase 3 plugs the model in.
- Status proposals on the first run (DECISIONS #13): Wikipedia lists Ossoff and Rubio as having declined. Samuel decides.

## Phase 3 — Model (Nov 25, 2026) ✅

**Works**
- `weights.py`: date interpolation, per-party first-contest anchor, missing-signal redistribution, 20% market cap
  (also applied inside every Dirichlet draw).
- `polls.py`: spec 5.4 averages (grade, √n, half-life, LV/RV/A, anti-flooding, house lean for general/approval,
  ≥2 polls in 60 days, effective n). Joint pollster names fall back to their known parts.
- `inputs.py` → one JSON snapshot of every input; `core.py` runs the whole model vectorised: R = 1 for the central
  forecast (20,000 simulations) and R = 1,000 for ranges (2,000 inner simulations each, Dirichlet weights, input noise,
  k jitter, fixed seed per input set).
- "What moved" swaps one signal group at a time (old → new) and normalises the parts; verdicts and win/lose bullets
  come from `templates.yaml`, skipping any template with a missing field.
- Backtest: docs/BACKTEST.md.

**Updated after Neon's Phase 3 review (all 13 findings fixed):** fundamentals now use the incumbency-aware re-fit
(DECISIONS #16), dead signals no longer soak up weight, nominee lock, Dirichlet centred on capped weights, the party-odds
identity holds late in the cycle, "what moved" no longer blames the roster for interactions, ranges kept for every
candidate. Live result: **Democrats 68% (range 60–75%) vs markets 69%**; Harris 15–32% leads (markets 3%: the model's
biggest disagreement, flagged on her row and her profile), Vance 9–21%, Ocasio-Cortez 4–9%, Ossoff 2–5% (markets 17%).

**Checked live (Nov 25 data, before the Phase 3 review fixes)**
- Model + ranges: 0.14 s. A normal refresh (markets only) takes 3.6 s end to end.
- Leader within ±10 points of the market leader: Vance 21.5% vs Ossoff's 16.8% market price ✓ (k unchanged at 1.6).
- Ranges 5–15 points wide for the leaders ✓ (Vance 12–27, Harris 9–20).
- Party odds: Democrats 59% (range 49–66%) vs markets 69%. **Why the model is lower:** fundamentals (Trump net
  approval −22, GDP +3.4%) read as a near toss-up for an open seat after one term once the Time-for-Change
  coefficients are re-fitted on 1948–2024 (DECISIONS #16), and a 20% weight sits on the 50/50 starting point two years
  out by design. Party mood (D+13 favorability, D+12 issue trust, D+4 party ID) pulls it back toward Democrats.
- Model vs markets on candidates: Harris is much higher than markets (14.8% vs 2.8%). She leads the Democratic polls,
  is the only former nominee (structural points), and is known to 98% of Democrats with 83% favorable, so the
  name-recognition discount does not apply to her. The markets disagree strongly, and the board flags it. Ossoff is
  the reverse (4% vs 17%): 40% of Democrats don't know him yet, which discounts his polls.
- Backtest: no general-election winner below 10% (1980–2024, re-fitted). Nominations: only 2008 D (Obama 9%) falls under
  10%, the known failure of polls + endorsements before Iowa.

## Phase 4 — Content (Nov 25, 2026) ✅

- Full profiles (about 200–250 words, every sentence cited, `status: draft`) and all 12 sourced, rubric-scored
  stances for the 13 leading names (Vance, Harris, Ossoff, Ocasio-Cortez, Rubio, Newsom, Buttigieg, Warnock, Moore,
  Emanuel, DeSantis, Shapiro, Haley); short stubs with stances for 16 more. Written by four research agents from live
  sources under `docs/CONTENT_BRIEF.md`; gaps and judgement calls are listed in their notes (below).
- `docs/RUBRIC.md` (shown in the app under "How dots are placed"); compass positions blend the rubric with Voteview
  DW-NOMINATE for (former) members of Congress.
- `scripts/check_content.py`: every top-10 candidate has a profile, 12 stances and a compass position; no claim lacks
  a link → **OK, 29/29**.
- Facts the research turned up: Ossoff said in June 2026 he has "zero interest in running for President in 2028"
  (re-elected Nov 3, 2026); Rubio declined and endorsed Vance; Talarico is a U.S. senator-elect; Walz is leaving office
  and says he won't run again; Massie lost his 2026 primary; Carlson left the Republican Party in June 2026 (still listed
  R because he trades in the Republican nomination market; Samuel's call). The "declined" proposals wait in Notices.
- Known quirk: DW-NOMINATE rates Ocasio-Cortez less liberal than Harris (−0.33 vs −0.71) because she sometimes votes
  against her party from the left; the 50/50 blend with the rubric softens it but doesn't remove it.
- To review: many stances rest on Wikipedia or older platforms (marked "Inferred" where appropriate); a few sources
  blocked fetching and are cited through secondary reports. Everything stays "Draft" until Samuel reviews it.

## Phase 5 — Mac app screens and packaging (Nov 25, 2026) ✅

**Works**
- Forecast (headline with faded tail, party bar, range bars on a shared scale, Kalshi/Polymarket comparison, primary
  poll, "since" column, someone else, Ranked / By party views, What moved, Weights today), Candidates (index split
  into Democrats and Republicans; profiles with black-and-white portraits, cited bio, verdict, why win / lose,
  beliefs, stats, trend and buzz sparklines, 12 stances with confidence tags and links, endorsements, sources, Draft
  tag), Issues (12 issue pills, party filter, grouped by party), Compass (four quadrants per Samuel's reference,
  arrowed axes, uncertainty rings, collision-free labels, side panel, "How dots are placed" rubric), Settings (approach
  overview, every source with why it was chosen, switches, optional keys).
- Refresh button and ⌘R / ⇧⌘R (native menu), auto-refresh every 15 minutes, "Getting the first numbers…" with
  per-source progress on first launch, amber/red dots and "using data from…" notes, engine-down screen with Restart.
- Packaging: `scripts/build_mac.sh` → PyInstaller engine (34 MB) → Tauri sidecar → `ForeSight.app` and a 40 MB
  unsigned `.dmg`. First launch: right-click → Open.

**Checked live**
- Installed from the `.dmg` into a fresh folder and launched with no Python on the PATH and an empty data folder:
  the window loaded, started the first refresh through the token-protected route, and saved the first live forecast
  about 85 s after launch (Wikipedia's 3 s politeness gap dominates). The board appears as soon as the model runs;
  portraits fill in behind it.
- Quitting the app stops the engine within 2 s (parent-PID watchdog).
- Screenshots: `docs/screenshots/` (taken of the same UI in headless Chrome, because macOS Screen Recording permission
  isn't granted to this terminal; the native window was checked through the engine's request log).

**Notes**
- The build no longer opens Finder or launches the app (CI mode for the `.dmg` step).
- FEC is currently backing off after the shared DEMO_KEY's hourly limit was used up during testing; it retries on
  its own (weekly until a tracked candidate files). A free api.data.gov key in Settings removes the limit.
