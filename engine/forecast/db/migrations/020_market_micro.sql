-- Workstream B (Phase 1 calibration): market microstructure per tracked contract. Spread and depth from the order
-- book; a 24-hour time-weighted price and realised volatility from hourly price history.
CREATE TABLE IF NOT EXISTS market_micro (
  id INTEGER PRIMARY KEY, fetched_at TEXT NOT NULL, venue TEXT NOT NULL, market TEXT NOT NULL,
  candidate_id TEXT, party TEXT, raw_name TEXT, contract TEXT,
  bid REAL, ask REAL, spread REAL, bid_depth REAL, ask_depth REAL, microprice REAL,
  twap_24h REAL, rv_daily REAL, n_points INTEGER, last_point_at TEXT, job_id TEXT
);
CREATE INDEX IF NOT EXISTS ix_market_micro ON market_micro(venue, market, fetched_at);
