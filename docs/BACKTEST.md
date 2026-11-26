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
