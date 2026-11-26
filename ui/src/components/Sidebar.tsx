import { api, READ_ONLY } from "../api";
import type { Notice, RefreshProgress, SourceStatus, View } from "../types";
import { IconCandidates, IconCompass, IconForecast, IconIssues, IconSettings } from "./Icons";
import { SourceDot } from "./SourceDot";

const NAV: { id: View; label: string; Icon: () => JSX.Element }[] = [
  { id: "forecast", label: "Forecast", Icon: IconForecast },
  { id: "candidates", label: "Candidates", Icon: IconCandidates },
  { id: "issues", label: "Issues", Icon: IconIssues },
  { id: "compass", label: "Compass", Icon: IconCompass },
  { id: "methodology", label: "Methodology", Icon: IconSettings },
];

interface Props {
  view: View; onView: (v: View) => void; sources: SourceStatus[]; notices: Notice[];
  onManual: () => void; onNotices: () => void; onRetry: (ids: string[]) => void; refreshing: boolean;
  job?: RefreshProgress | null; ready?: boolean;
}

export function Sidebar({ view, onView, sources, notices, onManual, onNotices, onRetry, refreshing, job, ready = true }: Props) {
  const failed = sources.filter((s) => s.enabled && s.last_error && s.id !== "manual");
  const actionable = notices.filter((n) => n.kind === "status_change" || n.kind === "new_name").length;
  return (
    <nav className="sidebar" aria-label="Sections">
      <div className="nav-list">
        {NAV.map(({ id, label, Icon }, i) => (
          <button key={id} className="nav" aria-current={view === id ? "page" : undefined} onClick={() => onView(id)}
            title={api.inTauri() ? `${label} (⌘${i + 1})` : undefined} aria-keyshortcuts={api.inTauri() ? `Meta+${i + 1}` : undefined}>
            <Icon /><span>{label}</span>
          </button>
        ))}
      </div>
      <div className="sources">
        <div className="label">Data sources</div>
        {ready && sources.length === 0 && <div className="muted sans small">No refresh yet</div>}
        {sources.map((s) => <SourceDot key={s.id} s={s} job={refreshing ? job?.sources[s.id] : undefined} />)}
        <div className="sources-actions">
          {!READ_ONLY && failed.length > 0 && (
            <button className="linkbtn sans small" disabled={refreshing} onClick={() => onRetry(failed.map((s) => s.id))}
              title={failed.map((s) => `${s.label}: ${s.last_error}`).join("\n")}>
              Retry {failed.length === 1 ? "the 1 source" : `the ${failed.length} sources`} that didn't finish
            </button>
          )}
          {!READ_ONLY && <button className="linkbtn sans small" onClick={onManual}>Manual data</button>}
          {notices.length > 0 && (
            <button className="linkbtn sans small" onClick={onNotices}>
              Notices ({notices.length}){actionable ? " ·" : ""}{actionable ? ` ${actionable} to review` : ""}
            </button>
          )}
        </div>
      </div>
    </nav>
  );
}
