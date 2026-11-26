-- ForeSight SQLite schema (spec 5.2). All timestamps are UTC ISO-8601 strings ending in Z.
-- Migrations live in db/migrations/NNN_name.sql and are applied in order by db/store.py.
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS fetch_log (
  id INTEGER PRIMARY KEY, source_id TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
  status TEXT NOT NULL CHECK (status IN ('ok','failed','skipped','stale')), http_status INTEGER,
  error TEXT, bytes INTEGER, records INTEGER, job_id TEXT
);
CREATE INDEX IF NOT EXISTS ix_fetch_log_source ON fetch_log(source_id, started_at);

-- Per-source running state: last good time, consecutive failures, last record count (layout guard).
CREATE TABLE IF NOT EXISTS source_state (
  source_id TEXT PRIMARY KEY, last_success TEXT, last_attempt TEXT, last_error TEXT,
  consecutive_failures INTEGER NOT NULL DEFAULT 0, last_records INTEGER, flag TEXT, note TEXT,
  meta TEXT  -- JSON (e.g. wiki revision ids)
);

CREATE TABLE IF NOT EXISTS market_prices (
  id INTEGER PRIMARY KEY, fetched_at TEXT NOT NULL, venue TEXT NOT NULL, market TEXT NOT NULL,
  candidate_id TEXT, party TEXT, raw_name TEXT, bid REAL, ask REAL, last REAL, mid REAL, used_price REAL,
  volume REAL, volume_24h REAL, volume_7d REAL, wide_spread INTEGER NOT NULL DEFAULT 0,
  source_url TEXT, source_ts TEXT, job_id TEXT
);
CREATE INDEX IF NOT EXISTS ix_market ON market_prices(venue, market, fetched_at);
CREATE INDEX IF NOT EXISTS ix_market_cand ON market_prices(candidate_id, fetched_at);

CREATE TABLE IF NOT EXISTS market_event_flags (
  id INTEGER PRIMARY KEY, fetched_at TEXT NOT NULL, venue TEXT NOT NULL, market TEXT NOT NULL,
  price_sum REAL, flag TEXT
);

