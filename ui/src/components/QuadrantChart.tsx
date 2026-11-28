import { useState } from "react";
import type { CompassPoint } from "../types";
import { partyColor } from "../format";
import { useEnter } from "../motion";

/** Four-quadrant political compass, laid out like Samuel's reference image: tinted quadrants, arrowed axes,
 *  quadrant names centred in each quadrant, axis names at the arrow ends. Economic left→right across,
 *  libertarian (bottom) → authoritarian (top) up and down. Positions run −10…+10 on both axes. */
const S = 560;          // plotting square
const M = 56;           // margin for arrows and axis names
const W = S + 2 * M;

/** Rough, widely used reference placements of historical figures, for orientation only (not plotted data). */
const QUADRANTS = [
  // Labels sit in the outer corners, far from where real candidates cluster near the centre, so no candidate's dot
  // is ever drawn on top of a historical example.
  { key: "auth-left", x: -6, y: 9.0, top: "Authoritarian", bottom: "Left", examples: "Mao, Stalin" },
  { key: "auth-right", x: 6, y: 9.0, top: "Authoritarian", bottom: "Right", examples: "Hitler, Pinochet" },
  { key: "lib-left", x: -6, y: -6.9, top: "Libertarian", bottom: "Left", examples: "Gandhi, Mandela" },
  { key: "lib-right", x: 6, y: -6.9, top: "Libertarian", bottom: "Right", examples: "Milton Friedman, Ayn Rand" },
];

const X = (v: number) => M + ((v + 10) / 20) * S;
const Y = (v: number) => M + ((10 - v) / 20) * S;

export function QuadrantChart({ points, selected, onSelect }: { points: CompassPoint[]; selected: string | null; onSelect: (id: string) => void }) {
  const grid = [];
  for (let v = -7.5; v <= 7.5; v += 2.5) {
    if (v === 0) continue;
    grid.push(<line key={`gx${v}`} x1={X(v)} y1={M} x2={X(v)} y2={M + S} className="q-grid" />);
    grid.push(<line key={`gy${v}`} x1={M} y1={Y(v)} x2={M + S} y2={Y(v)} className="q-grid" />);
  }
  const maxP = Math.max(0.01, ...points.map((p) => p.p_pres ?? 0));
  // Which dot has keyboard focus: its ring is drawn in the top layer, where no neighbour can cover it.
  const [focused, setFocused] = useState<string | null>(null);
  const radius = (p: CompassPoint) => 5 + 5 * Math.sqrt((p.p_pres ?? 0) / maxP);
  const placed = (id: string | null) => points.find((p) => p.id === id && p.x != null && p.y != null) ?? null;
  const sel = placed(selected), foc = placed(focused);
  const labels = placeLabels(points.filter((p) => p.x != null && p.y != null), maxP);
  // Dots arrive one after another, biggest chance first (the order never depends on which one is selected).
  const order: Record<string, number> = {};
  [...points].sort((a, b) => (b.p_pres ?? 0) - (a.p_pres ?? 0)).forEach((p, i) => { order[p.id] = i; });
  return (
    <svg className="quadrant" viewBox={`0 0 ${W} ${W}`} role="group" aria-label="Political compass">
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--ink)" />
        </marker>
      </defs>
      <rect x={M} y={M} width={S / 2} height={S / 2} fill="var(--q-auth-left)" />
      <rect x={M + S / 2} y={M} width={S / 2} height={S / 2} fill="var(--q-auth-right)" />
      <rect x={M} y={M + S / 2} width={S / 2} height={S / 2} fill="var(--q-lib-left)" />
      <rect x={M + S / 2} y={M + S / 2} width={S / 2} height={S / 2} fill="var(--q-lib-right)" />
      {grid}
      {QUADRANTS.map((q) => (
        <text key={q.key} x={X(q.x)} y={Y(q.y)} className="q-name" fill={`var(--q-${q.key}-ink)`}>
          {q.top}<tspan x={X(q.x)} dy="1.15em">{q.bottom}</tspan>
          <tspan x={X(q.x)} dy="1.6em" className="q-example">e.g. {q.examples}</tspan>
        </text>
      ))}
      {/* axes with arrowheads at both ends */}
      <line x1={M - 30} y1={Y(0)} x2={M + S + 30} y2={Y(0)} className="q-axis" markerStart="url(#arrow)" markerEnd="url(#arrow)" />
      <line x1={X(0)} y1={M - 30} x2={X(0)} y2={M + S + 30} className="q-axis" markerStart="url(#arrow)" markerEnd="url(#arrow)" />
      <text x={X(0)} y={M - 36} className="q-axis-label" textAnchor="middle">Authoritarian</text>
      <text x={X(0)} y={M + S + 50} className="q-axis-label" textAnchor="middle">Libertarian</text>
      <text x={M - 22} y={Y(0) - 12} className="q-axis-label" textAnchor="start">Economic</text>
      <text x={M - 22} y={Y(0) + 24} className="q-axis-label" textAnchor="start">Left</text>
      <text x={M + S + 22} y={Y(0) - 12} className="q-axis-label" textAnchor="end">Economic</text>
      <text x={M + S + 22} y={Y(0) + 24} className="q-axis-label" textAnchor="end">Right</text>
      {/* uncertainty rings first, then dots and names */}
      <g key={points.length} className="q-rings">
        {points.map((p) => p.x != null && p.y != null && p.radius != null && (
          <circle key={p.id} className="q-ring" cx={X(p.x)} cy={Y(p.y)} r={(p.radius / 20) * S}
            fill={partyFill(p)} style={{ opacity: p.id === selected ? 0.18 : 0.08 }} />
        ))}
      </g>
      {/* Dots stay in a fixed order (the data's), so selecting one never moves its node and keyboard focus stays put. */}
      {points.map((p) => {
        if (p.x == null || p.y == null) return null;
        return <Dot key={p.id} p={p} on={p.id === selected} r={radius(p)} lab={labels[p.id]} order={order[p.id] ?? 0} onSelect={onSelect}
          onFocusChange={(f) => setFocused((cur) => (f ? p.id : cur === p.id ? null : cur))} />;
      })}
      {/* Top layer, for show only: the selected dot again with its halo and pulse (so it reads as on top of its
          neighbours), and the keyboard focus ring. Clicks pass through to the dots underneath. */}
      <g className="q-top" aria-hidden="true">
        {sel && (
          <g key={sel.id} className="q-selected">
            <circle className="q-pulse" cx={X(sel.x!)} cy={Y(sel.y!)} r={radius(sel) + 4} fill="none" stroke={partyFill(sel)} strokeWidth={1.5} />
            <circle cx={X(sel.x!)} cy={Y(sel.y!)} r={radius(sel)} fill={partyFill(sel)} stroke="var(--bg-content)" strokeWidth={2} />
            <circle cx={X(sel.x!)} cy={Y(sel.y!)} r={radius(sel) + 4} fill="none" stroke={partyFill(sel)} strokeWidth={1.5} />
          </g>
        )}
        {foc && (
          <>
            <circle className="q-focus-under" cx={X(foc.x!)} cy={Y(foc.y!)} r={radius(foc) + 6.5} />
            <circle className="q-focus" cx={X(foc.x!)} cy={Y(foc.y!)} r={radius(foc) + 6.5} />
          </>
        )}
      </g>
    </svg>
  );
}

