import { useEffect, useState } from "react";
import type { BoardRow, Forecast, JobState, RefreshProgress, SourceStatus, WeightBar } from "../types";
import { longDate, PARTY_ORDER, partyGroupLabel, pct, points, rangeTxt, share, shortDate } from "../format";
import { RangeBar } from "../components/RangeBar";
import { PartyBar } from "../components/PartyBar";
import { Sparkline } from "../components/Sparkline";
import { IconDownload, IconWarn } from "../components/Icons";
import { PullHistory } from "../components/PullHistory";
import { SourceLink } from "../components/SourceLink";
import { Bone, BoneLines, Skeleton } from "../components/Skeleton";
import { Flash, jobProgress, reducedMotion, useFlip } from "../motion";
import { api, READ_ONLY } from "../api";

interface Props {
  forecast: Forecast | null; job: RefreshProgress | null; onOpen: (id: string) => void; onRetry: (ids: string[]) => void;
  /** Changes when the forecast changes or a refresh job ends; the pull history re-reads on it. */
  dataVersion?: string;
}

const SCALE = 0.4;   // shared 0–40% scale (spec 10.3); widened automatically if anyone's range goes past it
const DISAGREE_TIP = "The forecast and the betting markets are more than 8 points apart here. Markets can make up at most 20% of the model; polls, party favorability, and the economy carry the rest, so the two can disagree.";
const VENUE_TIP = "Kalshi and Polymarket are more than 5 points apart on this candidate, so the market price is less certain.";
const HANDOFF_MS = 950;   // how long the first-launch screen takes to finish and leave before the board arrives