CREATE TABLE IF NOT EXISTS polls (
  id INTEGER PRIMARY KEY, poll_key TEXT NOT NULL, pollster TEXT NOT NULL, start_date TEXT, end_date TEXT NOT NULL,
  sample_size INTEGER, population TEXT, geography TEXT NOT NULL, race TEXT NOT NULL, matchup TEXT,
  candidate_id TEXT NOT NULL, share REAL, source_url TEXT, wiki_revision INTEGER, first_seen_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL, version_flag TEXT, fetched_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_polls ON polls(poll_key, candidate_id);
CREATE INDEX IF NOT EXISTS ix_polls_race ON polls(race, geography, end_date);

CREATE TABLE IF NOT EXISTS approval_polls (
  id INTEGER PRIMARY KEY, poll_key TEXT NOT NULL UNIQUE, pollster TEXT NOT NULL, start_date TEXT, end_date TEXT NOT NULL,
  sample_size INTEGER, population TEXT, approve REAL NOT NULL, disapprove REAL NOT NULL,
  source_url TEXT, wiki_revision INTEGER, first_seen_at TEXT NOT NULL, fetched_at TEXT
);

CREATE TABLE IF NOT EXISTS manual_inputs (
  id INTEGER PRIMARY KEY, input_type TEXT NOT NULL, candidate_id TEXT, party TEXT,
  value REAL, favorable REAL, unfavorable REAL, no_opinion REAL, approve REAL, disapprove REAL,
  as_of_date TEXT NOT NULL, source_url TEXT NOT NULL, entered_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS econ (
  series_id TEXT NOT NULL, obs_date TEXT NOT NULL, value REAL, realtime_start TEXT NOT NULL, fetched_at TEXT NOT NULL,
  source_url TEXT, PRIMARY KEY (series_id, obs_date, realtime_start)
);

CREATE TABLE IF NOT EXISTS fec_filings (
  candidate_id TEXT NOT NULL, fec_candidate_id TEXT NOT NULL, name TEXT, party TEXT, first_file_date TEXT,
  fetched_at TEXT NOT NULL, PRIMARY KEY (candidate_id, fec_candidate_id)
);
CREATE TABLE IF NOT EXISTS fec_totals (
  id INTEGER PRIMARY KEY, candidate_id TEXT NOT NULL, fec_candidate_id TEXT, fetched_at TEXT NOT NULL,
  receipts REAL, cash_on_hand REAL, small_donor_receipts REAL, coverage_end_date TEXT, flag TEXT
);

CREATE TABLE IF NOT EXISTS endorsements (
  endorser TEXT NOT NULL, endorser_type TEXT NOT NULL, candidate_id TEXT NOT NULL, date TEXT, source_url TEXT, note TEXT,
  PRIMARY KEY (endorser, candidate_id)
);
CREATE TABLE IF NOT EXISTS structural (
  candidate_id TEXT PRIMARY KEY, sitting_vp INTEGER, prior_runner_up INTEGER, backed_by_sitting_president INTEGER,
  former_nominee INTEGER, source_url TEXT
);
CREATE TABLE IF NOT EXISTS calendar (
  party TEXT NOT NULL, ord INTEGER NOT NULL, state TEXT NOT NULL, date TEXT, type TEXT, delegates INTEGER,
  PRIMARY KEY (party, ord)
);
CREATE TABLE IF NOT EXISTS yaml_mirror_state (name TEXT PRIMARY KEY, mtime REAL, loaded_at TEXT);

CREATE TABLE IF NOT EXISTS wiki_bios (
  candidate_id TEXT PRIMARY KEY, title TEXT, extract TEXT, thumbnail_url TEXT, page_url TEXT, checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS voteview (
  bioguide_id TEXT NOT NULL, congress INTEGER NOT NULL, chamber TEXT, nominate_dim1 REAL, nominate_dim2 REAL,
  fetched_at TEXT NOT NULL, PRIMARY KEY (bioguide_id, congress, chamber)
);
CREATE TABLE IF NOT EXISTS gdelt_buzz (
  candidate_id TEXT NOT NULL, date TEXT NOT NULL, value REAL, fetched_at TEXT NOT NULL, PRIMARY KEY (candidate_id, date)
);

-- Running-status proposals (S11): never applied until Samuel accepts.
CREATE TABLE IF NOT EXISTS status_proposals (
  key TEXT PRIMARY KEY, candidate_id TEXT NOT NULL, current_status TEXT, proposed_status TEXT NOT NULL,
  evidence TEXT, source_url TEXT, first_seen_at TEXT NOT NULL, resolved TEXT  -- NULL | accepted | dismissed
);
CREATE TABLE IF NOT EXISTS status_overrides (candidate_id TEXT PRIMARY KEY, status TEXT NOT NULL, accepted_at TEXT NOT NULL);

-- Provisional candidates discovered in the markets (Samuel's "fully dynamic" instruction; DECISIONS #1).
CREATE TABLE IF NOT EXISTS provisional_candidates (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, party TEXT NOT NULL, first_seen_at TEXT NOT NULL, source TEXT,
  max_price REAL, state TEXT NOT NULL DEFAULT 'active'  -- active | confirmed | hidden
);

CREATE TABLE IF NOT EXISTS forecasts (
  id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, json TEXT NOT NULL, model_version TEXT, weights_version TEXT,
  inputs_json TEXT  -- the model inputs used, so "what moved" can swap one signal at a time
);
CREATE TABLE IF NOT EXISTS candidate_daily (
  date TEXT NOT NULL, candidate_id TEXT NOT NULL, p_pres_median REAL, p_pres_lo REAL, p_pres_hi REAL,
  p_nom REAL, p_party REAL, market_avg REAL, PRIMARY KEY (date, candidate_id)
);
CREATE TABLE IF NOT EXISTS rejected_records (
  id INTEGER PRIMARY KEY, source_id TEXT NOT NULL, fetched_at TEXT NOT NULL, raw TEXT, reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS unmatched_names (
  name TEXT NOT NULL, source_id TEXT NOT NULL, first_seen_at TEXT NOT NULL, last_seen_at TEXT, count INTEGER NOT NULL DEFAULT 1,
  max_price REAL, context TEXT, PRIMARY KEY (name, source_id)
);
