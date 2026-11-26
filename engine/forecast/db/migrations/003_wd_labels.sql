-- Lasting cache of Wikidata item names (offices, districts, elections) used by the automated profiles.
CREATE TABLE IF NOT EXISTS wd_labels (qid TEXT PRIMARY KEY, label TEXT);