export function ForecastScreen({ forecast, job, onOpen, onRetry, dataVersion }: Props) {
  const [byParty, setByParty] = useState(false);
  const seed = forecast ? forecast.is_seed : null;

  // First launch: when the real forecast replaces the empty one, let the progress screen complete and leave, then
  // bring the board in piece by piece. (State is derived while rendering so the board never flashes in between.)
  const [prevSeed, setPrevSeed] = useState(seed);
  const [handoff, setHandoff] = useState(false);
  const [reveal, setReveal] = useState(seed !== false);     // the board's first appearance on this screen cascades in
  if (seed !== prevSeed) {
    setPrevSeed(seed);
    if (prevSeed === true && seed === false && !reducedMotion()) setHandoff(true);
  }
  useEffect(() => {
    if (!handoff) return;
    const t = setTimeout(() => setHandoff(false), HANDOFF_MS);
    return () => clearTimeout(t);
  }, [handoff]);
  const boardShown = seed === false && !handoff;
  useEffect(() => {
    if (!boardShown || !reveal) return;
    const t = setTimeout(() => setReveal(false), 1400);
    return () => clearTimeout(t);
  }, [boardShown, reveal]);

  const boardRef = useFlip(`${byParty ? "p" : "r"}:${forecast?.board.map((b) => b.id).join(",") ?? ""}`);

  if (!forecast) return <ForecastSkeleton />;
  if (forecast.is_seed || handoff) return <FirstNumbers job={job} onRetry={onRetry} complete={handoff} />;
  const max = Math.max(SCALE, ...forecast.board.map((b) => b.p_pres.hi + 0.02));
  const ref = forecast.reference_date ? shortDate(forecast.reference_date) : "30 days ago";
  const stale = staleNote(forecast.sources);
  const shortName = (name: string) => forecast.board.find((b) => b.name === name)?.short ?? name;
  return (
    <div className={`page forecast${reveal ? " reveal" : ""}`}>
      <div className="forecast-main">
        <div className="forecast-top">
          <div className="kicker">
            {forecast.cycle_phase === "post_election"
              ? `${forecast.cycle_year} presidential election · post-election transition`
              : `Who wins the White House in ${forecast.cycle_year} · as of ${longDate(forecast.as_of_date)}`}
          </div>
          <ReportButton disabled={forecast.is_seed} />
        </div>
        {forecast.cycle_phase === "post_election" && (
          <div className="cycle-transition sans" role="status">
            <strong>
              {forecast.cycle_winner
                ? `${forecast.cycle_winner} won the ${forecast.cycle_year} presidential election.`
                : `The ${forecast.cycle_year} presidential election has concluded.`}
            </strong>{" "}
            <span>
              ForeSight will automatically roll over to the {forecast.next_cycle_year ?? forecast.cycle_year + 4} race
              {forecast.inauguration_day ? ` after Inauguration Day (${longDate(forecast.inauguration_day)})` : " after Inauguration Day"}.
            </span>
          </div>
        )}
        {/* keyed so a new headline after a refresh fades in rather than snapping */}
        <h1 key={forecast.headline_lead + forecast.headline_tail} className="headline forecast-headline fade-in">{forecast.headline_lead} <span className="tail">{forecast.headline_tail}</span></h1>
        <PartyBar party={forecast.party} />
        {stale && <p className="stale-note sans small"><IconWarn /> {stale}</p>}
        <div className="board-tools" role="group" aria-label="Board view">
          <button className="pill" aria-pressed={!byParty} onClick={() => setByParty(false)}>Ranked</button>
          <button className="pill" aria-pressed={byParty} onClick={() => setByParty(true)}>By party</button>
        </div>
        <div className="board" aria-label="Top 10 candidates" ref={boardRef}>
          <div className="board-row board-head" aria-hidden="true">
            <span>#</span><span>Candidate</span>
            <span>Chance to win (likely range)</span>
            <span className="r">Kalshi</span><span className="r">Polymarket</span>
            <span className="r">Primary poll</span><span className="r">Since {ref}</span>
          </div>
          {forecast.board.length === 0 && <p className="board-empty muted">No candidates on the board yet. Refresh to pull the first numbers.</p>}
          {!byParty && forecast.board.map((r) => <Row key={r.id} r={r} max={max} onOpen={onOpen} />)}
          {byParty && PARTY_ORDER.map((p) => {
            const rows = forecast.board.filter((r) => r.party === p);
            if (!rows.length) return null;
            const oddsText = p === "D" ? `party wins ${pct(forecast.party.D.median)}`
              : p === "R" ? `party wins ${pct(forecast.party.R.median)}`
              : `independent / third party wins ${pct(forecast.party.third_party)}`;
            return (
              <div key={p} role="group" aria-label={partyGroupLabel(p)} className={`board-group party-${p}`}>
                <div className="board-group-head" aria-hidden="true">
                  <span className="party-dot" aria-hidden />
                  <span>{partyGroupLabel(p)}</span>
                  <span className="muted sans small">{oddsText}</span>
                </div>
                {rows.map((r) => <Row key={r.id} r={r} max={max} onOpen={onOpen} />)}
              </div>
            );
          })}
          <div className="board-row board-else">
            <span /><span className="cand-name">Someone else</span>
            <span className="num">about <Flash>{pct(forecast.someone_else.median)}</Flash> <span className="muted small sans">({rangeTxt(forecast.someone_else)})</span></span>
          </div>
        </div>
        <p className="footnote">
          Each bar shows the middle 80% of 1,000 simulated elections, with a dot at the middle estimate. Kalshi and Polymarket
          prices are shown for comparison and do not feed the forecast. Primary poll is each candidate's average in their own
          party's polls on Wikipedia, giving more weight to newer and higher-rated pollsters. The board shows the top 10 and
          updates on every refresh. <SourceLink href={`https://www.realclearpolling.com/latest-polls/${forecast.cycle_year}`} title="RealClearPolling">Compare on RealClearPolling</SourceLink>.
        </p>
      </div>
      <aside className="forecast-side">
        <section className="panel side-panel" aria-labelledby="moved-h">
          <h2 id="moved-h" className="side-title">What moved</h2>
          {forecast.moves.length === 0 && <p className="muted small">{forecast.move_note}</p>}
          {forecast.moves.map((m) => (
            <button key={m.id} className="move" onClick={() => onOpen(m.id)}>
              <span className="move-head"><span>{m.name}</span>
                <span className={`num ${m.delta >= 0 ? "up" : "down"}`}>{m.delta >= 0 ? "▲ +" : "▼ −"}{points(m.delta)} pts</span></span>
              <span className="move-why">{m.text}</span>
            </button>
          ))}
          {forecast.moves.length > 0 && <p className="muted small">{forecast.move_note}</p>}
        </section>
        <PullHistory version={dataVersion ?? forecast.created_at} shortName={shortName} />
        <section className="panel side-panel" aria-labelledby="weights-h">
          <h2 id="weights-h" className="side-title">Current weights</h2>
          <div className="label">Who wins each nomination</div>
          <Weights bars={forecast.weights_nomination} />
          <div className="label" style={{ marginTop: 12 }}>Which party wins</div>
          <Weights bars={forecast.weights_general} />
          <p className="muted small">Betting markets never exceed {Math.round(forecast.market_cap * 100)}%. Polls and actual results take over once voting starts.
            When a signal has no data yet, its share is split across the rest.</p>
        </section>
      </aside>
    </div>
  );
}

