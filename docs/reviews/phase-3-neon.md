# Phase 3 Review — Bellwether (Forecast 2028)

**Reviewer:** Gemini 4 Neon (PM / QC Partner)  
**Date:** 2026-11-25  
**Scope:** Phase 3 (Model, Explanations, Backtest, API endpoints, Profiles) + verification of all 10 Phase 2 fixes.  
**Files audited:** `engine/forecast/model/{weights.py,polls.py,inputs.py,core.py,run.py,backtest.py}`, `engine/forecast/model/data/*`, `engine/forecast/explain/{text.py,why.py}`, `engine/forecast/content/templates.yaml`, `engine/forecast/config/{weights.yaml,endorsements.yaml,structural.yaml,calendar.yaml,manual_inputs.yaml}`, `engine/forecast/api/{app.py,schemas.py}`, `engine/forecast/profiles.py`, `engine/tests/test_model.py`, plus Phase 2 fix targets and `docs/{SPEC.md,WORKLOG.md,DECISIONS.md,PROGRESS.md,BACKTEST.md}`.

---

## 1. Automated & Offline Verification Summary

| Check | Method | Result |
|---|---|---|
| Engine test suite | `cd engine && .venv/bin/pytest -q` | **PASS** — 79 passed (1 benign Starlette `httpx`/`httpx2` warning) |
| Live DB offline run | Read-only temp copy of builder's scratch `home1` DB (never wrote to source DB, zero live web calls) | Ran `gather()`, `central()`, `ranges()`, `build()`, all API endpoints, and `backtest` comparisons |
| No hard-coded candidates | `grep` across `engine/forecast/**/*.py` | **PASS** — 0 candidate names hard-coded in Python code |
| Phase 2 QC fixes (10/10) | Line-by-line inspection + live DB checks | **9/10 cleanly fixed; 1 edge-case regression** (#3 re-triggers when a provisional candidate is confirmed — Finding #8) |
| Phase 3 math, edge cases & API audit | Line-by-line check vs Spec §5.4, §6.1–6.7, §7, §8, §11, §12 + offline stress tests | **FOUND 3 BLOCKERS, 5 IMPORTANT, 5 MINOR** (Section 5) |

---

## 2. Phase 2 Review Fixes Verification

1. **Approval page filtering (`wiki_polls.py:104-107`, `validate.py:233-235`, `refresh.py:159`):** Fixed. Nationwide-only filter excludes statewide, cabinet, transition, and demographic-subgroup tables; `start_date <= end_date` and `wiki_revision` monotonicity added. Live DB has 191 clean nationwide rows.
2. **Three-way general polls (`validate.py:172, 189`):** Fixed. Requires `len(numeric) == 2` and `sum(numeric.values()) <= 105` for general-election polls.
3. **Provisional bare-surname aliasing (`candidates.py:49-50`, `db/content.py:72-74`):** Partially fixed. Omitting `short` works while `state == "active"`, **but** `content.py:74` sets `provisional = (r["state"] == "active")`, so clicking "Keep tracking" (`confirmed`) re-enables bare-surname aliasing (`Sanders`, `Shapiro`). Tracked as **Finding #8**.
4. **API key redaction (`scrapers/base.py:20-31, 93`, `refresh.py:344`):** Fixed. Query secrets redacted before `save_failed`, `FetchError`, and `source_state.last_error`.
5. **Dismissed unmatched notices (`db/store.py:118`):** Fixed. `CASE WHEN context='dismissed' THEN 'dismissed' ...` preserves dismissal across refreshes.
6. **Provisional `candidate_id` backfill (`refresh.py:119-120`):** Fixed. Updates `market_prices.candidate_id` in the same refresh transaction.
7. **FEC fuzzy matching (`scrapers/fec.py:16-33`):** Fixed. Skips missing `candidate_id`, strips suffixes, matches exact first given-name token.
8. **`LayoutChanged` raw payloads & `voteview` guard (`refresh.py:314, 346-348`):** Fixed. Raw payloads stored on `res.raw` and saved on layout failure; `voteview` included in guard.
9. **`Job.lock`, `put_state` locking, `_migrated` set (`refresh.py:41-51`, `db/store.py:42-56, 131-133`):** Fixed.
10. **`ManualData.tsx`, `Notices.tsx`, `Sidebar.tsx` (`ManualData.tsx:58, 83-84`, `api/app.py:117-119`, `Notices.tsx:14-16, 27`, `Sidebar.tsx:35`):** Fixed.

---

## 3. Line-by-Line Math Audit (Spec §5.4, §6.1–6.6, §7, §8)

| Spec item | Implementation | Status / Notes |
|---|---|---|
| **5.4** Poll weighting (`grade × sqrt(min(n,3000)/600) × 0.5^(age/hl) × pop / flood30`), house lean, ≥2 polls in 60d, 120d cutoff, `n_eff` | `polls.py:49-82`, `inputs.py:188, 225` | Matches spec. Minor: `weights.py:106-107` hard-codes `14.0/7.0` instead of reading `cfg["poll_half_life_days"]` (Finding #11). |
| **6.1** Long-shot trim (`p^1.15`, rescale event to 1), volume blend (7d if both venues have it else total), >5pt venue gap flag | `inputs.py:30-62`, `run.py:213-214` | Matches spec. Note: applying `p^1.15` to the binary party market pushes 66.5%/67.5% raw markets to 69.0% blended `market_D`, which is literal to 6.1+6.3. |
| **6.2** Z-scores, `<3`-values rule, ±3 clip, missing → 0 | `core.py:44-55` | Formula matches, **but** `<3` zeroes out two-candidate races (Finding #7), and all-zero / `<3` signals keep their weight instead of redistributing (Finding #3). |
| **6.2** Name-recognition discount (`0.4 + 0.6*r`, default 0.6, fades Jan 1, 2028) | `core.py:167-169`, `inputs.py:168` | Matches spec. |
| **6.2** Weight interpolation + per-party first-contest anchor + missing redistribution + 20% market cap | `weights.py:18-88`, `core.py:58-73` | Central interpolation and cap match. **Bug:** dead signals stay in `available` (Finding #3); Dirichlet draws use uncapped `b` (Finding #5); `status=="nominee"` lock missing (Finding #7). |
| **6.2** Softmax (`k=1.6`) + `someone_else` target (`max(0.10, 1 - Σmkt)` shrinking to `0.02`) | `core.py:76-86, 177-184` | **Blocker:** `tracked_market_sum == 0` gives `target = 1.0` → division by zero / `NaN` (Finding #2). |
| **6.3** G1 Fundamentals, G2 Mood, G3 Market implied margin (monotone quantile inversion), G4 Base (0), G5 H2H | `inputs.py:178-235`, `core.py:186-223` | G2/G3/G4/G5 match spec cleanly. **G1 TFC re-fit is flawed** (Section 4, Finding #4). |
| **6.4** Electability (`(1 - shrink) * e_i`, cap ±3, linear shrink anchors) | `core.py:225-257` | Matches spec on central run. Minor: range runs reuse un-noised H2H margins (Finding #11). |
| **6.5** EC-gap simulation (`σ(t)` linear 8→3, `ec_gap ~ N(1, 2)`, 20k/2k draws, 1% third-party scaling) | `core.py:89-112, 259-267` | Matches spec; common random numbers make `P(M)` monotone and fast (~0.14 s total). |
| **6.6** Combine (`P_nom × P_win`), `someone_else_total`, party-odds identity, >8pt disagree flag | `core.py:269-276`, `run.py:215-216, 228-229` | Matches today (party odds within 0.04 pp of `p_generic`). Minor: drifts to >1 pp in Oct 2028 with strong electability (Finding #9). |
| **7.1** What moved (one-signal swaps, normalize, top 5 ≥0.5 pts) | `run.py:52-157` | **Important:** dumps nonlinear residuals into `"roster"`, neutralizing normalization and emitting `"Mostly from roster (up)."` on drops with no roster change (Finding #6). |
| **7.2** Verdicts & win/lose bullets, missing fields skipped, `input_id` links | `explain/text.py`, `explain/why.py`, `templates.yaml` | Clean templates (`fill()` skips missing fields). **Blocker:** `GET /api/candidates/{id}` crashes with `TypeError` once 30-day `since` exists (Finding #1). Minor slot-stealing bug (Finding #12). |
| **8** 1,000-run ranges (fixed seed per inputs, Dirichlet(60) + cap, poll/market/fund/mood/fav/k noise, 10th/90th pct) | `core.py:115-267`, `run.py:29-48` | Seed determinism and noise formulas match spec (except early-state `n=600` & H2H electability). **Important:** Dirichlet centered on uncapped weights when signals missing (Finding #5). Non-top-10 get zero-width ranges on profile endpoint (Finding #10). |

---

## 4. Scrutiny of the Time-for-Change Re-Fit & Live Sanity Checks (Spec §12 Phase 3)

### 4.1 Verdict on the Time-for-Change Re-Fit: **Adjust — do not revert to the spec's starting values, and do not keep the builder's current re-fit**

Direct OLS and leave-one-out diagnostics on `engine/forecast/model/data/general_history.csv` (1948–2024):

| Model specification | Intercept | Approval | GDP | Term / Inc. dummy | In-sample RMSE | LOO RMSE | 1980–2024 Brier | 2028 R share (D margin) | 2028 P(D) w/ mood (w/o mood) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Spec starting values (`two_plus_terms`) | 47.30 | 0.107 | 0.540 | −4.30 | 6.0* | — | 0.142 | 46.83% (**D+6.34**) | 69.4% (64.4%) |
| **Builder re-fit** (all 20, `two_plus_terms`) | 52.74 | 0.119 | 0.206 | −3.90 | 2.22 | **4.08** | 0.102 | 50.87% (**R+1.75**) | 58.8% (45.8%) |
| Excl. 2020 COVID (n=19, `two_plus_terms`) | 51.30 | 0.112 | 0.552 | −3.73 | 1.73 | 2.16 | — | 50.77% (**R+1.54**) | 57.6% (43.8%) |
| All 20, Abramowitz `first_term_inc` | 48.91 | 0.108 | 0.226 | +4.19 | 2.20 | 4.08 | — | 47.34% (**D+5.32**) | — |
| **Recommended:** Excl. 2020, Abramowitz `first_term_inc` | **47.62** | **0.101** | **0.573** | **+4.01** | **1.70** | **2.06** | **0.090** | **47.39% (D+5.22)** | **67.9% (62.2%)** |

*\*Spec starting values failed because the spec author paired Abramowitz's open-seat intercept (`47.3`) with `−4.3 × two_plus_terms` instead of `+4.3 × first_term_incumbent`, double-penalizing 2+ term parties.*

**Why the builder's re-fit should NOT be kept as-is:**
1. **The 2020 COVID GDP outlier (`−28.0%`) distorts the regression.** A single pandemic lockdown quarter (outside Spec §5.3's own `±20` growth-rate bound) slashes the GDP slope from `0.55` to `0.206`, inflates the intercept by `+1.45` points, and **doubles leave-one-out error from `2.16` to `4.08` points**.
2. **It awards a sitting-president incumbency bonus to an open-seat 2028 race.** In `general_history.csv`, 9 of 10 historical `two_plus_terms == 0` elections had a sitting first-term president running (only 2024 was an open seat, and Democrats lost). Regressing on `two_plus_terms` alone bakes the `+4`-point sitting-incumbent bonus into the `52.74` intercept. Because Trump is constitutionally term-limited in 2028 (`incumbent_running = 0`), setting `in_party_two_plus_terms: false` hands the 2028 Republican nominee a `+4`-point incumbent-president bonus they will not have.
3. **Absurd live fundamentals prediction:** With sitting-president net approval at **`−21.6`** (worse than Biden's `−20` in June 2024 and Trump's `−19` in June 2020) and +3.4% GDP, the builder's re-fit predicts **Republicans win the 2028 popular vote by +1.75 points (`50.87%`)**. Even after the builder seeded strong Democratic manual mood inputs (`D+7.73`), fundamentals still pull the party race down to `58.8% D` (and `45.8% D` without manual mood).
4. **Switching to Abramowitz's actual `first_term_incumbent` dummy (`incumbent_running and not two_plus_terms`, `false` in 2028) and excluding 2020** achieves the lowest in-sample RMSE (`1.70`), lowest LOO RMSE (`2.06`), best 1980–2024 Brier score (`0.090`, zero winners under 10%), recovers the textbook coefficients `(47.62, 0.101, 0.573, +4.01)`, and yields a realistic `D+5.22` fundamentals margin (`67.9% D` with mood, `62.2% D` without mood — closely aligned with the 66.5–67.5% raw markets).

### 4.2 Phase 3 Spec §12 Sanity Checks on Today's Live Output

From the builder's scratch DB (with seeded `manual_inputs.yaml`):
- **Leader vs market leader (±10 pts):** Model leader is **JD Vance at 21.5%** (`54.0%` R-nom × `39.8%` R-win); market leader is **Jon Ossoff at 16.8%** (Vance market is `12.3%`). Vance is `+4.7` pts from the market leader's price (passes the literal ±10-pt rule), though three top-5 names trigger `model_market_disagree` (>8 pts): Vance (`21.5%` vs `12.3%`), Harris (`14.8%` vs `2.8%`), Ossoff (`4.2%` vs `16.8%`).
  - *Why the board looks this way (expected under Spec §6.2 + current data, worth documenting in `PROGRESS.md`):* Harris is the sole Democrat with `structural` points (`former_nominee = 4`), so z-scoring gives her `z = +3.00` (same ceiling as Vance's `sitting_vp = 10`), plus #1 D polls (`17.2%`) and #1 D favorability (`+68`). Vance sweeps every Republican signal (polls, market, endorsements `z=+3.0`, structural `z=+3.0`, favorability `z=+1.22` from a 66-vs-64-vs-62 3-person spread). Ossoff trails on D polls (`12.0%`), favorability (`+47`), and name recognition (`60%`), while markets remain capped at 20%.
  - *Note:* Once **Finding #3** (dead-signal weight leakage) and **Finding #4** (TFC adjustment) are fixed, Democratic odds rise toward ~68% and D nomination weights redistribute the 17.1% dead endorsement weight, shifting the top of the board noticeably (likely lifting the top Democrat closer to Vance). Re-check `softmax_k` and the ±10-pt leader check after those two fixes!
- **Range widths (roughly 5–15 pts for leaders):** Vance `11.9–26.8%` (14.9 pts), Harris `9.1–20.1%` (11.0 pts), Rubio `3.2–8.4%` (5.2 pts). Passes.
- **Party odds:** Currently `58.8% D / 40.2% R` (with seeded mood) vs `66.5–67.5%` raw markets (`69.0%` trimmed). With the TFC fix, this moves to `67.9% D / 31.1% R`.
- **Performance:** Model + 1,000-run ranges completes in `~0.14 s` (well under the `<3 s` target).
- **Missing acceptance deliverable:** `docs/PROGRESS.md` has no Phase 3 section yet (Finding #13).

---

## 5. Quality Control Findings

Ordered from most severe to least severe. Every finding below was directly verified against the codebase and offline runs.

### 1. [Blocker] `GET /api/candidates/{id}` crashes with HTTP 500 (`TypeError`) once a 30-day-old forecast exists
- **Files:** `engine/forecast/explain/why.py:111-117`, `engine/forecast/api/app.py:164-166`
- **Problem:** `app.py:166` stores a string (`since_map["_date"] = latest_forecast().reference_date`) inside the same dict that holds float `since` deltas. `why.py:112-113` calls `max(moves_since.values())` and `min(moves_since.values())` across all dict values without excluding `"_date"`.
- **Concrete failure:** Verified via `TestClient` after inserting a forecast dated 36 days earlier and re-running the model: `GET /api/candidates/vance` (and every other candidate profile endpoint) crashes with `TypeError: '>' not supported between instances of 'str' and 'float'`.
- **Fix:** Pass `reference_date: Optional[str]` as a separate argument to `bullets()` instead of packing `"_date"` into `moves_since` (or filter numeric values before calling `max`/`min`).

### 2. [Blocker] Division by zero / `NaN` in `someone_else_party` when nomination markets are missing
- **Files:** `engine/forecast/model/core.py:76-86, 177-182`, `engine/forecast/model/inputs.py:174`, `engine/tests/test_model.py:85-89`
- **Problem:** When nomination market data is absent, `tracked_market_sum` is `0.0`, so `someone_else_target()` computes `max(0.10, 1 - 0.0) = 1.0`. Line 180 then divides by `1 - target` (`0.0`), producing `X = inf`, `shares = 0.0` for all candidates, and `so_party[party] = inf / inf = NaN`, which poisons `party_odds` and `someone_else`. `test_model.py:89` missed this because `drop="market"` cleared `v["market"]` without zeroing `tracked_market_sum`.
- **Concrete failure:** Verified on the live snapshot with nomination markets cleared: `core.py:180` emits `RuntimeWarning: divide by zero`, `P_nom` collapses to `0.0` for every candidate, and `someone_else_party["D"]` becomes `NaN` (violating Spec §11).
- **Fix:** When `tracked_market_sum <= 0`, fall back to `se["floor"]` (`0.10`), and cap `target` in `someone_else_target()` at e.g. `0.95`. Compute `tracked_market_sum` from normalized probabilities `p` (or `min(sum(raw_avg), 1.0)`), and update `test_missing_any_source_still_forecasts` to also zero `tracked_market_sum` when `drop == "market"`.

### 3. [Blocker] Dead-signal weight leakage: all-zero (`endorsements`) and `<3`-value (`early_states`) nomination signals keep full weight instead of redistributing
- **Files:** `engine/forecast/model/core.py:170`, `engine/forecast/model/inputs.py:163, 169`
- **Problem:** `core.py:170` checks `not np.all(np.isnan(cols[kk]))` to decide which nomination signals are available. Because `endorsements` and `structural` default to `0.0` (never `NaN`) and signals with 1–2 populated candidates (`early_states`, early `money`/`favorability`) are not all-NaN, those signals stay in `available` even though `zscores()` zeroes the entire column (`sd == 0` or `cnt < 3`). Their weight is wasted on `0` instead of redistributed per Spec §6.2.
- **Concrete failure:** Verified on today's live DB: Democratic `endorsements` has `0.0` for all 18 candidates (`max|z| = 0.0`) yet consumes **17.1%** of the Democratic nomination weight; Republican `early_states` has only 2 candidates (`cnt = 2 < 3`, `max|z| = 0.0`) yet consumes **5.3%** of Republican nomination weight (and appears in the Forecast screen's "Weights today" panel).
- **Fix:** Determine `available` from whether the un-noised central signal has at least the minimum non-null count and `sd > 1e-12` (i.e., `np.any(np.abs(Z_central[kk]) > 0)`), and use that same `available` list for both central and range runs.

### 4. [Important] Time-for-Change re-fit is distorted by the 2020 COVID GDP outlier (−28%) and gives a sitting-incumbent bonus to an open-seat 2028 race
- **Files:** `engine/forecast/config/weights.yaml:26-29`, `engine/forecast/model/backtest.py:33-62`, `engine/forecast/model/inputs.py:191-197`, `docs/BACKTEST.md:9-14`
- **Problem:** Including 2020 (`gdp_q2_growth = -28.0%`, outside Spec §5.3's own `±20` bound) collapses the GDP slope from `0.55` to `0.206` and doubles leave-one-out RMSE (`4.08` vs `2.16`). Worse, fitting `in_party_two_plus_terms` alone bakes the `+4`-point first-term sitting-incumbent bonus into the `52.74` intercept (9 of 10 historical `two_plus_terms == 0` races had a sitting president running), so setting `in_party_two_plus_terms: false` for 2028 wrongly awards that incumbent bonus to a term-limited open seat.
- **Concrete failure:** With sitting-president net approval at `−21.6`, the re-fit predicts Republicans win the 2028 popular vote (`50.87%`, R+1.75), dragging the party race to `45.8% D` without mood and `58.8% D` with D+7.7 mood (vs `67–69% D` in markets). Re-fitting Abramowitz's actual `first_term_incumbent` dummy (`incumbent_running and not two_plus_terms`) excluding 2020 yields `(47.62, 0.101, 0.573, +4.01)`, cuts LOO RMSE to `2.06`, improves 1980–2024 Brier to `0.090`, and produces `D+5.22` (`67.9% D` with mood, `62.2% D` without).
- **Fix:** Replace `two_terms` with `first_term_incumbent` (`false` for 2028), exclude 2020 when fitting in `backtest.py`, update `weights.yaml` and `docs/BACKTEST.md`, and document the change in `docs/DECISIONS.md`.

### 5. [Important] Dirichlet weight wiggles in the 1,000-run range method are centered on uncapped weights when signals are missing
- **Files:** `engine/forecast/model/core.py:58-73`
- **Problem:** `_weights_matrix()` normalizes `b = b / b.sum()` without capping `market` at `0.20`, draws `Dirichlet(60 * b[pos])` centered on the uncapped vector (e.g., `market = 0.267–0.50`), and only clips afterward via `cap_rows()`. This biases nearly all draws against the `0.20` ceiling instead of varying around the capped base weights (Spec §8 step 1).
- **Concrete failure:** Verified with `available = ["market", "base"]`: `b` is `[0.50, 0.50]` and **100.0%** of all 1,000 Dirichlet draws clip to `market = 0.200000`, destroying weight uncertainty.
- **Fix:** Apply `enforce(base, available, cap)` to compute the effective base weights *before* drawing from `rng.dirichlet(conc * b[pos], size=R)`, then re-apply `cap_rows(W, market_idx, cap)`.

### 6. [Important] `what_moved` assigns nonlinear interaction residuals to `"roster"` (making normalization a no-op) and mislabels multi-signal moves
- **Files:** `engine/forecast/model/run.py:84-119`
- **Problem:** `run.py:102-103` puts `total[cid] - sum(contrib[cid].values())` into `contrib[cid]["roster"]` even when no candidate joined or left. Because `sum(contrib[cid].values())` then identically equals `total[cid]`, the normalization on lines 105–106 multiplies by `1.0` (a no-op), and any large nonlinear interaction between simultaneous signal changes is attributed to `"roster"` (often with the opposite sign of `total[cid]`). Also, `_align` overwrites `o["as_of"]`, ignoring pure calendar weight shifts when the roster is unchanged.
- **Concrete failure:** Verified with zero roster changes (Ossoff polls/fav up while D fundamentals/mood drop): Harris drops `−12.9` points and `what_moved` reports `input_id='roster'`, `text='Mostly from roster (up).'`.
- **Fix:** Measure roster change directly as `base_res - old_full` (only when the candidate set actually changed), drop the catch-all residual bucket, and normalize the swap contributions to sum to `total[cid]` per Spec §7.1 (selecting the headline driver by largest same-sign / raw swap magnitude when contributions oppose).

### 7. [Important] Missing `status == "nominee"` lock (`P(nom) = 1`) and 2-candidate primary collapse (`<3` rule)
- **Files:** `engine/forecast/model/core.py:44-55, 136-185`, `engine/forecast/model/backtest.py:118-130`, `docs/BACKTEST.md:40`
- **Problem:** (a) Spec §6.2 requires `P(nomination) = 1` when Samuel accepts a presumptive `nominee`; `core.py` ignores `status == "nominee"`. (b) `zscores()` zeroes out any signal with `cnt < 3` even when only 2 candidates remain in the party, turning any two-way primary into a 50/50 coin flip.
- **Concrete failure:** Verified: setting `vance.status = "nominee"` leaves `p_nom = 0.540` instead of `1.0`. In `backtest.py`, `2016 D` (only Clinton and Sanders in `nomination_history.csv`) zeroes both polls (`52.1` vs `37.3`) and endorsements (`463` vs `2`), giving Clinton `45%` and a `0.505` Brier score.
- **Fix:** In `core.py`, lock `P_nom = 1.0` (and rivals + `someone_else_party` = `0.0`) when a party has an active candidate with `status == "nominee"`. In `zscores()`, require `cnt >= min(3, X.shape[1])` (with `X.shape[1] >= 2`), keeping the `<3` guard whenever ≥3 candidates are in the field while allowing two-way primaries to score normally; re-run `backtest.py`.

### 8. [Important] Confirming a provisional candidate re-enables bare-surname aliasing (Phase 2 #3 regression)
- **Files:** `engine/forecast/db/content.py:70-74`, `engine/forecast/candidates.py:46-51`
- **Problem:** `candidates.py:49` only omits bare surname `short` when `self.provisional` is `True`, but `content.py:74` sets `provisional = (r["state"] == "active")`. Clicking "Keep tracking" sets `state = "confirmed"`, which makes `provisional = False` and re-indexes `short = r["name"].split()[-1]` into `Registry._alias`.
- **Concrete failure:** Verified on live DB copy: confirming `Sarah Huckabee Sanders` causes `reg.resolve("Sanders (I)")` to return `sarah_huckabee_sanders` (misattributing Bernie Sanders poll columns).
- **Fix:** Never index bare-surname `short` for any candidate loaded from `provisional_candidates` (e.g., set an explicit `match_short: bool = True` field that is `False` for all rows from `provisional_candidates`, regardless of `active`/`confirmed` state).

### 9. [Minor] Party-odds identity can drift past ±0.5 pp in late-2028 scenarios with strong electability
- **Files:** `engine/forecast/model/core.py:246-276`
- **Problem:** Because the normal CDF is nonlinear and `e_i` is clipped at `±3`, `Σ P_nom_i × P(party | M ± e_i) + someone_else × P(party | M)` can diverge from `p_generic[party]` (and `D + R + third_party` can deviate from 1) when `shrink` falls to `0.25` and `sigma` falls to `3.0`.
- **Concrete failure:** Verified on an Oct 2028 test snapshot (`shrink=0.25, sigma=3.0`): `|party_odds["D"] - p_generic["D"]| = 1.27 pp` (exceeding Spec §11's `±0.5 pp` bound).
- **Fix:** Rescale each party's `p_win_i` (or recenter `e_i_used` after clipping and apply a small proportional factor per party) so the nomination-weighted average equals `p_generic[party]` exactly while preserving relative electability differences.

### 10. [Minor] Non-top-10 candidates get zero-width ranges (`lo == median == hi`) and `market_pres = None` on `/api/candidates/{id}` and `NULL` bounds in `candidate_daily`
- **Files:** `engine/forecast/model/run.py:254, 286, 299-305`, `engine/forecast/api/app.py:180, 189`
- **Problem:** `rr.p_pres` computes 1,000-run ranges for every candidate, but `run.py` only stores `lo`/`hi` for top-10 rows. For #11+, `candidate_daily` stores `NULL` bounds and `app.py:180` returns `Range(median=p, lo=p, hi=p)` (fake-precise zero width, contradicting Spec Rule 7) and `stats["market_pres"] = None`.
- **Concrete failure:** Verified on `GET /api/candidates/shapiro`: returns `p_pres = {median: 0.0102, lo: 0.0102, hi: 0.0102}` and `market_pres = null`.
- **Fix:** Store `p_pres_lo` and `p_pres_hi` in `details["candidates"][cid]` and `candidate_daily` for all candidates, and read `inputs["comparison"].get(cid, {}).get("avg")` for `stats["market_pres"]`.

### 11. [Minor] `weights.py:half_life()` ignores `cfg["poll_half_life_days"]`; range runs omit H2H electability noise and hard-code `n=600` for early states
- **Files:** `engine/forecast/model/weights.py:106-107`, `engine/forecast/model/core.py:161, 229-232`, `engine/forecast/model/inputs.py:145-151`
- **Problem:** `half_life()` hard-codes `14.0`/`7.0` instead of reading `cfg["poll_half_life_days"]`; `core.py:161` hard-codes `n_eff_sample = 600` for early-state range noise; `core.py:229-232` computes electability in range runs from un-noised `v["margin"]` rather than the noised H2H draws from line 216.
- **Concrete failure:** Changing `poll_half_life_days` in `weights.yaml` has no effect; H2H sampling error does not propagate into candidate electability ranges.
- **Fix:** Read `cfg["poll_half_life_days"]` in `half_life()`, carry early-state `n_eff_sample` in `inputs.py`, and feed the noised H2H draws into electability during range runs.

### 12. [Minor] Empty-bullet slot stealing and negative-favorability sign bug in `explain/why.py`
- **Files:** `engine/forecast/explain/why.py:59, 115-137`
- **Problem:** Lines 115, 117, 119, 122, 135 append `Bullet(text=fill(...) or "", ...)` before filtering blank texts at lines 136–137, allowing a skipped template to consume one of the 3 `len(win) < 3` / `len(lose) < 3` slots. Line 59 checks `if me.get("favorability")` instead of `> 0`, which would render `"net +-5"` if a candidate with negative favorability led an even more negative field.
- **Concrete failure:** A missing template field can silently shorten `why_win` / `why_lose` below 3 bullets even when valid bullets remain.
- **Fix:** Only append when `t = fill(...)` is non-empty, and require `(me.get("favorability") or 0) > 0` in `win_text("favorability")`.

### 13. [Minor] Phase 3 notes missing from `docs/PROGRESS.md` and `docs/DECISIONS.md`
- **Files:** `docs/PROGRESS.md`, `docs/DECISIONS.md`, `engine/forecast/model/run.py:46`
- **Problem:** Spec §0 and §12 Phase 3 require a Phase 3 entry in `docs/PROGRESS.md` (explaining any model-vs-market party-odds gap) and logging spec deviations in `docs/DECISIONS.md`. Neither the TFC adjustment nor `_range()` dot-inclusion widening (cited at `run.py:46`) is recorded in `docs/DECISIONS.md`, and `docs/PROGRESS.md` stops at Phase 2.
- **Concrete failure:** Phase 3 acceptance documentation is incomplete and `run.py:46` points to an absent `DECISIONS.md` entry.
- **Fix:** Add the Phase 3 summary to `docs/PROGRESS.md` and log the adjusted TFC specification and `_range()` band-inclusion rule in `docs/DECISIONS.md`.
