-- Automated (extractive, AI-free) profiles and resolved identities (Wikipedia/Wikidata).
CREATE TABLE IF NOT EXISTS identities (
  candidate_id TEXT PRIMARY KEY, wikipedia_title TEXT, wikidata_id TEXT, bioguide_id TEXT, confidence TEXT, checked_at TEXT
);
CREATE TABLE IF NOT EXISTS auto_profiles (candidate_id TEXT PRIMARY KEY, json TEXT NOT NULL, generated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS wd_labels (qid TEXT PRIMARY KEY, label TEXT);
