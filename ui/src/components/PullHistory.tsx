import { useState } from "react";
import { api } from "../api";
import type { Pull } from "../types";
import { pct, points, rangeTxt } from "../format";
import { useApi } from "../useApi";
import { Bone, Skeleton } from "./Skeleton";

const VISIBLE = 6;

/** "Today 10:04 PM", "Yesterday 4:12 PM", "Nov 23, 4:12 PM". */
function when(iso: string): string {
  const d = new Date(iso);
  const time = d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(new Date()) - day(d)) / 86400000);
  if (diff === 0) return `Today ${time}`;
  if (diff === 1) return `Yesterday ${time}`;
  return `${d.toLocaleDateString(undefined, { month: "short", day: "numeric" })}, ${time}`;
}

const at = (p: Pull) => p.finished_at ?? p.started_at;

/** One line of the list: a data pull, or a run of forecast recalculations with no fetching in between (accepting
 *  notices, entering manual numbers), folded into a single quiet line so real pulls stay prominent. */
type Entry = { kind: "pull"; pull: Pull } | { kind: "recalc"; latest: Pull; count: number };

function entries(pulls: Pull[]): Entry[] {
  // Newest first by when each finished: that is the time shown, so the list always reads in order.
  const sorted = [...pulls].sort((a, b) => at(b).localeCompare(at(a)));
  const out: Entry[] = [];
  for (const p of sorted) {
    const last = out[out.length - 1];
    if (p.kind !== "recalc") out.push({ kind: "pull", pull: p });
    else if (last?.kind === "recalc") last.count += 1;
    else out.push({ kind: "recalc", latest: p, count: 1 });
  }
  return out;
}

/** A running tally of data pulls: when each one ran, how many sources delivered, and what the forecast said after it.
 *  Re-read whenever `version` changes (a new forecast, or any refresh job finishing). */
export function PullHistory({ version, shortName }: { version?: string; shortName: (name: string) => string }) {
  const { data, error, reload } = useApi<Pull[]>("pulls", () => api.pulls(30), { version });
  const [all, setAll] = useState(false);
  const list = data ? entries(data) : [];
  const rows = all ? list : list.slice(0, VISIBLE);
  return (
    <section className="panel side-panel pulls" aria-labelledby="pulls-h">
      <div className="side-title-row">
        <h2 id="pulls-h" className="side-title">Update history</h2>
        <span className="tag" title="Automatic read-only log of recent updates">Read-only</span>
      </div>
      {!data && !error && (
        <Skeleton label="Loading update history">
          {[0, 1, 2].map((i) => <span key={i} className="pull"><Bone w="70%" h={11} /><Bone w="90%" h={14} /></span>)}
        </Skeleton>
      )}
      {!data && error && <p className="muted small">Update history isn’t available right now. <button className="linkbtn" onClick={reload}>Try again</button></p>}
      {data && list.length === 0 && <p className="muted small">No updates yet. Each refresh will appear here.</p>}
      {rows.length > 0 && (
        <ol className="pull-list">
          {rows.map((e) => e.kind === "pull"
            ? <PullRow key={`p-${e.pull.job_id ?? ""}-${e.pull.started_at}`} p={e.pull} shortName={shortName} />
            : <RecalcRow key={`r-${e.latest.started_at}`} p={e.latest} count={e.count} shortName={shortName} />)}
        </ol>
      )}
      {list.length > VISIBLE && (
        <button className="linkbtn sans small pull-more" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show ${list.length - VISIBLE} more`}
        </button>
      )}
      <p className="muted small">Read-only log of refreshes from the last 24 hours. You can check each source's track record in Methodology.</p>
    </section>
  );
}

function PullRow({ p, shortName }: { p: Pull; shortName: (name: string) => string }) {
  const n = p.ok.length + p.failed.length;
  const move = p.moves[0];
  const errors = p.failed.map((f) => `${f}: ${p.errors[f] ?? "no answer"}`).join("\n");
  return (
    <li className="pull">
      <div className="pull-head sans">
        <time dateTime={at(p)}>{when(at(p))}</time>
        <span className="pull-kind">
          {n ? `${p.ok.length} of ${n} ${n === 1 ? "source" : "sources"} updated` : "Everything was up to date"}
          {p.duration_s != null && p.duration_s >= 1 ? ` · ${p.duration_s < 90 ? `${Math.round(p.duration_s)} s` : `${Math.round(p.duration_s / 60)} min`}` : ""}
        </span>
      </div>
      {p.leader && (
        <div className="pull-line">
          <span>{shortName(p.leader)} <span className="num">{rangeTxt(p.leader_range)}</span></span>
          {p.party_D != null && <span className="pull-party sans"><span className="party-dot party-D" aria-hidden />D {pct(p.party_D)}</span>}
          {move && Math.abs(move.delta) >= 0.0005 && (
            <span className={`pull-move sans num ${move.delta >= 0 ? "up" : "down"}`} title={p.moves.map((m) => `${m.name} ${m.delta >= 0 ? "+" : "−"}${points(m.delta)} pts`).join("\n")}>
              {move.delta >= 0 ? "▲ +" : "▼ −"}{points(move.delta)} {shortName(move.name)}
            </span>
          )}
        </div>
      )}
      {p.failed.length > 0 && <div className="pull-failed sans" title={errors}>No reply from {p.failed.join(", ")}</div>}
    </li>
  );
}

/** Recalculations between pulls, folded into one small muted entry: "Recalculated ×3", with the latest result. */
function RecalcRow({ p, count, shortName }: { p: Pull; count: number; shortName: (name: string) => string }) {
  return (
    <li className="pull pull-recalc sans" title="Recalculated from saved data without fetching new sources, such as after accepting a notice or entering manual numbers.">
      <div className="pull-head">
        <time dateTime={at(p)}>{when(at(p))}</time>
        <span className="pull-kind">Recalculated{count > 1 ? ` ×${count}` : ""}</span>
      </div>
      {p.leader && <div className="pull-recalc-line">{shortName(p.leader)} <span className="num">{rangeTxt(p.leader_range)}</span>{p.party_D != null && ` · D ${pct(p.party_D)}`}</div>}
    </li>
  );
}
