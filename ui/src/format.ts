// Display rules (spec 5.1): whole numbers at 10%+, one decimal below 10%, "<1%" below 1%.
export function pct(p: number | null | undefined, withSign = true): string {
  if (p == null || Number.isNaN(p)) return "n/a";
  const v = p * 100;
  const s = v < 1 ? "<1" : v < 10 ? v.toFixed(1) : Math.round(v).toString();
  return withSign ? `${s}%` : s;
}
export function pctNum(p: number | null | undefined): string { return pct(p, false); }
export function rangeTxt(r: { lo: number; hi: number } | null | undefined): string {
  if (!r) return "n/a";
  const lo = pctNum(r.lo), hi = pctNum(r.hi);
  return lo === hi ? pct(r.hi) : `${lo}–${pct(r.hi)}`;
}
export function rangeWords(r: { lo: number; hi: number }): string { return `${pctNum(r.lo)} to ${pct(r.hi)}`; }
export function points(d: number | null | undefined): string {
  if (d == null) return "n/a";
  const v = Math.abs(d * 100);
  return v < 0.05 ? "0.0" : v.toFixed(1);
}
export function share(v: number | null | undefined): string { return v == null ? "n/a" : `${v.toFixed(1)}%`; }
export function ago(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "never";
  const s = Math.max(0, (now - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min`;
  const h = Math.round(m / 60);
  if (h < 48) return `${h} h`;
  return `${Math.round(h / 24)} d`;
}
/** "4 min ago", "just now", "never": `ago` as a phrase. */
export function agoText(iso: string | null | undefined, now = Date.now()): string {
  const a = ago(iso, now);
  return a === "just now" || a === "never" ? a : `${a} ago`;
}
export function shortDate(iso: string | null | undefined): string {
  if (!iso) return "n/a";
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
export function longDate(iso: string | null | undefined): string {
  if (!iso) return "n/a";
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}
export const PARTY_ORDER = ["D", "R", "I"] as const;
export type PartyKey = (typeof PARTY_ORDER)[number];
export const partyColor = (p: string) => (p === "D" ? "var(--dem)" : p === "R" ? "var(--rep)" : p === "I" ? "var(--ind)" : "var(--ink-3)");
export const partyGroupLabel = (p: string) =>
  p === "D" ? "Democrats" : p === "R" ? "Republicans" : p === "I" ? "Independent / Third Party" : p;
export const partySingular = (p: string) =>
  p === "D" ? "Democrat" : p === "R" ? "Republican" : p === "I" ? "Independent / Third Party" : p;
