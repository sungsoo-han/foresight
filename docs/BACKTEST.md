# Backtest sanity check

Spec section 11: a sanity check, **not** a fit. The weights stay as set by judgment; this only flags anything absurd. Data and sources: `engine/forecast/model/data/` (see its README).

## General election, 1980–2024 (fundamentals + 50/50 base only)

June-of-election-year setting: σ = 3.9 points, weights fundamentals 60% / base 40% (party mood, markets and head-to-heads did not exist in comparable form, so their weight is spread as the model does when a signal is missing).

| Time-for-Change coefficients | intercept | approval | GDP | dummy | Out-of-sample RMSE (pts) | Brier | Winners under 10% |
|---|---|---|---|---|---|---|---|
| Spec starting values | 47.30 | 0.107 | 0.540 | -4.30 (2+ terms) | 6.03 | 0.142 | none |
| Re-fit, two-terms dummy, all years | 52.74 | 0.119 | 0.206 | -3.90 (2+ terms) | 4.08 | 0.102 | none |
| Re-fit, first-term-incumbent dummy, excl. 2020 (in use) | 47.62 | 0.101 | 0.573 | +4.01 (first-term incumbent) | 2.06 | 0.090 | none |

**In use: the first-term-incumbent re-fit excluding 2020** (Neon's Phase 3 review). The spec's starting values subtract 4.3 points after two terms but have no first-term incumbency bonus, so they under-predict the in-party in most years. A re-fit with only the two-terms dummy hides a sitting-incumbent bonus in its intercept, which wrongly favours the in-party in an open-seat year like 2028, and 2020's −28% COVID quarter distorts its GDP slope. The published Time for Change model uses the first-term-incumbent dummy; 2028 has no incumbent running, so it is 0.

| Year | Winner | P(D wins), in use | P(winner) | Predicted in-party share | Actual |
|---|---|---|---|---|---|
| 1980 | R | 4% | 95% | 44.3 | 44.7 |
| 1984 | R | 1% | 98% | 57.5 | 59.2 |
| 1988 | R | 26% | 73% | 51.5 | 53.9 |
| 1992 | D | 58% | 58% | 48.4 | 46.5 |
| 1996 | D | 93% | 93% | 56.5 | 54.7 |
| 2000 | R | 75% | 24% | 53.4 | 50.3 |
| 2004 | R | 13% | 86% | 53.3 | 51.2 |
| 2008 | D | 87% | 87% | 45.0 | 46.3 |
| 2012 | D | 67% | 67% | 52.5 | 52.0 |
| 2016 | R | 28% | 71% | 48.8 | 51.1 |
| 2020 | D | 99% | 99% | 33.7 | 47.7 |
| 2024 | R | 19% | 80% | 47.7 | 49.2 |

## Nominations, 2008–2024 (polls + endorsements only)

Pre-first-contest national poll average and endorsement points, with the spec's "now" weights; markets, favorability, early states and money are missing historically, so their weight is spread over the two signals. Name-recognition discount off (it fades by the first contest). Someone-else share 10%.

| Race | Winner | Model P(winner) | Model favourite | Brier |
|---|---|---|---|---|
| 2008 D | Barack Obama | 9% | Hillary Clinton | 1.463 |
| 2008 R | John McCain | 27% | Rudy Giuliani | 0.749 |
| 2012 R | Mitt Romney | 50% | Mitt Romney | 0.348 |
| 2016 D | Hillary Clinton | 86% | Hillary Clinton | 0.020 |
| 2016 R | Donald Trump | 48% | Donald Trump | 0.351 |
| 2020 D | Joe Biden | 68% | Joe Biden | 0.126 |
| 2024 R | Donald Trump | 84% | Donald Trump | 0.027 |

Mean Brier (sum over candidates per race): 0.441. Winners under 10%: 2008 D.

<!-- calibration:start -->
## Calibration gate (Quant v2, Phase 1)

A fitted or new-data value replaces a hand-set one only if it scores better on **both** leave-one-cycle-out Brier score and log loss (lower is better for both). Brier and log loss are averaged within each race, cycle or market event first, so every group counts once. *n* is groups / scored readings. Weekly readings within one cycle are highly correlated, so the number of groups is the honest sample size, and it is small. Rebuild with `engine/.venv/bin/python -m forecast.model.calibrate`.

| Parameter | Hand-set | Brier | Log loss | Candidate | Brier | Log loss | n | Result |
|---|---|---|---|---|---|---|---|---|
| σ by days to Election Day | straight line, 8.0 pts now → 3.0 on Election Day | 0.2005 | 0.7699 | √(a² + b·days), fitted | 0.1840 | 0.5576 | 15 / 535 | kept the old value (see note) |
| σ on the model's own June reading | σ = 3.9 pts | 0.1207 | 0.3576 | σ = 8.5 pts (fitted curve) | 0.1339 | 0.4264 | 18 / 18 | kept the old value |
| Softmax k (nominations) | k = 1.60 | 0.4930 | 1.1145 | k fitted on the other cycles | 0.5152 | 1.1605 | 16 / 268 | kept the old value |
| Name recognition from pageviews | everyone 0.6 | 0.1847 | 0.4822 | pageviews, line fitted to surveys | 0.1356 | 0.3830 | 4 / 123 | kept the old value (see note) |
| Pageviews ranked within the field (k re-fitted for each) | same for everyone, own k | 0.0235 | 0.1185 | ranked by pageviews, own k | 0.0216 | 0.1116 | 4 / 123 | kept the old value (see note) |
| Long-shot exponent | α = 1.15 | 0.4064 | 0.7018 | α fitted on the other cycle | 0.4164 | 0.7264 | 60 / 212 | kept the old value |
| 24-hour time-weighted market price | latest price | 0.3264 | 0.5447 | 24-hour time-weighted price | 0.3354 | 0.5568 | 59 / 115 | kept the old value |

Notes:

- **σ by days to Election Day.** Full-sample fit: a = 6.35 pts, b = 0.2455 pts²/day (σ = 6.3 on Election Day, 10.1 at 250 days, 14.9 at 737 days). Scored on 538's national poll average, 0 to about 250 days out (the archive starts in the spring of each election year). Each of the 15 cycles counts once. Fitted on 2000-2024 alone the curve is much narrower: σ = 3.9 on Election Day and 5.0 at 250 days, close to the hand-set line (3.0 and 4.7); most of the wider error comes from 1968-1996 (1968 and 1980 missed by 8 to 9 points). Scored better but not adopted: the same curve lost the second σ test (the model's own June reading, next row).
- **σ on the model's own June reading.** Full-sample fit: the curve gives σ = 8.5 at 130 days out. Fundamentals (Time for Change, re-fitted without each scored year) plus the 50/50 base, 1952-2024 without 2020: 18 elections, one reading each. A second test of the same σ curve; it must win both to be adopted.
- **Softmax k (nominations).** Full-sample fit: k = 1.65 on all races (leave-one-out fits ranged 1.55 to 1.85). 16 nomination races without an incumbent, 1980-2024 (12 cycles), polls as the only signal, weekly readings from 7 days to about a year before the first contest (most races only have the last 3 months). In the live model the score blends several signals, so its spread is narrower.
- **Name recognition from pageviews.** Full-sample fit: 0 at 10^-22.6 and 1 at 10^10.9 views a day, from 9 candidates, r² = 0.005. The line from pageviews to name recognition is fitted to the 9 candidates with a sourced in-party 'no opinion' share (Economist/YouGov, Nov 2026). Scored on 2016 D, 2016 R, 2020 D and 2024 R (pageview data starts July 2015): 4 races in 3 cycles. Scored better but not adopted: pageviews do not track surveyed name recognition (r² = 0.005); the fitted line is nearly flat, so this only scales every poll up a little. That scaling is what k already does, and the 16-race k test does not support it.
- **Pageviews ranked within the field (k re-fitted for each).** Full-sample fit: k re-fitted: 6.0, 6.0, 6.0 (same) and 6.0, 6.0, 6.0 (ranked). This isolates whether pageviews carry information: both sides get their own k, so a plain sharpening of the poll signal can't explain a win. Scored better but not adopted: in all 4 races the poll leader won, so the fits push k to the top of the search range (6) for both versions; the sample can't tell these apart.
- **Long-shot exponent.** Full-sample fit: α = 0.95 on both cycles (fitted on 2024 only: 1.33; on 2025-26 only: 0.90). For reference, no adjustment (α = 1) scores Brier 0.4021, log loss 0.6931. Hand-set 1.15 held up better out of sample because the two cycles disagree (1.33 vs 0.90 above). In-sample, no adjustment at all (α = 1) scores slightly better than 1.15, so the evidence that the long-shot trim helps is weak either way; it stays because changing it needs an out-of-sample win. Settled Polymarket election events with 3+ outcomes and $2M+ volume: 14 in the 2024 cycle, 46 in 2025-26, priced 7, 14, 30 and 90 days before they closed. Only 2 cycles, so leave-one-cycle-out means fitting on one and scoring the other. US and foreign elections are pooled.
- **24-hour time-weighted market price.** Full-sample fit: no parameter. Same settled events, 7 and 14 days before close, hourly prices; the same long-shot exponent (α = 1.15) for both. The latest price was the better guide: averaging over a day mostly lags real news.

Range-only changes (realised market volatility and Wikipedia attention spikes) only ever widen a range and never move a central number, so Brier score and log loss cannot score them; they are not gated and are described in the Methodology.
<!-- calibration:end -->
