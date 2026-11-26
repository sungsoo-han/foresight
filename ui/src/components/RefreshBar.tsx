import { useEffect, useState } from "react";
import type { RefreshProgress } from "../types";
import { jobProgress } from "../motion";

/** Slim progress line on the toolbar's bottom edge while a refresh runs: its length is the share of sources that
 *  have finished, a faint runner shows it is still working, and it completes and fades when the job is done. */
export function RefreshBar({ job, hidden }: { job: RefreshProgress | null; hidden?: boolean }) {
  const running = !!job && !job.done && !hidden;
  const [phase, setPhase] = useState<"idle" | "run" | "finish">("idle");
  useEffect(() => {
    if (running) setPhase("run");
    else setPhase((p) => (p === "run" ? "finish" : p));
  }, [running]);
  useEffect(() => {
    if (phase !== "finish") return;
    const t = setTimeout(() => setPhase("idle"), 900);
    return () => clearTimeout(t);
  }, [phase]);
  const p = jobProgress(job);
  const frac = phase === "finish" ? 1 : phase === "run" ? Math.max(0.04, p.frac) : 0;
  return (
    <div className={`refreshbar is-${phase}`} role="progressbar" aria-label="Refresh progress" aria-hidden={phase === "idle"}
      aria-valuemin={0} aria-valuemax={p.total || 1} aria-valuenow={phase === "finish" ? p.total || 1 : p.finished}
      aria-valuetext={p.total ? `${p.finished} of ${p.total} sources` : "Starting"}>
      <span className="refreshbar-fill" style={{ transform: `scaleX(${frac})` }} />
      <span className="refreshbar-runner" />
    </div>
  );
}
