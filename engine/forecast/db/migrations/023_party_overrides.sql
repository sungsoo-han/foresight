-- Party overrides: lets the user move a tracked candidate between D, R, and I (Independent / Third Party).
CREATE TABLE IF NOT EXISTS party_overrides (
  candidate_id TEXT PRIMARY KEY,
  party TEXT NOT NULL CHECK (party IN ('D', 'R', 'I')),
  updated_at TEXT NOT NULL
);
