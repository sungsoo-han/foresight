import { useEffect, useState } from "react";
import { api } from "../api";
import type { CandidateBasic, ManualInput } from "../types";
import { longDate } from "../format";
import { siteName } from "../links";
import { SourceLink } from "./SourceLink";

const TYPES: { id: ManualInput["input_type"]; label: string; help: string }[] = [
  { id: "in_party_fav", label: "In-party favorability", help: "For one candidate: % favorable, % unfavorable, and % who haven't heard enough to say, among voters in their own party (such as YouGov/Economist, Emerson, or Pew)." },
  { id: "party_fav_gap", label: "Party favorability gap", help: "Democratic net favorability minus Republican net favorability, in points (such as Pew, YouGov, NBC, or Quinnipiac)." },
  { id: "top_issue_trust_gap", label: "Party trusted on top issue", help: "% trusting Democrats minus % trusting Republicans on voters' top issue (such as YouGov or AP-NORC)." },
  { id: "party_id_gap", label: "Party identification (with leaners)", help: "Democrats and Democratic leaners minus Republicans and Republican leaners, in points (such as Pew NPORS)." },
  { id: "generic_ballot", label: "Generic congressional ballot", help: "Democratic share minus Republican share in national congressional ballot polls, in points." },
  { id: "approval", label: "Presidential approval (backup)", help: "Backup only if Wikipedia's approval table stops updating: % approve and % disapprove." },
];

const today = () => new Date().toISOString().slice(0, 10);

export function ManualData({ onSaved }: { onSaved: () => void }) {
  const [type, setType] = useState<ManualInput["input_type"]>("in_party_fav");
  const [cands, setCands] = useState<CandidateBasic[]>([]);
  const [entries, setEntries] = useState<ManualInput[]>([]);
  const [form, setForm] = useState<Record<string, string>>({ as_of_date: today(), source_url: "" });
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.candidates().then(setCands).catch(() => {});
    api.manual().then(setEntries).catch(() => {});
  }, []);

  const num = (k: string) => (form[k] === undefined || form[k] === "" ? null : Number(form[k]));
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setMsg(null);
    try {
      await api.addManual({
        input_type: type, candidate_id: form.candidate_id || null, value: num("value"),
        favorable: num("favorable"), unfavorable: num("unfavorable"), no_opinion: num("no_opinion"),
        approve: num("approve"), disapprove: num("disapprove"), as_of_date: form.as_of_date, source_url: form.source_url,
      });
      setMsg("Saved. This will be included on the next refresh.");
      setForm({ as_of_date: today(), source_url: "" });
      setEntries(await api.manual());
      onSaved();
    } catch (err) {
      setMsg(String((err as Error).message));
    } finally {
      setBusy(false);
    }
  }

  const t = TYPES.find((x) => x.id === type)!;
  return (
    <div className="manual">
      <form onSubmit={save} className="form">
        <label className="field"><span className="label">Metric</span>
          <select value={type} onChange={(e) => { setType(e.target.value as ManualInput["input_type"]); setForm({ as_of_date: form.as_of_date, source_url: form.source_url }); }}>
            {TYPES.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
          </select>
        </label>
        <p className="muted small sans">{t.help}</p>
        {type === "in_party_fav" && (
          <>
            <label className="field"><span className="label">Candidate</span>
              <select value={form.candidate_id ?? ""} onChange={set("candidate_id")} required>
                <option value="" disabled>Choose…</option>
                {cands.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.party})</option>)}
              </select>
            </label>
            <div className="field-row">
              <label className="field"><span className="label">% favorable</span><input type="number" step="0.1" min="0" max="100" required value={form.favorable ?? ""} onChange={set("favorable")} /></label>
              <label className="field"><span className="label">% unfavorable</span><input type="number" step="0.1" min="0" max="100" required value={form.unfavorable ?? ""} onChange={set("unfavorable")} /></label>
              <label className="field"><span className="label">% haven't heard</span><input type="number" step="0.1" min="0" max="100" value={form.no_opinion ?? ""} onChange={set("no_opinion")} /></label>
            </div>
          </>
        )}
        {["party_fav_gap", "top_issue_trust_gap", "party_id_gap", "generic_ballot"].includes(type) && (
          <label className="field"><span className="label">Value (points, D minus R)</span><input type="number" step="0.1" min="-40" max="40" required value={form.value ?? ""} onChange={set("value")} /></label>
        )}
        {type === "approval" && (
          <div className="field-row">
            <label className="field"><span className="label">% approve</span><input type="number" step="0.1" min="20" max="80" required value={form.approve ?? ""} onChange={set("approve")} /></label>
            <label className="field"><span className="label">% disapprove</span><input type="number" step="0.1" min="20" max="80" required value={form.disapprove ?? ""} onChange={set("disapprove")} /></label>
          </div>
        )}
        <div className="field-row">
          <label className="field"><span className="label">As of</span><input type="date" required value={form.as_of_date} onChange={set("as_of_date")} /></label>
          <label className="field grow"><span className="label">Source link</span><input type="url" required placeholder="https://…" value={form.source_url} onChange={set("source_url")} /></label>
        </div>
        <div className="field-row">
          <button className="btn" type="submit" disabled={busy}>{busy ? "Saving…" : "Save entry"}</button>
          {msg && <span className="small sans muted" role="status">{msg}</span>}
        </div>
      </form>
      <div className="manual-list">
        <div className="label">Entered so far</div>
        {entries.length === 0 && <p className="muted small">No entries yet. Until you add numbers here, favorability and national party mood are treated as neutral.</p>}
        <ul>
          {entries.slice(0, 30).map((e, i) => (
            <li key={i} className="small">
              <span className="sans">{TYPES.find((x) => x.id === e.input_type)?.label}</span>
              {e.candidate_id ? ` · ${e.candidate_id}` : ""} · {e.value ?? (e.favorable != null ? `${e.favorable}/${e.unfavorable}/${e.no_opinion ?? "n/a"}` : `${e.approve}/${e.disapprove}`)}
              {" · "}{longDate(e.as_of_date)} · <SourceLink href={e.source_url}>{siteName(e.source_url)}</SourceLink>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
