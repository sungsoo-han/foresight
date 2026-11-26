"""Workstream B (Phase 1 calibration): small checks of the new pure functions. Live behaviour is proven by a real
refresh on a database copy (see docs/BACKTEST.md), not here."""
from datetime import date

from forecast.model.weights import sigma_for
from forecast.scrapers.market_micro import summarize
from forecast.scrapers.pageviews import parse


def test_summarize_twap_and_volatility():
    now = 1_000_000.0
    flat = [(now - h * 3600, 0.20) for h in range(0, 24 * 7)]
    s = summarize(flat, now)
    assert abs(s["twap_24h"] - 0.20) < 1e-9 and s["rv_daily"] == 0.0
    # One jump 12 hours ago: the 24-hour average sits between the two levels.
    jump = [(t, 0.30 if now - t <= 12 * 3600 else 0.20) for t, _ in flat]
    s = summarize(jump, now)
    assert 0.2 < s["twap_24h"] < 0.3 and s["rv_daily"] > 0


def test_pageviews_parse():
    recs = parse({"items": [{"timestamp": "2026112500", "views": 1234}]}, "x", "X")
    assert recs[0].date == "2026-11-25" and recs[0].views == 1234


def test_sigma_curve_held_flat_beyond_data():
    cfg = {"simulation": {"election_day": "2028-11-07", "sigma_start_date": "2026-11-01", "sigma_now": 8.0,
                          "sigma_election_day": 3.0},
           "sigma_curve": {"at_election_day": 4.0, "per_day": 0.1, "max_days": 100}}
    assert abs(sigma_for(cfg, date(2028, 11, 7)) - 4.0) < 1e-9
    assert sigma_for(cfg, date(2027, 1, 1)) == sigma_for(cfg, date(2028, 7, 30))   # both beyond 100 days
