-- Workstream B (Phase 1 calibration): daily English Wikipedia pageviews per tracked candidate (Wikimedia REST API).
CREATE TABLE IF NOT EXISTS pageviews (
  candidate_id TEXT NOT NULL, date TEXT NOT NULL, views INTEGER NOT NULL, title TEXT, fetched_at TEXT NOT NULL,
  PRIMARY KEY (candidate_id, date)
);
