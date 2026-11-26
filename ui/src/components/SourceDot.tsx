import type { JobState, SourceStatus } from "../types";
import { ago } from "../format";

const COLORS: Record<string, string> = { green: "var(--ok)", amber: "var(--warn)", red: "var(--rep)", off: "transparent" };

/** One data source in the sidebar. While a refresh runs, `job` is that source's state in the job: waiting sources dim,
 *  the ones being read pulse. */
export function SourceDot({ s, job }: { s: SourceStatus; job?: JobState }) {
  const title = [
    s.label,
    s.enabled ? `Last updated: ${s.last_success ? new Date(s.last_success).toLocaleString() : "never"}` : "Switched off",
    s.last_error ? `Last error: ${s.last_error}` : null,
    s.records != null ? `Records: ${s.records}` : null,
    s.note,
  ].filter(Boolean).join("\n");
  const live = job === "running" ? " is-running" : job === "pending" ? " is-pending" : "";
  return (
    <div className={`source-row${live}`} title={title} tabIndex={0} aria-label={job === "running" ? `${title}\nRefreshing now` : title}>
      <span className="dot" style={{ background: COLORS[s.status], boxShadow: s.status === "off" ? "inset 0 0 0 1.5px var(--ink-4)" : undefined }} aria-hidden />
      <span className="source-name">{s.label}</span>
      <span className="source-age">{job === "running" ? "now" : s.enabled ? (s.last_success ? ago(s.last_success) : "never") : "off"}</span>
    </div>
  );
}
