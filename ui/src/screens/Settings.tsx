import { useState } from "react";
import { api, READ_ONLY } from "../api";
import type { SettingsOut, SourceReliability, SourceSetting } from "../types";
import { agoText } from "../format";
import { useApi } from "../useApi";
import { Markdown } from "../components/Markdown";
import { SourceLink } from "../components/SourceLink";
import { Bone, BoneLines, LoadProblem, Skeleton } from "../components/Skeleton";

const KEY_INFO: { name: string; label: string; help: string; url: string }[] = [
  { name: "FRED_API_KEY", label: "FRED (economy)", help: "Free. Without it the app reads the same BEA data from the DBnomics mirror.", url: "https://fred.stlouisfed.org/docs/api/api_key.html" },
  { name: "FEC_API_KEY", label: "FEC (fundraising)", help: "Free from api.data.gov. Without it the app uses the shared, slow DEMO_KEY.", url: "https://api.data.gov/signup/" },
  { name: "DDHQ_API_KEY", label: "Decision Desk HQ", help: "Paid and optional. Adds DDHQ averages as a comparison line only.", url: "https://polling-api-docs.decisiondeskhq.com" },
];

const COLOURS: Record<string, string> = { green: "var(--ok)", amber: "var(--warn)", red: "var(--rep)", off: "transparent" };

const RELIABILITY_DAYS = 30;

export function SettingsScreen({ onManual, onChanged, version }: { onManual: () => void; onChanged: () => void; version?: string }) {
  const { data: s, error, reload: load } = useApi<SettingsOut>("settings", () => api.settings(), { version });
  // The tally of pulls per source (how often each one delivered); re-read after every refresh.
  const rel = useApi<SourceReliability[]>("reliability", () => api.reliability(RELIABILITY_DAYS), { version });
  const reliability = new Map((rel.data ?? []).map((r) => [r.id, r]));
  if (!s) {
    return (
      <div className="page settings">
        <div className="kicker">Methodology</div>
        <h1 className="headline page-headline">Where the numbers come from, <span className="tail">and why we chose each one.</span></h1>
        {error ? <LoadProblem what="the methodology" detail={error} onRetry={load} /> : (
          <Skeleton label="Loading the methodology" className="settings-overview">
            <span className="bone-lines" style={{ gap: 28 }}>
              <BoneLines n={4} /><Bone w={220} h={22} /><BoneLines n={5} last="45%" />
              <Bone h={150} style={{ borderRadius: 6 }} /><Bone h={150} style={{ borderRadius: 6 }} />
            </span>
          </Skeleton>
        )}
      </div>
    );
  }
  const writable = !READ_ONLY && !s.read_only;
  return (
    <div className="page settings">
      <div className="kicker">Methodology</div>
      <h1 className="headline page-headline">Where the numbers come from, <span className="tail">and why we chose each one.</span></h1>

      <section className="settings-overview" aria-label="How the forecast works">
        <Markdown text={s.overview_md} />
      </section>

      <section aria-labelledby="src-h">
        <h2 id="src-h" className="section-title">Data sources</h2>
        <p className="muted small sans">Switch off a source and the model spreads its weight over the others at the next refresh;
          its stored history is kept. Sources the model can't do without, or that we chose not to use, have no switch.</p>
        <ul className="src-list">
          {s.sources.map((src) => <SourceCard key={src.id} src={src} rel={reliability.get(src.id)} writable={writable} onToggled={() => { load(); onChanged(); }} onManual={onManual} />)}
        </ul>
      </section>

      {writable && (
        <section aria-labelledby="keys-h">
          <h2 id="keys-h" className="section-title">API keys (optional)</h2>
          <p className="muted small sans">Stored privately on this Mac (never in the app or the repo) and never shown again after saving.</p>
          <div className="keys">
            {KEY_INFO.map((k) => <KeyRow key={k.name} info={k} isSet={!!s.keys[k.name]} onSaved={load} />)}
          </div>
        </section>
      )}

      <section aria-labelledby="about-h">
        <h2 id="about-h" className="section-title">About</h2>
        <dl className="about">
          <dt>App</dt><dd>{s.app_name} {s.version}</dd>
          <dt>Election cycle</dt><dd>{s.cycle_year}. The cycle-specific settings (market tickers, poll pages, calendar,
            dates) live in the engine's config files, so a new cycle is a config change, not a rebuild.</dd>
          {s.data_dir && <><dt>Your data</dt><dd className="sans small">{s.data_dir}</dd></>}
        </dl>
      </section>
    </div>
  );
}

