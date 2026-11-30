import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, EngineDown, READ_ONLY } from "./api";
import type { Forecast, RefreshProgress, View } from "./types";
import { Sidebar } from "./components/Sidebar";
import { Toolbar } from "./components/Toolbar";
import { ForecastScreen } from "./screens/Forecast";
import { CandidatesScreen } from "./screens/Candidates";
import { IssuesScreen } from "./screens/Issues";
import { CompassScreen } from "./screens/Compass";
import { SettingsScreen } from "./screens/Settings";
import { agoText } from "./format";
import { Dialog } from "./components/Dialog";
import { RefreshScreen } from "./components/RefreshScreen";
import { LaunchScreen } from "./components/LaunchScreen";
import { ManualData } from "./components/ManualData";
import { Notices } from "./components/Notices";

const VIEWS: View[] = ["forecast", "candidates", "issues", "compass", "methodology"];

function fromHash(): { view: View; arg: string | null } {
  const [, v, arg] = window.location.hash.replace(/^#/, "").split("/");
  const view = ((VIEWS as string[]).includes(v) ? v : "forecast") as View;
  return { view, arg: arg ? decodeURIComponent(arg) : null };
}

export default function App() {
  const initial = fromHash();
  const [view, setView] = useState<View>(initial.view);
  const [cand, setCand] = useState<string | null>(initial.view === "candidates" ? initial.arg : null);
  const [issue, setIssue] = useState<string>(initial.view === "issues" && initial.arg ? initial.arg : "immigration");
  const [pick, setPick] = useState<string | null>(initial.view === "compass" ? initial.arg : null);

  // Keep the URL hash in sync (deep links for the website; harmless in the Mac app).
  useEffect(() => {
    const arg = view === "candidates" ? cand : view === "issues" ? issue : view === "compass" ? pick : null;
    const h = `#/${view}${arg ? `/${encodeURIComponent(arg)}` : ""}`;
    if (window.location.hash !== h) window.history.replaceState(null, "", h);
  }, [view, cand, issue, pick]);
  useEffect(() => {
    const on = () => {
      const r = fromHash();
      setView(r.view);
      if (r.view === "candidates") setCand(r.arg);
      if (r.view === "issues" && r.arg) setIssue(r.arg);
      if (r.view === "compass") setPick(r.arg);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [engineDown, setEngineDown] = useState(false);
  const [job, setJob] = useState<RefreshProgress | null>(null);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const [showProgress, setShowProgress] = useState(false);
  const [launching, setLaunching] = useState(true);        // the launch screen, until the first forecast is on screen
  const endLaunch = useCallback(() => setLaunching(false), []);
  const hideProgress = useCallback(() => setShowProgress(false), []);
  const openProgress = useCallback(() => setShowProgress(true), []);
  const [, setTick] = useState(0);
  const refreshing = !!job && !job.done;
  const busy = useRef(false);
  const trackedJobRef = useRef<string | null>(null);
  const forecastAtRef = useRef<string | null | undefined>(undefined);
  forecastAtRef.current = forecast ? (forecast.is_seed ? null : forecast.created_at) : undefined;
  const [checking, setChecking] = useState(false);     // website: re-reading the server's latest numbers
  const [healthLoaded, setHealthLoaded] = useState(false);
  const [serverReadOnly, setServerReadOnly] = useState(false);
  const [canEmergency, setCanEmergency] = useState(false);
  const [schedulerEnabled, setSchedulerEnabled] = useState(false);
  const [scheduleMins, setScheduleMins] = useState(240);
  const [emergencyOpen, setEmergencyOpen] = useState(false);
  const [emergencyOnly, setEmergencyOnly] = useState<string[]>([]);

  const effectiveReadOnly = READ_ONLY || serverReadOnly;
  const passwordRequired = !healthLoaded || effectiveReadOnly || canEmergency;

  const [panel, setPanel] = useState<"manual" | "notices" | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      setForecast(await api.forecast());
      setEngineDown(false);
      setLoadError(null);
    } catch (e) {
      if (e instanceof EngineDown) setEngineDown(true);
      else setLoadError(String((e as Error).message ?? e));
    }
  }, []);

  const trackJob = useCallback(async (job_id: string) => {
    let shown = false;
    let misses = 0;
    for (;;) {
      let p: RefreshProgress;
      try {
        p = await api.refreshStatus(job_id);
        misses = 0;
      } catch (e) {
        // One slow or failed check isn't a reason to stop tracking; give up only after several in a row.
        if (++misses >= 8) throw e;
        await new Promise((r) => setTimeout(r, 1500));
        continue;
      }
      setJob(p);
      // Show the new board as soon as the model has run; photos and buzz keep loading behind it.
      if (p.forecast_ready && !shown) { shown = true; await load(); }
      if (p.done) { if (p.error) setRefreshError(p.error); break; }
      await new Promise((r) => setTimeout(r, 700));
    }
    await load();
  }, [load]);

  const attachJob = useCallback(async (job_id: string) => {
    if (busy.current || trackedJobRef.current === job_id) return;
    busy.current = true;
    trackedJobRef.current = job_id;
    setRefreshError(null);
    try {
      await trackJob(job_id);
    } catch {
      setJob((j) => (j ? { ...j, done: true } : j));
      load();
    } finally {
      busy.current = false;
      trackedJobRef.current = null;
    }
  }, [load, trackJob]);

  const checkHealth = useCallback(() => {
    api.health().then((h) => {
      setHealthLoaded(true);
      if (typeof h.read_only === "boolean") setServerReadOnly(h.read_only);
      if (typeof h.emergency_refresh === "boolean") setCanEmergency(h.emergency_refresh);
      if (typeof h.auto_refresh_minutes === "number" && h.auto_refresh_minutes > 0) setScheduleMins(h.auto_refresh_minutes);
      if (typeof h.scheduler_enabled === "boolean") setSchedulerEnabled(h.scheduler_enabled);
      if (h.active_job_id) {
        attachJob(h.active_job_id);
      } else if (
        h.latest_forecast_at
        && forecastAtRef.current !== undefined
        && h.latest_forecast_at !== forecastAtRef.current
      ) {
        load();
      }
    }).catch(() => {});
  }, [attachJob, load]);

  const openEmergency = useCallback((only: string[] = []) => {
    setEmergencyOnly(only);
    setEmergencyOpen(true);
  }, []);

  const refresh = useCallback(async (force = false, only: string[] = [], quiet = false) => {
    if (canEmergency) {
      if (!quiet) openEmergency(only);
      return;
    }
    if (passwordRequired) {                    // read-only / server-scheduled: re-read the server's latest numbers
      if (busy.current) return;
      busy.current = true;
      setChecking(true);
      // long enough to see that the button did something, even when the answer is instant
      try { await Promise.all([load(), new Promise((r) => setTimeout(r, 700))]); }
      finally { busy.current = false; setChecking(false); }
      return;
    }
    if (!quiet) setShowProgress(true);       // a refresh you asked for gets the full loading screen
    if (busy.current) return;
    busy.current = true;
    setRefreshError(null);
    setJob(null);                            // the screen shows this job's bars, never the last one's
    try {
      const { job_id } = await api.refresh(force, only);
      trackedJobRef.current = job_id;
      await trackJob(job_id);
    } catch (e) {
      if (e instanceof EngineDown) {
        // Only call the engine down if it really doesn't answer.
        const ok = await api.health().then(() => true).catch(() => false);
        if (ok) setRefreshError("Lost contact with the refresh, though it may still finish in the background.");
        else setEngineDown(true);
      } else setRefreshError(String((e as Error).message ?? e));
      setJob((j) => (j ? { ...j, done: true } : j));     // never leave a stale "running" list on screen
      load();
    } finally {
      busy.current = false;
      trackedJobRef.current = null;
    }
  }, [canEmergency, load, openEmergency, passwordRequired, trackJob]);

  const startEmergency = useCallback(async (password: string, force: boolean) => {
    const { job_id } = await api.emergencyRefresh(password, force, emergencyOnly);
    setEmergencyOpen(false);
    setEmergencyOnly([]);
    setShowProgress(true);
    if (busy.current) return;
    busy.current = true;
    trackedJobRef.current = job_id;
    setRefreshError(null);
    setJob(null);
    try {
      await trackJob(job_id);
    } catch (e) {
      setRefreshError(String((e as Error).message ?? e));
      setJob((j) => (j ? { ...j, done: true } : j));
      load();
    } finally {
      busy.current = false;
      trackedJobRef.current = null;
    }
  }, [emergencyOnly, load, trackJob]);

  useEffect(() => {
    load();
    checkHealth();
  }, [checkHealth, load]);

  // If the sidecar took longer than health's initial timeout on cold start, fetch health once forecast connects.
  useEffect(() => {
    if (forecast && !healthLoaded) checkHealth();
  }, [checkHealth, forecast, healthLoaded]);

  // Catch any startup catch-up job that begins moments after the initial health check.
  useEffect(() => {
    if (!schedulerEnabled) return;
    const t = window.setTimeout(() => { if (!busy.current) checkHealth(); }, 2000);
    return () => clearTimeout(t);
  }, [checkHealth, schedulerEnabled]);

  // First launch with an empty database: pull the first numbers automatically when no engine scheduler is active.
  useEffect(() => {
    if (healthLoaded && !schedulerEnabled && !passwordRequired && forecast?.is_seed && !busy.current && !job) refresh(false, [], true);
  }, [forecast?.is_seed, healthLoaded, job, passwordRequired, refresh, schedulerEnabled]);
  // Server/sidecar scheduler handles the initial pull when active or direct refresh is locked; poll health until numbers arrive.
  useEffect(() => {
    if ((!passwordRequired && !schedulerEnabled) || !forecast?.is_seed) return;
    const t = setInterval(checkHealth, 5 * 1000);
    return () => clearInterval(t);
  }, [checkHealth, forecast?.is_seed, passwordRequired, schedulerEnabled]);

  // If the engine looked down, keep checking quietly and recover on its own as soon as it answers.
  useEffect(() => {
    if (!engineDown) return;
    const t = setInterval(() => { api.health().then(() => { checkHealth(); load(); }).catch(() => {}); }, 4000);
    return () => clearInterval(t);
  }, [checkHealth, engineDown, load]);

  // Re-sync with the engine when returning to the window, waking from sleep, or reconnecting.
  useEffect(() => {
    let onlineTimer: number | undefined;
    const sync = () => {
      if (document.visibilityState === "hidden") return;
      checkHealth();
    };
    const onOnline = () => {
      checkHealth();
      if (onlineTimer !== undefined) window.clearTimeout(onlineTimer);
      onlineTimer = window.setTimeout(checkHealth, 3500);
    };
    window.addEventListener("focus", sync);
    document.addEventListener("visibilitychange", sync);
    window.addEventListener("online", onOnline);
    return () => {
      if (onlineTimer !== undefined) window.clearTimeout(onlineTimer);
      window.removeEventListener("focus", sync);
      document.removeEventListener("visibilitychange", sync);
      window.removeEventListener("online", onOnline);
    };
  }, [checkHealth]);

  // Keep UI in sync with the engine scheduler (or run a fallback UI timer if the engine has no scheduler);
  // relabel "Updated x ago" every 30 s.
  useEffect(() => {
    const pollMs = schedulerEnabled
      ? (api.inTauri() ? 30 * 1000 : 2 * 60 * 1000)
      : (passwordRequired ? 15 * 60 * 1000 : scheduleMins * 60 * 1000);
    const a = setInterval(() => {
      if (schedulerEnabled) checkHealth();
      else if (passwordRequired) load();
      else refresh(false, [], true);
    }, pollMs);
    const b = setInterval(() => setTick((t) => t + 1), 30 * 1000);
    return () => { clearInterval(a); clearInterval(b); };
  }, [checkHealth, load, passwordRequired, refresh, scheduleMins, schedulerEnabled]);

  // ⌘R comes from the Mac app's native menu (it emits "menu-refresh"). In a browser ⌘R stays the browser's own
  // reload: the page never takes over browser shortcuts.
  useEffect(() => {
    if (!api.inTauri()) return;
    let unlisten: (() => void) | undefined;
    let cancelled = false;
    import("@tauri-apps/api/event").then(({ listen }) =>
      listen<boolean>("menu-refresh", (ev) => {
        if (busy.current) { setShowProgress(true); return; }
        if (canEmergency) openEmergency([]);
        else if (!passwordRequired) refresh(!!ev.payload);
      }).then((u) => {
        if (cancelled) u(); else unlisten = u;   // StrictMode mounts twice: drop the stale listener
      }));
    return () => { cancelled = true; unlisten?.(); };
  }, [canEmergency, openEmergency, passwordRequired, refresh]);

  // ⌘1–⌘5 switch between the sidebar's sections, in the Mac app only (in a browser those keys switch tabs).
  useEffect(() => {
    if (!api.inTauri()) return;
    const onKey = (e: KeyboardEvent) => {
      if (!e.metaKey || e.altKey || e.shiftKey || e.ctrlKey) return;
      const v = VIEWS[Number(e.key) - 1];
      if (!v || document.querySelector("dialog[open]")) return;     // not while a dialog is in front
      e.preventDefault();
      if (v === "candidates") setCand(null);
      setView(v);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Each page (a section, or the candidates list vs a profile) starts at the top and fades in (styles/motion.css).
  const pageKey = view === "candidates" && cand ? "candidates/profile" : view;
  const contentRef = useRef<HTMLElement>(null);
  useLayoutEffect(() => { contentRef.current?.scrollTo(0, 0); }, [pageKey]);

  const openCandidate = useCallback((id: string | null) => { setCand(id); setView("candidates"); }, []);
  const openCompass = useCallback((id: string) => { setPick(id); setView("compass"); }, []);
  const openIssue = useCallback((i: string) => { setIssue(i); setView("issues"); }, []);

  if (!forecast && loadError && !launching) return <EngineDownScreen message={loadError} onRetry={() => { setLoadError(null); load(); }} />;
  if (engineDown && !forecast && !launching) return <EngineDownScreen onRetry={async () => { await api.restartEngine().catch(() => {}); setTimeout(load, 1500); }} />;

  const cadenceLabel = scheduleMins >= 60 && scheduleMins % 60 === 0 ? `${scheduleMins / 60} h` : `${scheduleMins} min`;
  const updatedLabel = refreshing ? "Updating markets, polls, and economy…"
    : checking ? "Checking for updates…"
    : forecast && !forecast.is_seed ? (passwordRequired ? `Updated ${agoText(forecast.created_at)} · auto-updates every ${cadenceLabel}` : `Updated ${agoText(forecast.created_at)}`)
    : !forecast ? ""
    : passwordRequired ? "Waiting for the first numbers" : "Not refreshed yet";
  // Screens that show the pull history re-read it when the forecast changes or any refresh job ends (a job that only
  // fetched photos or retried failed sources finishes without a new forecast).
  const dataVersion = `${forecast?.created_at ?? ""}|${job?.done ? (job.finished_at ?? job.job_id) : ""}`;

  const progressOpen = showProgress && !!forecast && !forecast.is_seed;

  return (
    <div className={`app ${api.inTauri() ? "tauri" : "web"}`}>
      <Toolbar updatedLabel={updatedLabel} refreshing={refreshing || checking} onRefresh={refresh} appName={forecast?.app_name ?? "ForeSight"} cycleYear={forecast?.cycle_year}
        job={job} hideProgress={!forecast || forecast.is_seed} healthLoaded={healthLoaded} passwordRequired={passwordRequired}
        canEmergency={canEmergency} onEmergency={() => openEmergency([])} progressOpen={progressOpen} onShowProgress={openProgress} />
      <div className="body">
        <Sidebar onRetry={(ids) => refresh(false, ids)} refreshing={refreshing} job={job} ready={!!forecast} view={view} onView={(v) => { if (v === "candidates") setCand(null); setView(v); }} sources={forecast?.sources ?? []} notices={forecast?.notices ?? []}
          onManual={() => setPanel("manual")} onNotices={() => setPanel("notices")} />
        <main className="content" ref={contentRef}>
          {engineDown && <div className="banner sans" role="status">The forecast engine stopped responding. Showing your last saved numbers. <button className="linkbtn" onClick={() => api.restartEngine().then(() => setTimeout(load, 1500)).catch((e) => setRefreshError(String(e)))}>Restart engine</button></div>}
          {refreshError && <div className="banner sans" role="status"><span>Could not finish refreshing: {refreshError}</span> <button className="linkbtn" onClick={() => setRefreshError(null)}>Dismiss</button></div>}
          <div className="view" key={pageKey}>
            {view === "forecast" && <ForecastScreen forecast={forecast} job={job} dataVersion={dataVersion} onOpen={openCandidate} onRetry={(ids) => refresh(false, ids)} />}
            {view === "candidates" && <CandidatesScreen forecast={forecast} id={cand} onOpen={openCandidate} onCompass={openCompass} onIssue={openIssue} onChanged={load} readOnly={effectiveReadOnly} />}
            {view === "issues" && <IssuesScreen issue={issue} onIssue={setIssue} onOpen={openCandidate} version={forecast?.created_at} />}
            {view === "methodology" && <SettingsScreen onManual={() => setPanel("manual")} onChanged={load} version={dataVersion} />}
            {view === "compass" && <CompassScreen pick={pick} onPick={setPick} onOpen={openCandidate} version={forecast?.created_at} />}
          </div>
        </main>
      </div>
      {launching && <LaunchScreen ready={!!forecast || !!loadError || engineDown} appName={forecast?.app_name ?? "ForeSight"}
        cycleYear={forecast?.cycle_year} onDone={endLaunch} />}
      <RefreshScreen job={job} open={showProgress && !!forecast && !forecast.is_seed} onHide={hideProgress} />
      <Dialog open={panel === "manual"} onClose={() => setPanel(null)} title="Manual data" wide>
        {panel === "manual" && <ManualData onSaved={load} />}
      </Dialog>
      <Dialog open={panel === "notices"} onClose={() => setPanel(null)} title="Notices" wide>
        <Notices notices={forecast?.notices ?? []} onChanged={load} readOnly={effectiveReadOnly} />
      </Dialog>
      <Dialog open={emergencyOpen} onClose={() => { setEmergencyOpen(false); setEmergencyOnly([]); }} title="Manual refresh">
        {emergencyOpen && <EmergencyRefreshForm onSubmit={startEmergency} onCancel={() => { setEmergencyOpen(false); setEmergencyOnly([]); }} />}
      </Dialog>
    </div>
  );
}

function EmergencyRefreshForm({ onSubmit, onCancel }: { onSubmit: (password: string, force: boolean) => Promise<void>; onCancel: () => void }) {
  const [password, setPassword] = useState("");
  const [force, setForce] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!password.trim() || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await onSubmit(password, force);
    } catch (err) {
      setError(String((err as Error).message ?? err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form className="form" onSubmit={submit}>
      <p className="muted small sans" style={{ margin: 0 }}>
        Run an immediate live pull outside the 4-hour schedule. Requires the admin password.
      </p>
      <label className="field">
        <span className="sans small muted">Admin password</span>
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoFocus autoComplete="current-password" placeholder="Enter password" />
      </label>
      <label className="sans small" style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
        <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} />
        <span>Force refresh all sources (ignore schedule)</span>
      </label>
      {error && <p className="sans small" style={{ margin: 0, color: "var(--warn)" }} role="alert">{error}</p>}
      <div className="field-row" style={{ justifyContent: "flex-end", marginTop: 4 }}>
        <button type="button" className="btn" onClick={onCancel} disabled={submitting}>Cancel</button>
        <button type="submit" className="btn" disabled={submitting || !password.trim()}>
          {submitting ? "Starting…" : "Run manual refresh"}
        </button>
      </div>
    </form>
  );
}

function EngineDownScreen({ onRetry, message }: { onRetry: () => void; message?: string }) {
  return (
    <div className="app">
      <div className="center-msg view">
        <h1 className="headline" style={{ fontSize: 36 }}>The forecast engine isn’t running. <span className="tail">Your saved numbers are safe.</span></h1>
        <p className="muted">{message ?? "It may still be starting up, or it may have stopped unexpectedly."}</p>
        <button className="btn" onClick={onRetry}>Restart engine</button>
        {!message && <p className="muted sans small waiting"><span className="dot waiting-dot" aria-hidden /> Checking again every few seconds</p>}
      </div>
    </div>
  );
}
