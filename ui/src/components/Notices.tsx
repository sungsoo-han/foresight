import { useState } from "react";
import { api, READ_ONLY } from "../api";
import type { Notice } from "../types";
import { siteName } from "../links";
import { SourceLink } from "./SourceLink";

const KIND_LABEL: Record<Notice["kind"], string> = {
  status_change: "Running status", new_name: "New in markets", unmatched: "Unmatched name", warning: "Data warning", info: "Note",
};

function renderNoticeText(text: string, sourceUrl?: string | null) {
  if (!sourceUrl) return text;
  const label = siteName(sourceUrl);
  const escaped = label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const m = new RegExp(`\\b${escaped}\\b`, "i").exec(text);
  if (m && m.index !== undefined) {
    return (
      <>
        {text.slice(0, m.index)}
        <SourceLink href={sourceUrl}>{m[0]}</SourceLink>
        {text.slice(m.index + m[0].length)}
      </>
    );
  }
  return <>{text} <SourceLink href={sourceUrl}>{label}</SourceLink></>;
}

export function Notices({ notices, onChanged, readOnly = READ_ONLY }: { notices: Notice[]; onChanged: () => void; readOnly?: boolean }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const act = async (key: string, accept: boolean, party?: "D" | "R" | "I") => {
    setBusy(key); setErr(null);
    try {
      await api.acceptNotice(key, accept, party);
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
          <p>{renderNoticeText(n.text, n.source_url)}</p>
          {!readOnly && n.key && n.kind === "new_name" && n.key.startsWith("unmatched:") && (
            <p className="small sans muted" style={{ marginTop: -4 }}>Only add as Independent / 3rd party once they have officially declared.</p>
          )}
          {!readOnly && n.key && (n.kind === "status_change" || n.kind === "new_name") && (
            <div className="field-row">
              {n.kind === "status_change" && <button className="btn" disabled={busy === n.key} onClick={() => act(n.key!, true)}>Accept</button>}
              {n.kind === "new_name" && n.key.startsWith("provisional:") && <button className="btn" disabled={busy === n.key} onClick={() => act(n.key!, true)}>Keep tracking</button>}
              {n.kind === "new_name" && n.key.startsWith("unmatched:") && (
                <>
                  <button className="btn" disabled={busy === n.key} title="Only add once they have officially declared an independent or third-party run." onClick={() => act(n.key!, true, "I")}>Add as declared Independent / 3rd party</button>
                  <button className="btn" disabled={busy === n.key} onClick={() => act(n.key!, true, "D")}>Track as Democrat</button>
                  <button className="btn" disabled={busy === n.key} onClick={() => act(n.key!, true, "R")}>Track as Republican</button>
                </>
              )}
              <button className="btn" disabled={busy === n.key} onClick={() => act(n.key!, false)}>{n.kind === "status_change" ? "Dismiss" : "Hide"}</button>
            </div>
          )}
        </li>
      ))}
    </ul>
    </>
  );
}
