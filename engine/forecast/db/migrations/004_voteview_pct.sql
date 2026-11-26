-- Where each member sits in their chamber: share of that Congress's chamber with a lower (more liberal) DW-NOMINATE
-- dimension 1. Lets profiles say "more conservative than 80% of the Senate".
ALTER TABLE voteview ADD COLUMN chamber_pct REAL;
