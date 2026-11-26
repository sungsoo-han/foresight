import { useEffect, useState } from "react";
import { api } from "../api";
import type { CompassResponse } from "../types";
import { partyColor } from "../format";
import { useApi } from "../useApi";
import { useSwapped } from "../motion";
import { Bone, BoneLines, LoadProblem, Skeleton } from "../components/Skeleton";
import { QuadrantChart } from "../components/QuadrantChart";
import { Dialog } from "../components/Dialog";
import { Markdown } from "../components/Markdown";

const signed = (v: number | null | undefined) => (v == null ? "n/a" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}`);

export function CompassScreen({ pick, onPick, onOpen, version }: { pick: string | null; onPick: (id: string) => void; onOpen: (id: string) => void; version?: string }) {
  const { data, error, reload } = useApi<CompassResponse>("compass", () => api.compass(), { version });
  const [onlyTop, setOnlyTop] = useState(true);
  const [rubric, setRubric] = useState(false);
  // While profiles are still being built, look again every 15 s so dots appear as they are placed.
  useEffect(() => {
    if (!data?.building) return;
    const t = window.setTimeout(reload, 15000);
    return () => window.clearTimeout(t);
  }, [data, reload]);
  useEffect(() => {
    if (data && pick && !data.points.find((p) => p.id === pick)?.in_top10) setOnlyTop(false);
  }, [data, pick]);
  // The chart's frame is drawn straight away; the dots arrive on it when the positions have loaded.
  const pts = (data?.points ?? []).filter((p) => !onlyTop || p.in_top10);
  const sel = data?.points.find((p) => p.id === pick) ?? pts[0] ?? null;
  const swapped = useSwapped(sel?.id ?? null);
  return (
    <div className="page">
      <div className="kicker">Compass</div>
      <h1 className="headline page-headline" style={{ fontSize: 40 }}>Where each candidate sits, <span className="tail">estimated from their public positions and votes.</span></h1>
      <dl className="compass-intro">
        <dt>Left ↔ Right</dt><dd>Economic policy. Left favors a larger role for government (higher taxes on top earners, broader public programs);
          right favors freer markets and lower taxes.</dd>
        <dt>Up ↕ Down</dt><dd>Personal freedom. Up (authoritarian) favors stronger government authority and order; down (libertarian) favors
          individual liberty and limits on state power.</dd>
        <dt>For reference</dt><dd>Each corner names well-known historical figures to show the outer edges of the map. Modern American
          candidates sit much closer to the center.</dd>
      </dl>
    <div className="compass">
      <div className="compass-chart">
        <QuadrantChart points={pts} selected={sel?.id ?? null} onSelect={onPick} />
        <div className="pill-row">
          <button className="pill" aria-pressed={onlyTop} onClick={() => setOnlyTop(true)}>Top 10</button>
          <button className="pill" aria-pressed={!onlyTop} onClick={() => setOnlyTop(false)}>Everyone tracked</button>
        </div>
      </div>
      <aside className="compass-side">
        <div className="label">Estimate</div>
        {error && <LoadProblem what="the positions" detail={error} onRetry={reload} />}
        {!data && !error && (
          <Skeleton label="Loading the positions">
            <span className="bone-lines" style={{ gap: 14 }}><Bone w={80} h={10} /><Bone w="70%" h={32} /><Bone w="40%" h={12} /><Bone h={86} style={{ borderRadius: 6 }} /><BoneLines n={4} /></span>
          </Skeleton>
        )}
        {data && pts.length === 0 && (
          <p className="muted">{data.building ? "Reading candidate positions from Wikipedia. Dots will appear here as each profile finishes."
            : "No candidates in this view have enough scored positions to place yet."}</p>
        )}
        {data && pts.length > 0 && !!data.building && <p className="muted small sans">Still placing {data.building} more…</p>}
        {sel && (
          <div key={sel.id} className={`compass-pick${swapped ? " swap-in" : ""}`}>
            <div className="label" style={{ color: partyColor(sel.party) }}>{sel.party === "D" ? "Democrat" : "Republican"}</div>
            <h2 className="profile-name" style={{ fontSize: 36 }}>{sel.name}</h2>
            <div className="muted">{sel.quadrant}</div>
            <div className="stats">
              <div className="stat"><span className="sans small muted">Economic (−10 to +10)</span><span className="stat-value num">{signed(sel.x)}</span></div>
              <div className="stat"><span className="sans small muted">Social (−10 to +10)</span><span className="stat-value num">{signed(sel.y)}</span></div>
            </div>
            <p className="compass-why">{sel.why}</p>
            <p className="muted small sans">Based on {sel.n_scored} scored issue{sel.n_scored === 1 ? "" : "s"}
              {sel.voteview_dim1 != null && <>, blended with their congressional voting record (Voteview score {sel.voteview_dim1.toFixed(2)}, from −1 liberal to +1 conservative)</>}.</p>
            <button className="btn" onClick={() => onOpen(sel.id)}>Open {sel.name.split(" ").slice(-1)[0]}'s profile</button>
          </div>
        )}
        <p className="footnote compass-foot">Each dot averages a candidate's issue scores using our published scoring guide, checked against
          congressional voting records where available. The soft ring shows uncertainty: a wider ring means fewer scored positions. All placements are estimates.{" "}
          <button className="linkbtn" onClick={() => setRubric(true)} disabled={!data}>How dots are placed</button></p>
      </aside>
      </div>
      <Dialog open={rubric} onClose={() => setRubric(false)} title="How dots are placed" wide>
        {data && <Markdown text={data.rubric_md.replace(/^# .*\n/, "")} />}
      </Dialog>
    </div>
  );
}