function Row({ r, max, onOpen }: { r: BoardRow; max: number; onOpen: (id: string) => void }) {
  const since = r.since;
  return (
    <button className={`board-row board-body party-${r.party}`} data-flip={r.id} onClick={() => onOpen(r.id)}
      aria-label={`Rank ${r.rank}, ${r.name}, ${r.party_name}: likely ${pct(r.p_pres.lo)} to ${pct(r.p_pres.hi)}; Kalshi ${pct(r.kalshi)}, Polymarket ${pct(r.polymarket)}.${r.flags.includes("model_market_disagree") ? ` ${DISAGREE_TIP}` : ""} Open profile.`}>
      <span className="muted num">{r.rank}</span>
      <span className="cand">
        <span className="cand-name">{r.name}
          {r.flags.includes("provisional") && <span className="tag" title="Newly priced in the betting markets and added automatically">New</span>}
        </span>
        <span className="cand-sub"><span className={`party-dot party-${r.party}`} aria-hidden />{r.party_name} · {r.role}</span>
        {r.flags.includes("model_market_disagree") && (
          <span className="cand-note has-tip" data-tip={DISAGREE_TIP}>Model and markets disagree <span className="tip-i" aria-hidden>?</span></span>
        )}
      </span>
      <span className="chance">
        <RangeBar r={r.p_pres} party={r.party} max={max} />
        {r.trend.length > 1 && <Sparkline values={r.trend} width={72} height={16} label="30-day trend" />}
      </span>
      <span className="r num"><Flash>{pct(r.kalshi)}</Flash>{r.flags.includes("venue_gap") && <span className="has-tip" data-tip={VENUE_TIP}> <IconWarn /></span>}</span>
      <span className="r num"><Flash>{pct(r.polymarket)}</Flash></span>
      <span className="r num" title={r.poll_n ? `${r.poll_n} recent ${r.poll_n === 1 ? "poll" : "polls"}` : "Not enough recent polls yet"}><Flash>{share(r.poll_avg)}</Flash></span>
      <span className={`r num ${since == null ? "muted" : since >= 0 ? "up" : "down"}`}>
        <Flash>{since == null ? "n/a" : `${since >= 0 ? "▲ +" : "▼ −"}${points(since)}`}</Flash>
      </span>
    </button>
  );
}

function Weights({ bars }: { bars: WeightBar[] }) {
  return (
    <div className="weights">
      {bars.map((b) => (
        <div key={b.key} className="weight">
          <div className="weight-head"><span>{b.label}</span><Flash className="num">{`${Math.round(b.weight * 100)}%`}</Flash></div>
          <div className="weight-track"><span style={{ width: `${b.weight * 100}%` }} /></div>
        </div>
      ))}
    </div>
  );
}

function staleNote(sources: SourceStatus[]): string | null {
  // Only when the latest fetch failed (we are showing older numbers), not for other amber reasons.
  const bad = sources.filter((s) => s.enabled && s.last_error && ["markets", "polls"].includes(s.group) && s.last_success);
  if (!bad.length) return null;
  return bad.map((s) => `${s.label}: showing saved data from ${new Date(s.last_success!).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}`).join(" · ");
}

/** The board's outline while the first read of the forecast is on its way. */
function ForecastSkeleton() {
  return (
    <div className="page forecast">
      <Skeleton className="forecast-main" label="Loading the forecast">
        <Bone w={300} h={12} />
        <span className="bone-lines" style={{ gap: 14, marginTop: 8 }}><Bone w="72%" h={38} /><Bone w="58%" h={38} /></span>
        <Bone h={10} style={{ marginTop: 20, borderRadius: 999 }} />
        <span className="skel-rows" style={{ marginTop: 28 }}>
          {Array.from({ length: 7 }, (_, i) => (
            <span key={i} className="skel-row">
              <Bone w={14} h={14} />
              <span className="bone-lines" style={{ gap: 8, flex: 1 }}><Bone w={`${38 - (i % 3) * 6}%`} h={16} /><Bone w="30%" h={10} /></span>
              <Bone w={200} h={6} style={{ borderRadius: 999 }} />
              <Bone w={44} h={14} /><Bone w={44} h={14} /><Bone w={44} h={14} />
            </span>
          ))}
        </span>
      </Skeleton>
      {/* the side panels' outline too, so the board doesn't shift sideways on a wide window when the data lands */}
      <aside className="forecast-side skeleton" aria-hidden="true">
        {[150, 300, 260].map((h, i) => (
          <span key={i} className="panel side-panel"><Bone w="55%" h={18} /><BoneLines n={3} h={10} /><span style={{ height: h - 110 }} /></span>
        ))}
      </aside>
    </div>
  );
}

