// Fetch wrapper. The engine URL comes from the Tauri shell (random free port), or from env in dev/web.
import type {
  CandidateBasic, CompassResponse, Forecast, HistoryPoint, IssueResponse, ManualInput, Profile, Pull, RefreshProgress,
  SourceReliability, SourceStatus,
} from "./types";

interface EngineInfo { base: string; token: string | null }
let info: Promise<EngineInfo> | null = null;
let resolved: EngineInfo | null = null;     // the answer, once known, for callers that can't wait a tick

/** The public website build sets VITE_READ_ONLY=1: it only reads; the server refreshes on a schedule. */
export const READ_ONLY = import.meta.env.VITE_READ_ONLY === "1";

function inTauri(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

async function resolveInfo(): Promise<EngineInfo> {
  if (inTauri()) {
    const { invoke } = await import("@tauri-apps/api/core");
    // The shell answers once the sidecar is listening, or fails fast if it could not start.
    const r = await invoke<{ port: number; token: string }>("engine_port");
    return { base: `http://127.0.0.1:${r.port}`, token: r.token };
  }
  const env = import.meta.env;
  const token = (env.VITE_ENGINE_TOKEN as string | undefined) ?? null;
  if (env.VITE_ENGINE_URL === "same-origin") return { base: "", token };
  if (env.VITE_ENGINE_URL) return { base: String(env.VITE_ENGINE_URL).replace(/\/+$/, ""), token };
  return { base: `http://127.0.0.1:${env.VITE_ENGINE_PORT ?? 8765}`, token };
}

function engineInfo(): Promise<EngineInfo> {
  if (!info) info = resolveInfo().then((r) => { resolved = r; return r; }).catch((e) => { info = null; throw e; });
  return info;
}

export async function engineBase(): Promise<string> { return (await engineInfo()).base; }
/** The engine's base URL if it has already been resolved (it has after the first API call), else null. */
export function engineBaseSync(): string | null { return resolved ? resolved.base : null; }

export class EngineDown extends Error {}

async function req<T>(path: string, init?: RequestInit, timeoutMs = 20000): Promise<T> {
  let eng: EngineInfo;
  try {
    eng = await engineInfo();
  } catch (e) {
    throw new EngineDown(String(e));
  }
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs);
  const headers: Record<string, string> = { ...((init?.headers as Record<string, string>) ?? {}) };
  if (init?.body) headers["Content-Type"] = "application/json";
  if (eng.token && init?.method && init.method !== "GET" && !headers["Authorization"]) headers["Authorization"] = `Bearer ${eng.token}`;
  let res: Response;
  try {
    res = await fetch(eng.base + path, { ...init, signal: ctl.signal, headers });
  } catch (e) {
    throw new EngineDown(String(e));
  } finally {
    clearTimeout(t);
  }
  if (!res.ok) {
    let msg = `${res.status}`;
    try { msg = (await res.json()).detail ?? msg; } catch { /* ignore */ }
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => req<{
    ok: boolean;
    read_only?: boolean;
    emergency_refresh?: boolean;
    auto_refresh_minutes?: number;
    scheduler_enabled?: boolean;
    active_job_id?: string | null;
    latest_forecast_at?: string | null;
  }>("/api/health", undefined, 3000),
  forecast: () => req<Forecast>("/api/forecast"),
  refresh: (force = false, only: string[] = []) => {
    const q = new URLSearchParams();
    if (force) q.set("force", "true");
    if (only.length) q.set("only", only.join(","));
    const qs = q.toString();
    return req<{ job_id: string }>(`/api/refresh${qs ? `?${qs}` : ""}`, { method: "POST" });
  },
  emergencyRefresh: (password: string, force = true, only: string[] = []) => {
    const q = new URLSearchParams();
    q.set("force", force ? "true" : "false");
    if (only.length) q.set("only", only.join(","));
    return req<{ job_id: string }>(`/api/refresh/emergency?${q.toString()}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${password}` },
    });
  },
  refreshStatus: (id: string) => req<RefreshProgress>(`/api/refresh/${id}`),
  candidates: () => req<CandidateBasic[]>("/api/candidates"),
  candidate: (id: string) => req<Profile>(`/api/candidates/${encodeURIComponent(id)}`),
  issue: (id: string) => req<IssueResponse>(`/api/issues/${encodeURIComponent(id)}`),
  compass: () => req<CompassResponse>("/api/compass"),
  history: (id: string, days = 30) => req<HistoryPoint[]>(`/api/history/${encodeURIComponent(id)}?days=${days}`),
  sources: () => req<SourceStatus[]>("/api/sources"),
  pulls: (limit = 30) => req<Pull[]>(`/api/pulls?limit=${limit}`),
  reliability: (days = 30) => req<SourceReliability[]>(`/api/reliability?days=${days}`),
  addManual: (m: ManualInput) => req<{ ok: boolean }>("/api/manual", { method: "POST", body: JSON.stringify(m) }),
  manual: () => req<ManualInput[]>("/api/manual"),
  acceptNotice: (key: string, accept: boolean, party?: "D" | "R" | "I") => {
    const q = new URLSearchParams({ accept: String(accept) });
    if (party) q.set("party", party);
    return req<{ ok: boolean }>(`/api/notices/${encodeURIComponent(key)}?${q.toString()}`, { method: "POST" });
  },
  setCandidateParty: (id: string, party: "D" | "R" | "I", declared = false) => {
    const q = new URLSearchParams({ party });
    if (declared) q.set("declared", "true");
    return req<{ ok: boolean; party: string }>(`/api/candidates/${encodeURIComponent(id)}/party?${q.toString()}`, { method: "POST" });
  },
  removeCandidate: (id: string) =>
    req<{ ok: boolean }>(`/api/candidates/${encodeURIComponent(id)}/remove`, { method: "POST" }),
  settings: () => req<import("./types").SettingsOut>("/api/settings"),
  toggleSource: (id: string, enabled: boolean) => req<{ ok: boolean }>(`/api/settings/sources/${encodeURIComponent(id)}?enabled=${enabled}`, { method: "POST" }),
  setKey: (name: string, value: string) => req<{ ok: boolean; set: boolean }>("/api/settings/keys", { method: "POST", body: JSON.stringify({ name, value }) }),
  photoUrl: async (id: string) => `${await engineBase()}/api/photo/${encodeURIComponent(id)}`,
  /** The PDF report. Mac app: the engine saves it to Downloads and Finder shows it. Browser: a normal download. */
  downloadReport: async (): Promise<string> => {
    if (inTauri()) {
      const { path } = await req<{ path: string }>("/api/report/save", { method: "POST" }, 60000);
      const { invoke } = await import("@tauri-apps/api/core");
      await invoke("reveal_in_finder", { path }).catch(() => {});
      return path.split("/").pop() ?? "report.pdf";
    }
    const eng = await engineInfo();
    const res = await fetch(eng.base + "/api/report.pdf");
    if (!res.ok) {
      let msg = `${res.status}`;
      try { msg = (await res.json()).detail ?? msg; } catch { /* ignore */ }
      throw new Error(msg);
    }
    const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? "ForeSight-report.pdf";
    const url = URL.createObjectURL(await res.blob());
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    return name;
  },
  restartEngine: async () => {
    if (!inTauri()) return;
    const { invoke } = await import("@tauri-apps/api/core");
    info = null;
    resolved = null;
    await invoke("restart_engine");
  },
  inTauri,
};