interface Lab { x: number; y: number; anchor: "start" | "end"; leader: boolean; lx: number; ly: number }

const partyFill = (p: CompassPoint) => partyColor(p.party);

function Dot({ p, on, r, lab, order, onSelect, onFocusChange }: { p: CompassPoint; on: boolean; r: number; lab: Lab; order: number; onSelect: (id: string) => void; onFocusChange: (focused: boolean) => void }) {
  const cx = X(p.x!), cy = Y(p.y!);
  const delay = Math.min(order, 24) * 22;
  const g = useEnter<SVGGElement>({ opacity: 0 }, { opacity: 1 }, delay, 320);
  const mark = useEnter<SVGCircleElement>({ transform: "scale(0.4)" }, { transform: "scale(1)" }, delay, 460);
  return (
    <g ref={g} className={`q-dot${on ? " is-on" : ""}`} role="button" tabIndex={0} aria-label={`${p.name}, ${p.quadrant}`} aria-pressed={on}
      onClick={() => onSelect(p.id)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(p.id); } }}
      onFocus={(e) => onFocusChange(e.currentTarget.matches(":focus-visible"))} onBlur={() => onFocusChange(false)}>
      <circle cx={cx} cy={cy} r={r + 6} fill="transparent" />
      <circle ref={mark} className="q-mark" cx={cx} cy={cy} r={r} fill={partyFill(p)} stroke="var(--bg-content)" strokeWidth={2} />
      {lab.leader && <line x1={cx} y1={cy} x2={lab.lx} y2={lab.ly} className="q-leader" />}
      <text x={lab.x} y={lab.y} textAnchor={lab.anchor} className={`q-label ${on ? "on" : ""}`}>{p.short}</text>
    </g>
  );
}

/** Greedy label placement: biggest chance first; try beside the dot, then step outward with a leader line,
 *  avoiding other labels and dots. Dots never move (their position is the data). */
function placeLabels(pts: CompassPoint[], maxP: number): Record<string, Lab> {
  const boxes: { x0: number; y0: number; x1: number; y1: number }[] = [];
  const dots = pts.map((p) => ({ cx: X(p.x!), cy: Y(p.y!), r: 5 + 5 * Math.sqrt((p.p_pres ?? 0) / maxP) }));
  dots.forEach((d) => boxes.push({ x0: d.cx - d.r, y0: d.cy - d.r, x1: d.cx + d.r, y1: d.cy + d.r }));
  const hit = (b: { x0: number; y0: number; x1: number; y1: number }) =>
    b.x0 < M || b.x1 > M + S || b.y0 < M || b.y1 > M + S ||
    boxes.some((o) => b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1 && b.y1 > o.y0);
  const out: Record<string, Lab> = {};
  const order = pts.map((p, i) => ({ p, d: dots[i] })).sort((a, b) => (b.p.p_pres ?? 0) - (a.p.p_pres ?? 0));
  for (const { p, d } of order) {
    const w = p.short.length * 6.6 + 6, h = 15;
    const tries: [number, number, "start" | "end"][] = [];
    for (const step of [0, 14, -14, 28, -28, 42, -42, 56, -56, 70, -70]) {
      tries.push([d.cx + d.r + 5, d.cy + step, "start"], [d.cx - d.r - 5, d.cy + step, "end"]);
    }
    let pick: Lab | null = null;
    for (const [tx, ty, anchor] of tries) {
      const x0 = anchor === "start" ? tx : tx - w;
      const box = { x0, y0: ty - h / 2 - 1, x1: x0 + w, y1: ty + h / 2 + 1 };
      if (!hit(box)) {
        boxes.push(box);
        const moved = Math.abs(ty - d.cy) > 1;
        pick = { x: tx, y: ty + 4, anchor, leader: moved, lx: anchor === "start" ? tx - 2 : tx + 2, ly: ty };
        break;
      }
    }
    out[p.id] = pick ?? { x: d.cx + d.r + 5, y: d.cy + 4, anchor: "start", leader: false, lx: 0, ly: 0 };
  }
  return out;
}
