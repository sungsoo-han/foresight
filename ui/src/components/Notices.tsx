import { useState } from "react";
import { api, READ_ONLY } from "../api";
import type { Notice } from "../types";
import { siteName } from "../links";
import { SourceLink } from "./SourceLink";

const KIND_LABEL: Record<Notice["kind"], string> = {
  status_change: "Running status", new_name: "New in markets", unmatched: "Unmatched name", warning: "Data warning", info: "Note",
};

export function Notices({ notices, onChanged }: { notices: Notice[]; onChanged: () => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const act = async (key: string, accept: boolean) => {
    setBusy(key); setErr(null);
    try {
      await api.acceptNotice(key, accept);
      if (accept) setErr(null);
      setDone(accept ? "Saved. The forecast has been updated with this change." : "Dismissed.");
      onChanged();
    }
    catch (e) { setErr(String((e as Error).message ?? e)); }
    finally { setBusy(null); }
  };
  if (notices.length === 0) return <p className="muted">Nothing needs review right now.</p>;
  return (
    <>
    {done && <p className="small sans muted" role="status">{done}</p>}
    {err && <p className="small sans" role="alert" style={{ color: "var(--down)" }}>Could not save that change: {err}</p>}
    <ul className="notices">
      {notices.map((n, i) => (
        <li key={n.key ?? i} className="notice">
          <div className="label">{KIND_LABEL[n.kind]}</div>
          <p>{n.text} {n.source_url && <SourceLink href={n.source_url}>{siteName(n.source_url)}</SourceLink>}</p>
          {!READ_ONLY && n.key && (n.kind === "status_change" || n.kind === "new_name") && (
            <div className="field-row">
              {n.kind === "status_change" && <button className="btn" disabled={busy === n.key} onClick={() => act(n.key!, true)}>Accept</button>}
              {n.kind === "new_name" && n.key.startsWith("provisional:") && <button className="btn" disabled={busy === n.key} onClick={() => act(n.key!, true)}>Keep tracking</button>}
              <button className="btn" disabled={busy === n.key} onClick={() => act(n.key!, false)}>{n.kind === "status_change" ? "Dismiss" : "Hide"}</button>
            </div>
          )}
        </li>
      ))}
    </ul>
    </>
  );
}
