/** Tiny trend line. Values are 0–1 probabilities (or any numbers); needs at least two points. Draws itself in once. */
export function Sparkline({ values, width = 120, height = 28, color = "var(--ink-3)", label }: { values: number[]; width?: number; height?: number; color?: string; label?: string }) {
  if (!values || values.length < 2) return <span className="muted sans small">{label ? `${label}: ` : ""}not enough history yet</span>;
  const lo = Math.min(...values), hi = Math.max(...values);
  const span = hi - lo || 1;
  const d = values.map((v, i) => `${i ? "L" : "M"}${((i / (values.length - 1)) * width).toFixed(1)} ${(height - 2 - ((v - lo) / span) * (height - 4)).toFixed(1)}`).join(" ");
  return (
    <svg className="sparkline" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label ?? "trend"}>
      <path d={d} pathLength={1} fill="none" stroke={color} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
