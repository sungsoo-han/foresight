import { useEffect, useState } from "react";
import type { RefreshProgress } from "../types";
import { jobProgress } from "../motion";

/** The loading screen for a refresh you start (button, ⌘R, retry): one progress bar per source being pulled, then the
 *  forecast run, then the profiles and portraits that fill in behind it. A running source's bar moves with the time it
 *  usually takes (from past pulls) and holds short of the end until it really finishes. */

type Row = { id: string; label: string; state: string; frac: number; note: string; indeterminate?: boolean };

const ORDER = ["kalshi", "polymarket", "market_depth", "wiki_polls", "approval", "fred", "fec", "status", "ddhq", "pageviews", "wiki_bios", "voteview", "bills", "gdelt"];

function secs(iso?: string, now = Date.now()) {
  return iso ? Math.max(0, (now - Date.parse(iso)) / 1000) : 0;
}

function sourceRow(job: RefreshProgress, id: string, now: number): Row {
  const state = job.sources[id];
  const label = job.labels?.[id] ?? id;
  const expected = job.expected_s?.[id] ?? 8;
  if (state === "ok") return { id, label, state, frac: 1, note: "Done" };
  if (state === "stale") return { id, label, state, frac: 1, note: "Unchanged since last check" };
  if (state === "failed") return { id, label, state, frac: 1, note: "Did not finish, using last saved data" };
  if (state === "skipped") return { id, label, state, frac: 1, note: "Already up to date" };
  if (state === "running") {
    const t = secs(job.began?.[id], now);
    // eases towards 92% over roughly the usual duration, then creeps; never reaches the end on its own
    const frac = Math.min(0.92, 1 - Math.exp(-1.6 * t / expected));
    return { id, label, state, frac: Math.max(0.05, frac), note: job.expected_s?.[id] != null && t > expected * 2.5 ? `Slower than usual (${Math.round(t)} s)` : "Updating…" };
  }
  return { id, label, state: "pending", frac: 0, note: "Waiting" };
}

export function RefreshScreen({ job, open, onHide }: { job: RefreshProgress | null; open: boolean; onHide: () => void }) {
  const [now, setNow] = useState(Date.now());
  const running = !!job && !job.done;
  useEffect(() => {
    if (!open || !running) return;
    const t = setInterval(() => setNow(Date.now()), 200);
    return () => clearInterval(t);
  }, [open, running]);
  // Close a moment after everything's in, so the full bars register.
  useEffect(() => {
    if (!open || !job?.done) return;
    const t = setTimeout(onHide, 1100);
    return () => clearTimeout(t);
  }, [open, job?.done, onHide]);
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onHide(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [open, onHide]);
  if (!open || !job) return null;

  const ids = Object.keys(job.sources).sort((a, b) => (ORDER.indexOf(a) + 99) % 99 - (ORDER.indexOf(b) + 99) % 99);
  const active = ids.filter((id) => job.sources[id] !== "skipped").map((id) => sourceRow(job, id, now));
  const upToDate = ids.filter((id) => job.sources[id] === "skipped").map((id) => job.labels?.[id] ?? id);
  const model: Row = {
    id: "model", label: "Forecast · 1,000 simulated elections", state: job.model ?? "pending",
    frac: job.model === "ok" || job.model === "skipped" ? 1 : job.model === "running" ? 0.6 : 0,
    note: job.model === "ok" ? "Done" : job.model === "skipped" ? "No new data, unchanged" : job.model === "running" ? "Running simulations…" : "Waiting on markets, polls, and economy",
    indeterminate: job.model === "running",
  };
  const bg: Row[] = Object.entries(job.background ?? {}).filter(([, [, total]]) => total > 0).map(([k, [done, total]]) => ({
    id: k, label: k === "profiles" ? "Candidate profiles" : "Portraits", state: done >= total ? "ok" : "running",
    frac: done / total, note: `${done} of ${total}${done >= total ? "" : " · finishing in the background"}`,
  }));
  const p = jobProgress(job);
  const overall = job.done ? 1 : Math.min(0.98, (active.reduce((s, r) => s + r.frac, 0) + model.frac) / (active.length + 1 || 1));
  const failed = p.failed.length;

  return (
    <div className="rs-backdrop" role="dialog" aria-modal="false" aria-label="Refreshing">
      <div className="rs-card">
        <div className="rs-head">
          <div>
            <div className="kicker">{job.done ? "Refreshed" : "Refreshing"}</div>
            <h2 className="headline rs-title">{job.done ? "All caught up." : "Updating the forecast."}
              <span className="tail">{job.done ? (failed ? `${failed} ${failed === 1 ? "source" : "sources"} kept earlier saved data.` : "The board is up to date.")
                : "Checking each source carefully, a few seconds apart."}</span></h2>
          </div>
          <button className="btn rs-hide" onClick={onHide}>{job.done ? "Close" : "Hide"}</button>
        </div>
        <div className="rs-overall" role="progressbar" aria-label="Overall progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(overall * 100)}>
          <span style={{ transform: `scaleX(${overall})` }} />
        </div>
        <div className="rs-pct num sans small muted">{Math.round(overall * 100)}%</div>

        <ul className="rs-list">
          {active.map((r) => <Bar key={r.id} r={r} />)}
          <li className="rs-sep" aria-hidden />
          <Bar r={model} />
          {bg.map((r) => <Bar key={r.id} r={r} />)}
        </ul>
        {upToDate.length > 0 && <p className="rs-foot sans small muted">Already up to date: {upToDate.join(", ")}.</p>}
      </div>
    </div>
  );
}

function Bar({ r }: { r: Row }) {
  return (
    <li className={`rs-row is-${r.state}`}>
      <span className="rs-label sans">{r.label}</span>
      <span className="rs-note sans small">{r.note}</span>
      <span className={`rs-bar${r.indeterminate || r.state === "running" ? " is-live" : ""}`} role="progressbar" aria-label={r.label}
        aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(r.frac * 100)}>
        <span className="rs-fill" style={{ transform: `scaleX(${r.frac})` }} />
      </span>
    </li>
  );
}
