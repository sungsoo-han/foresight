import type { ReactNode } from "react";
import { sourceClick } from "../links";

/** Turns "[2]" markers into superscript links to the profile's sources (every claim links to its source). */
export function Cite({ text, sources }: { text?: string | null; sources: { label: string; url: string }[] }) {
  if (!text) return null;
  const parts: ReactNode[] = [];
  // A run like "[1][4]" becomes one superscript "1, 4" (two links), never a fused "14".
  const re = /(?:\s*\[\d+\])+/g;
  let last = 0, m: RegExpExecArray | null, k = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) parts.push(text.slice(last, m.index));
    const nums = [...m[0].matchAll(/\[(\d+)\]/g)].map((x) => Number(x[1]));
    parts.push(
      <sup key={k++} className="cite">
        {nums.map((n, i) => {
          const s = sources[n - 1];
          return <span key={i}>{i > 0 && ", "}{s ? <a href={s.url} target="_blank" rel="noreferrer" title={s.label} onClick={sourceClick(s.url, s.label)}>{n}</a> : n}</span>;
        })}
      </sup>);
    last = m.index + m[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return <>{parts}</>;
}