const LABELS: Record<string, string> = {
  kalshi: "Kalshi", polymarket: "Polymarket", wiki_polls: "Wikipedia polls", approval: "Approval polls", fred: "Economy",
  fec: "FEC filings", status: "Running status", wiki_bios: "Bios and photos", voteview: "Voting records", gdelt: "News buzz", ddhq: "Decision Desk HQ",
  market_depth: "Market depth", pageviews: "Wikipedia pageviews", bills: "Bills",
};
const WHAT: Record<string, string> = {
  kalshi: "Betting market prices", polymarket: "Betting market prices", wiki_polls: "Primary and general-election polls",
  approval: "Presidential job approval", fred: "GDP growth and personal income", fec: "Campaign fundraising", status: "Who is running and who declined",
  wiki_bios: "Biographies and portraits", voteview: "Congressional voting records", gdelt: "News coverage", ddhq: "Polling averages",
  market_depth: "Order books and price history", pageviews: "How often people look candidates up",
  bills: "Bills sponsored and cosponsored in Congress",
};
const STATE_TEXT: Record<JobState, string> = { pending: "waiting", running: "loading", ok: "done", stale: "done", failed: "no reply", skipped: "" };

function listNames(names: string[]): string {
  if (names.length <= 2) return names.join(" and ");
  return `${names.slice(0, 2).join(", ")} and ${names.length - 2} more`;
}

/** First launch with an empty database (spec 10.7): every source checks in, an overall bar fills, then the board. */
function FirstNumbers({ job, onRetry, complete }: { job: RefreshProgress | null; onRetry: (ids: string[]) => void; complete: boolean }) {
  const entries = Object.entries(job?.sources ?? {}).filter(([, v]) => v !== "skipped");
  const p = jobProgress(job);
  // The job ended and the model has run, but the board hasn't appeared: give it a moment before calling it stuck.
  const waiting = !!job?.done && !!job.forecast_ready && !complete;
  const [gaveUp, setGaveUp] = useState(false);
  useEffect(() => {
    if (!waiting) { setGaveUp(false); return; }
    const t = setTimeout(() => setGaveUp(true), 4000);
    return () => clearTimeout(t);
  }, [waiting]);
  const stopped = !complete && !!job?.done && (!job.forecast_ready || gaveUp);
  // Website: the server pulls the numbers on its own schedule; this page only waits and re-checks (App polls).
  const passive = READ_ONLY && !job && !complete;
  const reading = p.running.map((k) => LABELS[k] ?? k);
  const status = complete ? "The forecast is ready."
    : passive ? "Waiting for the first update. This page checks again every few seconds."
    : stopped ? (p.failed.length ? `${p.failed.length === 1 ? "One source" : `${p.failed.length} sources`} didn’t reply, so the forecast couldn’t run yet.` : "The sources finished, but the forecast isn’t ready yet.")
    : entries.length === 0 ? "Starting up…"
    : reading.length ? `Reading ${listNames(reading)}…`
    : p.finished >= p.total ? "Running the forecast…" : "Preparing the sources…";
  const arrived = p.finished - p.failed.length;
  const frac = complete ? 1 : stopped ? (p.total ? arrived / p.total : 0) : Math.max(entries.length ? 0.03 : 0, Math.min(p.frac, 0.97));
  return (
    <div className={`page first${complete ? " is-complete" : ""}${stopped ? " is-stopped" : ""}`}>
      <div className="kicker">Who wins the next presidential election</div>
      {stopped
        ? <h1 className="headline forecast-headline">The first numbers aren’t in yet. <span className="tail">Check your internet connection and try again.</span></h1>
        : <h1 className="headline forecast-headline">Getting the first numbers<span className="dots" aria-hidden><i>.</i><i>.</i><i>.</i></span><span className="sr-only">…</span> <span className="tail">{passive ? "they will appear here as soon as they arrive." : "this takes about a minute the first time."}</span></h1>}
      <div className="first-progress">
        <div className={`meter${stopped || complete ? "" : " is-running"}`} role="progressbar" aria-label="Sources finished"
          aria-valuemin={0} aria-valuemax={p.total || 1} aria-valuenow={complete ? p.total || 1 : p.finished}
          aria-valuetext={p.total ? `${p.finished} of ${p.total} sources` : "Starting"}>
          <span className="meter-fill" style={{ transform: `scaleX(${frac})` }} />
          <span className="meter-runner" />
        </div>
        <div className="first-status sans small">
          {/* the live region itself stays mounted; only the text inside it is swapped, so screen readers hear each change */}
          <span aria-live="polite"><span key={status} className="fade-in">{status}</span></span>
          {p.total > 0 && <span className="num muted">{stopped ? `${arrived} of ${p.total} arrived` : `${p.finished} of ${p.total}`}</span>}
        </div>
      </div>
      <ul className="first-list">
        {entries.map(([k, v], i) => (
          <li key={k} className={`first-row st-${v}`} style={{ animationDelay: `${Math.min(i, 12) * 45}ms` }} title={v === "failed" ? job?.errors[k] : undefined}>
            <StateGlyph state={v} />
            <span className="first-text">
              <span className="first-name">{LABELS[k] ?? k}</span>
              <span className="first-what sans">{WHAT[k] ?? ""}</span>
            </span>
            <span key={v} className="first-state sans fade-in">{STATE_TEXT[v]}</span>
          </li>
        ))}
      </ul>
      {stopped && (
        <p className="first-retry fade-in">
          <button className="btn" onClick={() => onRetry(p.failed)}>{p.failed.length ? `Retry the ${p.failed.length} that didn’t reply` : "Try again"}</button>
          <span className="muted sans small">Nothing is lost. Whatever arrived is already saved.</span>
        </p>
      )}
    </div>
  );
}

