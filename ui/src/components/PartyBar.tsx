import type { PartyOdds } from "../types";
import { pct, pctNum } from "../format";
import { Flash } from "../motion";

export function PartyBar({ party }: { party: PartyOdds }) {
  const d = party.D.median, r = party.R.median;
  const tot = d + r || 1;
  const mk = party.market_D;
  return (
    <div className="partybar">
      <div className="partybar-labels">
        <span className="dem-label">Democrats <Flash className="num">{pct(d)}</Flash></span>
        <span className="muted sans small">Ind. / 3rd party ~{pct(party.third_party)}</span>
        <span className="rep-label">Republicans <Flash className="num">{pct(r)}</Flash></span>
      </div>
      <div className="partybar-track" role="img" aria-label={`Democrats ${pct(d)}, Republicans ${pct(r)}`}>
        <span className="partybar-d" style={{ width: `${(d / tot) * 100}%` }} />
        <span className="partybar-r" />
      </div>
      <div className="muted sans small partybar-caption">
        Which party wins · likely range {pctNum(party.D.lo)}–{pct(party.D.hi)} for Democrats
        {mk != null && <>, betting markets {pct(mk)}</>}
      </div>
    </div>
  );
}
