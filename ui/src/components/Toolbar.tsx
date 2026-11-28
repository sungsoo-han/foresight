import { api } from "../api";
import type { RefreshProgress } from "../types";
import { IconLock, IconRefresh } from "./Icons";
import { RefreshBar } from "./RefreshBar";

interface Props {
  updatedLabel: string; refreshing: boolean; onRefresh: (force: boolean) => void; appName: string; cycleYear?: number;
  job: RefreshProgress | null; hideProgress?: boolean; healthLoaded?: boolean;
  passwordRequired?: boolean; canEmergency?: boolean; onEmergency?: () => void;
}

export function Toolbar({ updatedLabel, refreshing, onRefresh, appName, cycleYear, job, hideProgress, healthLoaded, passwordRequired, canEmergency, onEmergency }: Props) {
  const lockedButton = Boolean(canEmergency && onEmergency);
  const showRefreshButton = lockedButton || !passwordRequired;
  return (
    <header className="toolbar" data-tauri-drag-region>
      <div className="toolbar-title" data-tauri-drag-region>{appName}{cycleYear && <span className="toolbar-cycle"> {cycleYear}</span>}</div>
      <div className="toolbar-spacer" data-tauri-drag-region />
      {/* keyed so the label cross-fades when a refresh starts or ends, not on every "x min ago" tick */}
      <div className="toolbar-updated sans" aria-live="polite"><span key={refreshing ? "r" : "u"} className="fade-in">{updatedLabel}</span></div>
      {showRefreshButton && (
        <button
          className={`btn toolbar-refresh${refreshing ? " is-busy" : ""}`}
          onClick={(e) => (lockedButton ? onEmergency?.() : onRefresh(e.altKey))}
          disabled={refreshing || (!lockedButton && !healthLoaded)}
          aria-busy={refreshing}
          title={lockedButton ? "Manual refresh (password required)" : "Refresh sources that are due (hold Option while clicking to refresh all sources)"}
          aria-label={lockedButton ? "Refresh (password required)" : "Refresh"}
        >
          {refreshing ? <IconRefresh spinning /> : lockedButton ? <IconLock /> : <IconRefresh />}
          <span>{refreshing ? "Refreshing…" : "Refresh"}</span>
        </button>
      )}
      {/* ⌘R is the Mac app's menu shortcut; in a browser it reloads the page, so the hint is not shown there */}
      {api.inTauri() && showRefreshButton && <span className="kbd sans" aria-hidden>⌘R</span>}
      <RefreshBar job={job} hidden={hideProgress} />
    </header>
  );
}
