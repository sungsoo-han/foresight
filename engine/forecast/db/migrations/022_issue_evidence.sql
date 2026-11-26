-- Issue evidence (plan "Quant v2", workstream A). Every statement is IF NOT EXISTS, so this file is safe to run
-- again: evidence.ensure_schema() runs it once more at startup in case a higher-numbered migration from another
-- change was applied to a database before this file existed.

-- Voteview's member number (ICPSR) for each tracked member, per Congress and chamber: the key used in its vote files.
CREATE TABLE IF NOT EXISTS voteview_icpsr (
  bioguide_id TEXT NOT NULL, congress INTEGER NOT NULL, chamber TEXT NOT NULL, icpsr INTEGER NOT NULL,
  PRIMARY KEY (bioguide_id, congress, chamber)
);

-- How tracked members voted on the anchor roll calls listed in content/anchor_votes.yaml.
-- vote_cast: yea | nay | present | absent
CREATE TABLE IF NOT EXISTS anchor_votes_cast (
  bioguide_id TEXT NOT NULL, congress INTEGER NOT NULL, chamber TEXT NOT NULL, rollnumber INTEGER NOT NULL,
  vote_cast TEXT NOT NULL, vote_date TEXT, fetched_at TEXT NOT NULL,
  PRIMARY KEY (bioguide_id, congress, chamber, rollnumber)
);
-- One row per Voteview file already read: which roster and which anchor list it was read for.
CREATE TABLE IF NOT EXISTS anchor_votes_state (
  congress INTEGER NOT NULL, chamber TEXT NOT NULL, roster_key TEXT, fetched_at TEXT NOT NULL,
  PRIMARY KEY (congress, chamber)
);

-- Bills a tracked member sponsored or cosponsored (Library of Congress bill status data).
CREATE TABLE IF NOT EXISTS member_bills (
  bioguide_id TEXT NOT NULL, role TEXT NOT NULL,            -- sponsor | cosponsor
  congress INTEGER NOT NULL, bill_type TEXT NOT NULL, number INTEGER NOT NULL,
  title TEXT, policy_area TEXT, introduced TEXT, latest_action TEXT, became_law INTEGER NOT NULL DEFAULT 0,
  fetched_at TEXT NOT NULL,
  PRIMARY KEY (bioguide_id, role, congress, bill_type, number)
);
CREATE INDEX IF NOT EXISTS ix_member_bills ON member_bills(bioguide_id);
CREATE TABLE IF NOT EXISTS member_bills_state (
  congress INTEGER NOT NULL, bill_type TEXT NOT NULL, roster_key TEXT, last_modified TEXT, bills INTEGER,
  fetched_at TEXT NOT NULL, PRIMARY KEY (congress, bill_type)
);
