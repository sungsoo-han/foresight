import type { Evidence, EvidenceKind, Stance } from "../types";
import { siteName } from "../links";
import { SourceLink } from "./SourceLink";

/** What each tag means: where the evidence came from, not how sure we are. */
export const KIND_LABEL: Record<EvidenceKind, string> = {
  voting_record: "Voting record", sponsored_bill: "Sponsored bill", cosponsored_bill: "Cosponsored bill",
  stated_plan: "Stated plan", reported: "Reported", inferred: "Inferred",
};

const NO_POSITION = "No clear public position yet.";

/** Where a score sits between an issue's two poles, e.g. "Restraint ──●──── Hawk". The scale runs −10 to +10. */
export function PoleMarker({ minus, plus, value, label }: { minus: string; plus: string; value: number; label?: string }) {
  const at = Math.max(0, Math.min(100, ((value + 10) / 20) * 100));
  const lean = Math.abs(value) < 1 ? "in the middle" : `leans ${value < 0 ? minus : plus}`;
  return (
    <div className="pole" role="img" aria-label={`${label ? `${label}: ` : ""}${lean}, ${value > 0 ? "+" : ""}${value.toFixed(1)} on a scale from −10 (${minus}) to +10 (${plus})`}
      title={`${value > 0 ? "+" : ""}${value.toFixed(1)} on a scale from −10 (${minus}) to +10 (${plus})`}>
      {label && <span className="pole-label">{label}</span>}
      <span className="pole-end">{minus}</span>
      <span className="pole-track" aria-hidden><span className="pole-mid" /><span className="pole-dot" style={{ left: `${at}%` }} /></span>
      <span className="pole-end">{plus}</span>
    </div>
  );
}

/** The overall marker for a stance plus one small marker per sub-score (War & alliances keeps Ukraine, China, the
 *  Middle East and military force apart instead of blending them). */
export function StanceScale({ stance, compact }: { stance: Stance; compact?: boolean }) {
  if (stance.pole == null) return null;
  const basis = stance.score_source === "votes" ? "Scored from roll-call votes" : stance.score_source === "bills" ? "Scored from sponsored bills" : "Scored from quoted statements";
  return (
    <div className={`stance-scale${compact ? " compact" : ""}`}>
      <PoleMarker minus={stance.pole_minus} plus={stance.pole_plus} value={stance.pole} />
      {stance.subs.length > 1 && (
        <div className="pole-subs">
          {stance.subs.map((s) => <PoleMarker key={s.id} label={s.label} minus="" plus="" value={s.score} />)}
        </div>
      )}
      {!compact && <div className="pole-basis sans">{basis}</div>}
    </div>
  );
}

function sourceLabel(e: Evidence): string {
  if (e.source && !/^https?:/.test(e.source)) return e.source.includes(".") ? siteName(`https://${e.source}`) : e.source;
  return e.url ? siteName(e.url) : "";
}

/** Up to three pieces of evidence, each with its own tag and source link. */
export function EvidenceList({ stance }: { stance: Stance }) {
  if (!stance.evidence.length) return <div className="muted">{stance.stance || NO_POSITION}</div>;
  return (
    <ul className="evidence">
      {stance.evidence.map((e, i) => (
        <li key={i} className={`evidence-item ev-${e.kind}`}>
          <span className={e.kind === "reported" || e.kind === "stated_plan" ? "evidence-quote" : "evidence-fact"}>{e.text}</span>
          <span className="evidence-meta">
            <span className="tag">{KIND_LABEL[e.kind]}</span>
            {e.sub && <span className="sans small muted">{e.sub}</span>}
            {e.url ? <SourceLink href={e.url} className="small sans">{sourceLabel(e)}</SourceLink> : <span className="small sans muted">{sourceLabel(e)}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** "12 votes · 31 bills · 9 quotes": everything found, of which the list shows the strongest three. */
export function evidenceTally(counts: Record<string, number>): string {
  const votes = counts.voting_record ?? 0;
  const bills = (counts.sponsored_bill ?? 0) + (counts.cosponsored_bill ?? 0);
  const quotes = (counts.stated_plan ?? 0) + (counts.reported ?? 0) + (counts.inferred ?? 0);
  const bit = (n: number, one: string, many: string) => (n ? `${n} ${n === 1 ? one : many}` : "");
  return [bit(votes, "vote", "votes"), bit(bills, "bill", "bills"), bit(quotes, "quote", "quotes")].filter(Boolean).join(" · ");
}
