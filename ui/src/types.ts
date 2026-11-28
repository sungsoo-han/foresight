// Hand-mirrored from engine/forecast/api/schemas.py. Keep in sync.
export type Status = "green" | "amber" | "red" | "off";
export interface Range { median: number; lo: number; hi: number }
export interface SourceStatus {
  id: string; label: string; group: string; status: Status;
  last_success?: string | null; last_attempt?: string | null; last_error?: string | null;
  records?: number | null; note?: string | null; enabled: boolean;
}
export interface Notice {
  kind: "new_name" | "status_change" | "unmatched" | "warning" | "info";
  text: string; candidate_id?: string | null; proposed_status?: string | null; source_url?: string | null; key?: string | null;
}
export interface BoardRow {
  id: string; rank: number; name: string; short: string; party: string; party_name: string; role: string;
  p_pres: Range; p_nom?: number | null; p_party_if_nom?: number | null;
  kalshi?: number | null; polymarket?: number | null; market_avg?: number | null;
  poll_avg?: number | null; poll_n?: number | null; since?: number | null; since_prev?: number | null;
  trend: number[]; flags: string[]; stale_note?: string | null;
}
export interface Move { id: string; name: string; delta: number; text: string; input_id?: string | null }
export interface WeightBar { key: string; label: string; weight: number }
export interface PartyOdds {
  D: Range; R: Range; third_party: number; market_D?: number | null;
  market_D_kalshi?: number | null; market_D_polymarket?: number | null;
}
export interface Forecast {
  app_name: string; cycle_year: number;
  cycle_phase?: "campaign" | "post_election";
  election_day?: string | null; inauguration_day?: string | null;
  next_cycle_year?: number | null; cycle_winner?: string | null;
  created_at: string; as_of_date: string; model_version: string; weights_version: string; is_seed: boolean;
  headline_lead: string; headline_tail: string; reference_date?: string | null;
  party: PartyOdds; board: BoardRow[]; someone_else: Range; moves: Move[]; move_note: string;
  weights_nomination: WeightBar[]; weights_general: WeightBar[]; market_cap: number;
  sources: SourceStatus[]; notices: Notice[]; timings: Record<string, number>;
}
export type JobState = "pending" | "running" | "ok" | "stale" | "failed" | "skipped";
export interface RefreshProgress {
  job_id: string; done: boolean; started_at: string; finished_at?: string | null;
  sources: Record<string, JobState>; errors: Record<string, string>; error?: string | null; forecast_ready?: boolean;
  model?: "pending" | "running" | "ok" | "skipped"; began?: Record<string, string>; expected_s?: Record<string, number>;
  labels?: Record<string, string>; background?: Record<string, [number, number]>;
}
export interface CandidateBasic {
  id: string; name: string; short: string; party: string; party_name: string; role: string; status: string;
  provisional: boolean; from_market?: boolean; in_top10: boolean; rank?: number | null; p_pres?: Range | null; photo_url?: string | null;
  has_profile: boolean;
}
export interface Bullet { text: string; input_id?: string | null }
export type EvidenceKind = "voting_record" | "sponsored_bill" | "cosponsored_bill" | "stated_plan" | "reported" | "inferred";
/** One piece of evidence: a verbatim quote, or a fixed sentence built from votes or bills. */
export interface Evidence { kind: EvidenceKind; text: string; source: string; url?: string | null; date?: string | null; pole?: number | null; sub?: string | null }
export interface SubScore { id: string; label: string; score: number; source: string }
export interface Stance {
  issue_id: string; issue_label: string; stance: string; plan: string[];
  confidence: EvidenceKind; links: string[]; as_of?: string | null;
  econ_score?: number | null; social_score?: number | null;
  evidence: Evidence[]; counts: Record<string, number>; pole?: number | null; pole_minus: string; pole_plus: string;
  subs: SubScore[]; score_source?: string | null; no_record: boolean; shown: boolean;
}
/** An issue pill. `parties` lists the parties it passes the admission test for (enough scored candidates who differ). */
export interface IssueInfo { id: string; label: string; inline?: string; parties: string[]; minus: string; plus: string; tooltip?: string }
export interface Endorsement { endorser: string; endorser_type: string; date?: string | null; source_url?: string | null; points: number }
export interface HistoryPoint { date: string; p_pres_median?: number | null; p_pres_lo?: number | null; p_pres_hi?: number | null; p_nom?: number | null; market_avg?: number | null }
export interface CompassPoint {
  id: string; name: string; short: string; party: string; x?: number | null; y?: number | null; radius?: number | null;
  quadrant?: string | null; why: string; n_scored: number; voteview_dim1?: number | null; p_pres?: number | null; in_top10: boolean;
}
export interface Profile {
  basic: CandidateBasic; verdict: string; intro?: string | null; bio?: string | null; wiki_extract?: string | null; wiki_url?: string | null;
  record?: string | null; why_win: Bullet[]; why_lose: Bullet[]; beliefs: string[]; signature_fights: string[];
  path_to_win?: string | null; biggest_weakness?: string | null; stats: Record<string, number | null>;
  endorsements: Endorsement[]; stances: Stance[]; compass?: CompassPoint | null; history: HistoryPoint[]; buzz: number[]; buzz_source?: "pageviews" | "gdelt" | null;
  sources: { label: string; url: string }[]; last_reviewed?: string | null; draft: boolean; profile_written: boolean;
  origin?: "automated" | "reviewed" | null;
  data_points?: DataPoint[];
}
export interface IssueRow { id: string; name: string; party: string; party_name: string; p_pres?: Range | null; rank?: number | null; stance?: Stance | null; signals?: string | null }
export interface DataPoint { kind: string; label: string; text: string; source: string; url?: string | null }
export interface IssueResponse { issue_id: string; issue_label: string; issues: IssueInfo[]; rows: IssueRow[] }
export interface CompassResponse { points: CompassPoint[]; rubric_md: string; building?: number }
export interface ManualInput {
  input_type: "in_party_fav" | "party_fav_gap" | "top_issue_trust_gap" | "party_id_gap" | "generic_ballot" | "approval";
  candidate_id?: string | null; value?: number | null; favorable?: number | null; unfavorable?: number | null; no_opinion?: number | null;
  approve?: number | null; disapprove?: number | null; as_of_date: string; source_url: string;
}
export type View = "forecast" | "candidates" | "issues" | "compass" | "methodology";
export interface SourceSetting {
  id: string; label: string; status: Status; enabled: boolean; can_toggle: boolean; refresh_min?: number | null;
  provides: string; feeds: string; method: string; why: string; cost: string; url?: string | null;
  last_success?: string | null; note?: string | null;
}
export interface SettingsOut {
  app_name: string; cycle_year: number; version: string; data_dir: string; read_only: boolean; overview_md: string;
  sources: SourceSetting[]; keys: Record<string, boolean>;
}
/** One row of the pull history: a refresh ("pull") or a forecast recalculated without fetching ("recalc"). */
export interface Pull {
  job_id?: string | null; started_at: string; finished_at?: string | null; duration_s?: number | null;
  ok: string[]; failed: string[]; errors: Record<string, string>; forecast: boolean;
  leader?: string | null; leader_range?: Range | null; party_D?: number | null;
  moves: { name: string; delta: number }[]; kind: "pull" | "recalc";
}
export interface SourceReliability {
  id: string; label: string; attempts: number; ok: number; failed: number;
  success_rate?: number | null; last_failure?: string | null; last_error?: string | null;
}
