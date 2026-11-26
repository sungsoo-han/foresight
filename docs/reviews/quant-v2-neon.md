# Quant v2 Milestone QC Review — Gemini 4 Neon

**Scope:** Read-only QC review of the Quant v2 changes (`docs/PLAN-quant-v2.md`, `docs/reviews/council/FINAL-CONSENSUS.md`) covering Workstream A (issues & evidence), Workstream B (Phase 1 calibration, market microstructure, Wikipedia pageviews), and the editorial copy pass. Reviewed at `HEAD` (`94a4bf0` on `quant-v2`, built directly on `efdc54b`).

**Checks run:**
- `engine/.venv/bin/pytest -q`: **92 passed, 0 failed**.
- `engine/.venv/bin/python scripts/check_content.py`: **OK**.
- `cd ui && npx tsc --noEmit`: **0 errors**.
- Synthetic migration tests via `forecast.db.store.migrate()` on both a v4 database and a v21 database (with `020`/`021` applied and `010` absent).
- Live FastAPI `TestClient` checks on `/api/settings` and `/api/settings/sources/pageviews`.
- Read-only re-run of `forecast.model.calibrate.run_all()` compared against `docs/BACKTEST.md`.

---

## Findings (ranked by severity)

### High

#### 1. Migration `010_issue_evidence.sql` is silently skipped on a v21 DB, and `evidence.ensure_schema()` does not run at startup
- **Location:** `engine/forecast/db/store.py:59-72`, `engine/forecast/db/migrations/010_issue_evidence.sql:1-3`, `engine/forecast/api/app.py:50`
- **Problem:** `store.migrate()` tracks a single integer in `schema_version` and only applies files where `n > current`. Testing against a real v4 DB applied `010`, `020`, and `021` cleanly (all 7 new tables created, version 21). Testing against a DB already at version 21 (e.g. if Workstream B's `020`/`021` ran first) skipped `010_issue_evidence.sql` completely: none of `voteview_icpsr`, `anchor_votes_cast`, `anchor_votes_state`, `member_bills`, or `member_bills_state` existed after `store.migrate()`. Although `010_issue_evidence.sql:2` claims `evidence.ensure_schema() runs it once more at startup`, `create_app()` (`api/app.py:50`) only calls `store.conn()` and never calls `evidence.ensure_schema()`. Any direct call to `refresh.refresh_anchor_votes()`, `refresh._tracked_members()`, `evidence.vote_items()`, or `evidence.bill_items()` before one of the guarded entry points runs will crash with `sqlite3.OperationalError: no such table`.
- **Fix:** Rename `engine/forecast/db/migrations/010_issue_evidence.sql` to `022_issue_evidence.sql` (every statement is already `CREATE … IF NOT EXISTS`, so it applies idempotently to v4 DBs, v21 DBs missing `010`, and v21 DBs that already have `010`) and either remove the `ensure_schema()` workaround or update `_MIGRATION` in `engine/forecast/evidence.py:37`. Longer term, track applied migration filenames in a `schema_migrations(name TEXT PRIMARY KEY)` table in `store.migrate()` so out-of-order migrations can never be silently skipped again. Add a pytest case testing `store.migrate()` on both v4 and v21 fixtures.

#### 2. `pageviews` is missing from `sources:` in `source_info.yaml`, leaving its Methodology card blank and breaking its toggle (HTTP 400)
- **Location:** `engine/forecast/config/source_info.yaml:3` (absent from `sources:`), `engine/forecast/api/app.py:345-356`, `engine/forecast/api/app.py:364-374`
- **Problem:** `pageviews` appears in `source_info.yaml`'s `order:` list, but has no entry under `sources:`. Verified via `TestClient`:
  - `GET /api/settings` returns `pageviews` with empty `provides`, `feeds`, `method`, `why`, and `cost`, and `can_toggle: true` (because `meta = {}` defaults `toggle` to `True`).
  - Clicking the switch in Methodology calls `POST /api/settings/sources/pageviews?enabled=false`, which rejects with `HTTP 400: "This source cannot be turned off."` because `app.py:368` checks `if info is None`.
- **Fix:** Add a complete `pageviews:` block under `sources:` in `engine/forecast/config/source_info.yaml` describing what it provides, what it feeds (profile attention chart, verdict attention line, and range widening on spikes; not name recognition), how it is fetched (Wikimedia REST API daily, 10 s gap, no key), why it was chosen, `cost: Free`, and `url: https://pageviews.wmcloud.org`. Add a test asserting every ID in `source_info.yaml`'s `order` exists in `sources` with non-empty fields.

---

### Medium

#### 3. Compass x-axis double-counting guard cancels out completely when all economic issues are vote-scored
- **Location:** `engine/forecast/profiles.py:145-151`
- **Problem:** Per Council Rule 4 (`FINAL-CONSENSUS.md:9`), anchor votes and DW-NOMINATE must not both drive the compass x-axis at full weight. `compass_point()` assigns `VOTE_SCORED_WEIGHT = 0.5` to vote-scored economic issues, then computes a normalized weighted average `x = sum(v * w) / sum(w)` (`profiles.py:149`), and then blends `x = 0.5 * x + 0.5 * dim1 * 10` (`profiles.py:151`). When all of a member's economic issues are scored from votes (e.g., DeSantis, Walz, Massie — all 3–4 economic issues from votes, no `tech` bills), every weight is `0.5`, so `0.5` cancels out of numerator and denominator (`sum(0.5*v)/sum(0.5) == sum(v)/N`) and anchor votes still receive the full 50% share alongside DW-NOMINATE's 50%. Even for senators with 4 vote-scored issues and 1 bill-scored `tech` issue, the vote-heavy average still carries a full 50% of `x`.
- **Fix:** Scale the issue-side share of the `x`/`dim1` blend by the average non-duplicate weight: `w_eff = sum(w for _, w in econ) / len(econ)` and `x = (0.5 * w_eff * x + 0.5 * dim1 * 10) / (0.5 * w_eff + 0.5)` (giving an all-vote member a 1/3 issue-votes + 2/3 DW-NOMINATE split, and 50/50 when issues come from non-vote sources). Update the worked example in `engine/forecast/content/RUBRIC.md:171-174` to match.

#### 4. MediaWiki HTTP 200 error payloads or empty `wiki_pages()` silently wipe last good Wikipedia quotes
- **Location:** `engine/forecast/autoprofile.py:52-58`, `engine/forecast/autoprofile.py:350-357`, `engine/forecast/autoprofile.py:526-539`, `engine/forecast/autoprofile.py:612-616`
- **Problem:** MediaWiki's Action API returns HTTP 200 with `{"error": {"code": "ratelimited" | "maxlag", ...}}` for soft rate limits or server lag. Neither `_wp()` nor `_wd()` checks for `"error"` in the JSON payload. As a result, `requests_cache` caches the error response for 7 days, `_page()` returns `("", [])`, `build()` produces a profile with `pages: []` and `stances: {}`, and `_refresh_all()` runs `INSERT OR REPLACE INTO auto_profiles`, overwriting the candidate's last good Wikipedia quotes with blanks.
- **Fix:** In `_wp()` and `_wd()`, check `if "error" in d:` and raise `FetchError` (using `status=429` for `ratelimited`/`maxlag`), and bypass or evict the HTTP cache entry when `"error"` is returned. In `autoprofile._refresh_all()` (or `build()`), if `not pages`, do not overwrite an existing `auto_profiles` row that already has non-empty `stances`.

#### 5. First-run anchor-vote failure stalls backfill for 30 days, and `bills` races `voteview` on forced refreshes
- **Location:** `engine/forecast/refresh.py:97-100`, `engine/forecast/refresh.py:301-307`, `engine/forecast/refresh.py:337-347`, `engine/forecast/refresh.py:370-381`
- **Problem:**
  1. `store_voteview()` writes `voteview_icpsr` before calling `refresh_anchor_votes()` and catches exceptions in `refresh_anchor_votes()` without failing the source, so `voteview` records `last_success = now` (`refresh_min: 43200` = 30 days). `_evidence_backfill_due("voteview")` (`refresh.py:302`) only checks whether `voteview_icpsr` is empty, not `anchor_votes_state`, so a transient failure on the first upgrade leaves anchor votes empty for 30 days.
  2. On a forced refresh (`force=True`) before `voteview_icpsr` is populated, `bills` and `voteview` run in parallel in `DISPLAY_SOURCES` (`refresh.py:643`). `scrape_bills()` sees `_tracked_members() == []`, sets `res.unchanged = True` (`refresh.py:346`), and records `last_success = now` ("Unchanged since last check") with zero bills fetched, also delaying backfill by 1 hour.
  3. `_evidence_backfill_due()` executes at `refresh.py:97`, ahead of the 6-hour HTTP 429 backoff (`refresh.py:105-110`), so a 429 during backfill retries every hour instead of every 6 hours.
- **Fix:** Check `not store.q1("SELECT 1 FROM voteview_icpsr LIMIT 1") or not store.q1("SELECT 1 FROM anchor_votes_state LIMIT 1")` in `_evidence_backfill_due("voteview")`. Move the 429 backoff check above lines 95–98 in `is_due()`. In `scrape_bills()`, if `not members`, skip updating `last_success` (or sequence `bills` after `voteview` when both are due).

#### 6. `official_site.py` follows redirects without re-checking `robots.txt` on the destination host/path, ignores `Crawl-delay`, and drops issue links after host redirects
- **Location:** `engine/forecast/scrapers/official_site.py:36-69`, `engine/forecast/scrapers/official_site.py:114-126`
- **Problem:**
  1. `_soup(url)` checks `_allowed(url)` before calling `fetch(url)`, which follows redirects by default (`allow_redirects=True`). If `http://example.com` redirects to `https://www.example.com/` or another domain/path, `robots.txt` for the final destination is never checked.
  2. `_allowed()` ignores `rp.crawl_delay(...)`, so a site requesting >3 s via `Crawl-delay` is not honored.
  3. `_soup()` returns only the `BeautifulSoup` object and drops `r.url`. `_issue_links(home, site_url)` then checks `urlparse(href).netloc != urlparse(base).netloc` against the pre-redirect host, silently rejecting valid same-site links when `example.com` redirects to `www.example.com`.
  4. `_allowed()` reads `settings()["user_agent"]` instead of `base.user_agent()` (added in `94a4bf0`).
- **Fix:** Return `(soup, r.url)` from `_soup()`, verify `_allowed(r.url)` on redirects (or follow redirects manually with `allow_redirects=False` up to 3 hops, checking `_allowed()` on each target), pass the post-redirect URL as `base` to `_issue_links()`, honor `rp.crawl_delay(user_agent())` when greater than `min_gap()`, and use `base.user_agent()`.

---

### Low

#### 7. `evidence.for_candidate()` pollutes its memo cache on explicit `stances` and omits `db_path()` from its stamp
- **Location:** `engine/forecast/evidence.py:331-353`
- **Problem:** Line 345 skips reading `_memo` when `stances is not None`, but line 352 still writes `_memo[cid] = (stamp, out)`. A later call with `stances=None` matches `stamp` and returns the custom-stances result instead of the stored DB stances. Also `_stamp()` omits `str(db_path())`, so switching `FORESIGHT_HOME` in-process can serve cached evidence from a previous DB.
- **Fix:** Guard line 352 with `if stances is None:` and include `str(db_path())` in `_stamp(cid)`.

#### 8. `refresh.py` duplicates warnings on `market_depth`/`gdelt`, shows green dots on partial `bills`/`pageviews` failures, and defers truncated `pageviews` by 24 h
- **Location:** `engine/forecast/refresh.py:363, 405, 413, 421, 571-574`, `engine/forecast/scrapers/pageviews.py:49-52`
- **Problem:** `store_market_micro` and `store_gdelt` return `res.warnings` as `flags`, which line 571 concatenates into `res.warnings + flags` (printing each warning twice in `source_state.note`). Conversely, `store_bills` and `store_pageviews` return `[]` as `flags`, so partial zip failures in `bills` or HTTP 429 truncation in `pageviews` leave `flag=None` (green dot, no notice). When `pageviews` truncates on HTTP 429, it warns `"the rest will load on the next refresh"`, yet `last_success = now` defers the next automatic attempt by 24 hours (`refresh_min: 1440`).
- **Fix:** Set `flag="amber" if (flags or res.warnings) else None`, deduplicate `res.warnings + flags`, and stop returning `res.warnings` as `flags` from `store_market_micro`/`store_gdelt`. For 429-truncated `pageviews`, either pause for the 6-hour backoff without advancing `last_success` or say `"the rest will load on the next daily check"`.

#### 9. `issues.yaml` `tech` bill rule `unleash.{0,30}(ai|...)` lacks a trailing word boundary
- **Location:** `engine/forecast/content/issues.yaml:308`
- **Problem:** Verified with `issues.classify_bill()`: `"Unleash American Airpower Act"` and `"Unleash Aid to Allies Act"` (under `Commerce`) both match `unleash.{0,30}(ai|artificial intelligence|innovation)` and classify as `('tech', None, 5.0)` because `ai` has no trailing `\b`.
- **Fix:** Change `(ai|artificial intelligence|innovation)` on `issues.yaml:308` to `(\bai\b|artificial intelligence|innovation)`.

#### 10. `autoprofile.py` `skip_headings` misses compound personal-life/faith headings; `profiles.py` builds unencoded pageviews URLs
- **Location:** `engine/forecast/autoprofile.py:399`, `engine/forecast/content/issues.yaml:48`, `engine/forecast/profiles.py:280-284`
- **Problem:**
  1. `skip.match(h)` (`autoprofile.py:399`) only matches from the start of a heading, so compound headings like `"Biography and personal life"`, `"Background and early life"`, `"Personal and family life"`, or `"Personal faith"` are not skipped (Council Rule 2 prohibits quoting Personal life or personal religion).
  2. `profiles.py:284` interpolates `cand.wikipedia_title` into `https://pageviews.wmcloud.org/?project=en.wikipedia.org&pages={title}&range=latest-90` without `urllib.parse.quote` or underscore normalization, breaking links for titles with spaces, apostrophes, or accents.
- **Fix:** Add a substring-matched exclusion pattern (e.g. `personal life|early life|early years|personal faith|personal and family|religious (views|beliefs|affiliation)`) checked with `.search(h)` so `"Religious freedom"` and `"Health care"` still pass while compound personal-life headings are always skipped. In `profiles.py:280-284`, read `title` from the `pageviews` row (falling back to `cand.wikipedia_title`) and encode it with `urllib.parse.quote(title.replace(" ", "_"), safe="")`.

#### 11. Stale pageview spikes stay active indefinitely if `pageviews` stops updating; `profiles.py` shows both pageviews and GDELT in "In the data"
- **Location:** `engine/forecast/model/inputs.py:54-69`, `engine/forecast/profiles.py:272-296`
- **Problem:**
  1. `_pageview_stats()` (`inputs.py:67`) takes the last 7 stored rows inside the 60-day window (`rows[-7:]`) without checking that those rows are recent. If Wikimedia blocks fetches for weeks after an attention spike, the old spike keeps widening ranges until it ages past 60 days.
  2. `profiles.py:272-296` appends both `"Public attention"` (pageviews) and `"News coverage"` (GDELT) to `data_points`, whereas `DECISIONS.md` #33, `api/app.py:194-198`, and `verdict.py:48-51` treat GDELT strictly as a fallback when pageviews are missing.
- **Fix:** In `inputs.py:67`, compute `recent` only from rows within the last 10 days of `on` (requiring at least 3 recent days). In `profiles.py:285`, only append the GDELT `DataPoint` when `len(pv) < 7`.

---

## Verified Clean (Passed QC)

- **Rules-only, no-AI compliance & dynamic roster:** No AI calls anywhere. Zero candidate-specific hard-coding in runtime code or config (`issues.yaml`, `anchor_votes.yaml`, `rubric_rules.yaml`, `evidence.py`, `issues.py`, `autoprofile.py`, `profiles.py`, `model/*`, `ui/src/*`). Historical title lookup tables exist only in offline `scripts/build_calibration_data.py`.
- **Anchor votes single-subject compliance:** All 130 entries in `engine/forecast/content/anchor_votes.yaml` are single-subject bills, resolutions, or standalone amendments; omnibus packages (April 2024 Senate aid package, 2022/2025 reconciliation bills) and unverified House amendments are excluded; bipartisan/ambiguous votes (2023 debt-limit deal, USMCA) are shown unscored (`plus: none`).
- **Polite scraping (gaps & UA):** Every runtime scraper routes through `engine/forecast/scrapers/base.py:fetch()` with an honest UA (`ForeSight/1.0 (personal research app)`, optional `FORESIGHT_CONTACT` from `keys.env`) and ≥3 s per-host gap (`min_gap_s_default: 3.0`, `min_gap_s_api: 3.0`, `en.wikipedia.org: 7.0` / `3.0` with contact, `www.wikidata.org: 8.0`, `wikimedia.org: 10.0`, `api.gdeltproject.org: 6.0`). See Finding 6 for `official_site.py`'s redirect/crawl-delay gap.
- **Calibration gate honesty (`docs/BACKTEST.md`):** Re-running `forecast.model.calibrate.run_all()` reproduces every Brier score, log loss, sample count, full-sample fit, and note in `docs/BACKTEST.md` verbatim. All 7 tests (including losers and the α = 1.0 reference) are disclosed honestly, the vetoes are statistically sound, and `weights.yaml` faithfully keeps every hand-set parameter. (Two minor wording notes: `gate_sigma_fundamentals` uses the full-sample poll fit rather than per-year LOO — which favored the candidate, and it still lost — and calling α = 1.0 "In-sample" in the long-shot note is slightly understated since α = 1.0 has no fitted parameters.)
- **UI copy & em dashes:** Zero em dashes (`—` / `\u2014`) across all UI files, content markdown/YAML, config YAML, and user-facing Python/Rust strings. Copy is plain, human, future-proof, and consistent in US English.
- **Headline design rule:** `ui/src/styles/global.css:54` enforces `.headline .tail { display: block; }` and `engine/forecast/report.py:83` uses `<br/>`; every headline across `Forecast.tsx`, `Candidates.tsx`, `Issues.tsx`, `Compass.tsx`, `Settings.tsx`, `RefreshScreen.tsx`, `App.tsx`, and `report.py` starts its grey tail on a new line.