/** A source's state as a small mark: an empty ring while waiting, a turning arc while reading, a tick that draws
 *  itself when done, and a quiet amber dash if it didn't answer. */
function StateGlyph({ state }: { state: JobState }) {
  return (
    <svg className={`glyph glyph-${state}`} width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden>
      <circle className="glyph-ring" cx="9" cy="9" r="7.25" />
      {state === "running" && <path className="glyph-arc" d="M9 1.75a7.25 7.25 0 0 1 7.25 7.25" />}
      {(state === "ok" || state === "stale") && <path className="glyph-check" pathLength={1} d="M5.6 9.3 8 11.6l4.5-5" />}
      {state === "failed" && <path className="glyph-dash" d="M6.2 9h5.6" />}
    </svg>
  );
}

/** "Download report": a two-page PDF that answers who's likely to be the next president, from the current numbers. */
function ReportButton({ disabled }: { disabled?: boolean }) {
  const [state, setState] = useState<"idle" | "busy" | "done" | "error">("idle");
  const [msg, setMsg] = useState("");
  useEffect(() => {
    if (state !== "done" && state !== "error") return;
    const t = setTimeout(() => setState("idle"), state === "done" ? 4000 : 6000);
    return () => clearTimeout(t);
  }, [state]);
  const go = async () => {
    setState("busy");
    try {
      const name = await api.downloadReport();
      setMsg(api.inTauri() ? `Saved to Downloads: ${name}` : `Downloaded ${name}`);
      setState("done");
    } catch (e) {
      setMsg(String((e as Error).message ?? e));
      setState("error");
    }
  };
  return (
    <div className="report-btn-wrap">
      {(state === "done" || state === "error") && <span className={`report-msg sans small fade-in${state === "error" ? " is-error" : ""}`} role="status">{msg}</span>}
      <button className="btn report-btn" onClick={go} disabled={disabled || state === "busy"} aria-busy={state === "busy"}
        title="Save a two-page PDF summary with the top 10, each party's front-runner, and the data behind the forecast">
        <IconDownload />
        <span>{state === "busy" ? "Preparing…" : "Download report"}</span>
      </button>
    </div>
  );
}
