import { api, READ_ONLY } from "../api";
import type { RefreshProgress } from "../types";
import { IconRefresh } from "./Icons";
import { RefreshBar } from "./RefreshBar";

interface Props {
  updatedLabel: string; refreshing: boolean; onRefresh: (force: boolean) => void; appName: string; cycleYear?: number;
  job: RefreshProgress | null; hideProgress?: boolean;
}

export function Toolbar({ updatedLabel, refreshing, onRefresh, appName, cycleYear, job, hideProgress }: Props) {
  return (
    <header className="toolbar" data-tauri-drag-region>
      <div className="toolbar-title" data-tauri-drag-region>{appName}{cycleYear && <span className="toolbar-cycle"> {cycleYear}</span>}</div>
      <div className="toolbar-spacer" data-tauri-drag-region />
      {/* keyed so the label cross-fades when a refresh starts or ends, not on every "x min ago" tick */}
      <div className="toolbar-updated sans" aria-live="polite"><span key={refreshing ? "r" : "u"} className="fade-in">{updatedLabel}</span></div>
      <button className={`btn toolbar-refresh${refreshing ? " is-busy" : ""}`} onClick={(e) => onRefresh(e.altKey)} aria-busy={refreshing}
        title={READ_ONLY ? "Check for newer numbers (the server updates on a schedule)" : "Refresh sources that are due (hold Option while clicking to refresh all sources)"}>
        <IconRefresh spinning={refreshing} />
        <span>{refreshing ? (READ_ONLY ? "Checking…" : "Refreshing…") : "Refresh"}</span>
      </button>
      {/* ⌘R is the Mac app's menu shortcut; in a browser it reloads the page, so the hint is not shown there */}
      {api.inTauri() && <span className="kbd sans" aria-hidden>⌘R</span>}
      <RefreshBar job={job} hidden={hideProgress} />
    </header>
  );
}
