# Work log (for the project manager)

Running, timestamped log of what the builder (Claude Opus 5.5) is doing. The project manager (Gemini 4 Neon)
reads this, the code and the tests, then writes status updates for Samuel and quality-control findings.

## 2026-11-25

- Read the build spec, the measurement plan and the clickable prototype; unpacked the prototype's layout and
  bundled fonts to match its look.
- Installed the Rust toolchain (needed by Tauri 2). Created the repo layout from spec 2.3 and a Python 3.12 venv.
- Resolved every VERIFY item for markets and Wikipedia live (see DECISIONS.md). Saved real responses as test fixtures.
- Wrote config: `candidates.yaml` (29-name watch list, everyone ≥1% in any market plus notable poll names),
  `settings.yaml`, `sources.yaml`, `weights.yaml`, `calendar.yaml` (from Wikipedia), `endorsements.yaml`
  (seeded from Wikipedia's endorsement lists), `structural.yaml`, `pollsters.csv` (from 538's archive).
- Samuel asked for: the compass layout from his reference image, the beige editorial look, black-and-white
  portraits, a fully dynamic roster (no hard-coded candidates), and Gemini 4 Neon as PM/QC partner.
- Phase 1 skeleton: FastAPI engine with seed `/api/forecast`, React/Vite UI shell (sidebar, toolbar,
  four screens, local fonts, design tokens), Tauri 2 shell (sidecar start/stop, port handshake, ⌘R menu).
- Phase 1 acceptance passed (native window verified via engine access log; sidecar start/stop verified). Starting Phase 2 (data layer).
- Fixed all 12 Neon Phase 1 findings (engine lifecycle/generation/fail-fast, socket handoff, per-launch token + CORS allowlist + read-only mode, full-name slugs, pollster aliases regenerated, drag permission, CSP, StrictMode listener, keys file isolation, Voteview freshness).
- Samuel asked (Nov 25): Candidates screen split into a Democrats section and a Republicans section (Phase 5).
- Phase 2 (data layer) done: all scrapers, validation, refresh orchestration, manual form, notices; 67 tests passing; offline behaviour verified. Starting Phase 3 (model).
- Samuel (Nov 25): keep unit tests minimal; verify live against real data instead.
- Samuel (Nov 25): test live once per phase, in one big chunk, then move on.
- Fixed all 10 Neon Phase 2 findings (approval tables nationwide-only: 191 rows; 3-way general polls no longer overwrite 2-way; provisional aliases full-name only; API keys redacted; sticky dismissals; FEC exact matching; raw payloads on layout guard; job lock; UI form/notices fixes). Re-parsed live data and re-ran the model.
- Phase 3 model built and run live (0.14 s incl. 1,000-run ranges; normal refresh 3.6 s). Backtest waiting on historical data (background agent). Phase 4 content: rubric written, 4 writer agents launched.
- Phase 3 done; Neon reviewing. Samuel asked: rename (→ Bellwether, cycle year in config), Settings screen for sources with rationale, red/blue party separation kept subtle, consistent B&W portraits (Pillow pipeline). Manual party-mood inputs seeded from sourced polls.
- Samuel (Nov 25): app name is **ForeSight** (renamed from Bellwether everywhere: window, bundle id com.foresight.app, data folder, keys file, User-Agent).
- Fixed all 13 Neon Phase 3 findings; adopted the incumbency-aware TFC re-fit (party race now 68% D vs markets 69%). Samuel: FEC weekly until filings, GDELT rotation, 429 back-off. Renamed to ForeSight. First-launch board no longer waits on portraits.
- Phase 5 done: clean-install test from the .dmg passed (live forecast ~85 s after first launch, no Python on PATH); screenshots refreshed. Final Neon review (Phases 4–5) launched.
- Samuel (Nov 25): installed ForeSight in /Applications; scripts/install_local.sh rebuilds and swaps the installed app after changes. Fixed: refresh progress stalling behind portrait downloads; retry-only-failed refresh; model skipped when only display sources ran; cleaner candidate switcher; all 8 Neon final-review findings.
- Samuel (Nov 25): Settings renamed Methodology; compass intro; tooltip on 'Model and markets disagree'; new app icon (dark squircle, blue/red split lens, scripts/make_icon.py).
- Samuel (Nov 25): wavy gradient icon v2 (scripts/make_icon.py); timeless wording in Methodology/source notes; RealClearPolling & PredictIt removed from the sources list; compass historical reference figures (outer corners, clear of candidates). Next: Fable 5.2 UX/motion polish pass.
- Samuel: source links open in their own window and are named by publisher (open_source Tauri command, ui/src/links.ts); data-pull history (/api/pulls) and per-source reliability (/api/reliability); forecasts linked to their pull (migration 001).
- Queued (docs/BACKLOG.md #1): fully automated, AI-free candidate profiles via Wikipedia/Wikidata/Voteview extraction; replaces the AI-drafted profiles.
- Backlog #1 done: automated AI-free profiles (autoprofile.py, rubric_rules.yaml); AI drafts archived; missing profiles trigger the bios+profiles step.
- Neon UX findings fixed (Fable: UI; Opus: engine pulls pairing, reliability filter, safe reusable reader window, website links, macOS 13). Automated profiles now batch Wikidata (identities + facts for everyone in ~3 requests via the query service); Wikipedia quotes 1–2 requests per person; rate limits pause and resume hourly.
