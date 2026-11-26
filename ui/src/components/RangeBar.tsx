import type { Range } from "../types";
import { partyColor, pct, rangeTxt } from "../format";
import { Flash } from "../motion";

/** Likely range (middle 80%) on a shared 0–max scale, with a dot at the central number. The band and dot glide to
 *  their new place when the numbers change, and the text is briefly marked. */
export function RangeBar({ r, party, max = 0.4, showText = true }: { r: Range; party: string; max?: number; showText?: boolean }) {
  const x = (v: number) => Math.min(100, (v / max) * 100);
  return (
    <span className="rangebar" title={`Likely range ${rangeTxt(r)} · middle estimate ${pct(r.median)}`}>
      <span className="rangebar-track" aria-hidden>
        <span className="rangebar-band" style={{ left: `${x(r.lo)}%`, width: `${Math.max(0, x(r.hi) - x(r.lo))}%`, background: partyColor(party) }} />
        <span className="rangebar-dot" style={{ left: `${x(r.median)}%`, borderColor: partyColor(party) }} />
      </span>
      {showText && <span className="rangebar-text num"><Flash>{rangeTxt(r)}</Flash></span>}
    </span>
  );
}