/** "Delivered 46 of 48 pulls (96%) in 30 days · last failure 2 h ago". */
function reliabilityText(r: SourceReliability | undefined): string | null {
  if (!r || !r.attempts) return null;
  const rate = r.success_rate ?? r.ok / r.attempts;
  const last = r.last_failure ? ` · last failure ${agoText(r.last_failure)}` : r.failed === 0 ? " · no failures" : "";
  return `Delivered ${r.ok} of ${r.attempts} ${r.attempts === 1 ? "pull" : "pulls"} (${Math.round(rate * 100)}%) in ${RELIABILITY_DAYS} days${last}`;
}

function SourceCard({ src, rel, writable, onToggled, onManual }: { src: SourceSetting; rel?: SourceReliability; writable: boolean; onToggled: () => void; onManual: () => void }) {
  const tally = reliabilityText(rel);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const toggle = async () => {
    setBusy(true); setErr(null);
    try { await api.toggleSource(src.id, !src.enabled); onToggled(); }
    catch (e) { setErr(String((e as Error).message ?? e)); }
    finally { setBusy(false); }
  };
  const every = src.refresh_min ? (src.refresh_min >= 1440 ? `every ${Math.round(src.refresh_min / 1440)} day${src.refresh_min >= 2880 ? "s" : ""}` : src.refresh_min >= 60 ? `every ${Math.round(src.refresh_min / 60)} h` : `every ${src.refresh_min} min`) : null;
  return (
    <li className={`src-card ${src.enabled ? "" : "is-off"}`}>
      <div className="src-head">
        <span className="dot" style={{ background: COLOURS[src.status], boxShadow: src.status === "off" ? "inset 0 0 0 1.5px var(--ink-4)" : undefined }} aria-hidden />
        <h3 className="src-name">{src.label}</h3>
        <span className="muted sans small">{src.cost}{every ? ` · refreshed ${every}` : ""}{src.last_success ? ` · last ${agoText(src.last_success)}` : ""}</span>
        <span className="src-spacer" />
        {src.id === "manual" && writable && <button className="btn" onClick={onManual}>Enter numbers</button>}
        {src.can_toggle && writable && (
          <button className="switch" role="switch" aria-checked={src.enabled} disabled={busy} onClick={toggle} aria-label={`Use ${src.label}`}>
            <span className="switch-knob" />
          </button>
        )}
        {!src.can_toggle && src.id !== "manual" && <span className="tag">{src.enabled ? "Always on" : "Not used"}</span>}
      </div>
      <dl className="src-body">
        <dt>Gives us</dt><dd>{src.provides}</dd>
        <dt>Used for</dt><dd>{src.feeds}</dd>
        <dt>How</dt><dd>{src.method}</dd>
        <dt>Why this source</dt><dd>{src.why}</dd>
      </dl>
      {err && <div className="small sans" role="alert" style={{ color: "var(--down)" }}>{err}</div>}
      {tally && <div className="muted small sans src-tally" title={rel?.last_error ? `Last error: ${rel.last_error}` : undefined}>{tally}</div>}
      {(src.note || src.url) && <div className="muted small sans">{src.note}{src.note && src.url ? " · " : ""}{src.url && <SourceLink href={src.url} title={src.label}>Visit source</SourceLink>}</div>}
    </li>
  );
}

function KeyRow({ info, isSet, onSaved }: { info: typeof KEY_INFO[number]; isSet: boolean; onSaved: () => void }) {
  const [v, setV] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const save = async (value: string) => {
    setMsg(null);
    try { const r = await api.setKey(info.name, value); setV(""); setMsg(r.set ? "Saved." : "Removed."); onSaved(); }
    catch (e) { setMsg(String((e as Error).message ?? e)); }
  };
  return (
    <form className="key-row" onSubmit={(e) => { e.preventDefault(); save(v); }}>
      <div className="key-label"><span>{info.label}</span> <span className={`tag ${isSet ? "" : "warn"}`}>{isSet ? "Key saved" : "No key"}</span>
        <div className="muted small sans">{info.help} <SourceLink href={info.url}>Get a key</SourceLink></div></div>
      <input type="password" autoComplete="off" spellCheck={false} placeholder={isSet ? "Replace key…" : "Paste key…"} value={v} onChange={(e) => setV(e.target.value)} aria-label={`${info.label} key`} />
      <button className="btn" type="submit" disabled={!v.trim()}>Save</button>
      {isSet && <button className="btn" type="button" onClick={() => save("")}>Remove</button>}
      {msg && <span className="small sans muted" role="status">{msg}</span>}
    </form>
  );
}
