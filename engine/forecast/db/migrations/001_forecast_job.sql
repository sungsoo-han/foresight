-- Link each forecast to the refresh (data pull) that produced it; NULL = recalculated without fetching.
ALTER TABLE forecasts ADD COLUMN job_id TEXT;
CREATE INDEX IF NOT EXISTS ix_fetch_log_job ON fetch_log(job_id);
