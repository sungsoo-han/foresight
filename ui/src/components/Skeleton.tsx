import type { CSSProperties, ReactNode } from "react";

/** Quiet placeholders shown while a screen's data is on its way. They wait a beat before appearing (see .skeleton in
 *  styles/motion.css), so a fast local read never flashes them, and they breathe rather than shimmer. */
export function Skeleton({ children, label = "Loading", className = "" }: { children: ReactNode; label?: string; className?: string }) {
  return <div className={`skeleton ${className}`} role="status" aria-busy="true" aria-label={label}>{children}</div>;
}

export function Bone({ w = "100%", h = 14, style, className = "" }: { w?: number | string; h?: number | string; style?: CSSProperties; className?: string }) {
  return <span className={`bone ${className}`} aria-hidden style={{ width: w, height: h, ...style }} />;
}

/** A few lines of "text"; the last one is short, like a paragraph. */
export function BoneLines({ n = 3, h = 12, gap = 10, last = "60%" }: { n?: number; h?: number; gap?: number; last?: string }) {
  return (
    <span className="bone-lines" style={{ gap }}>
      {Array.from({ length: n }, (_, i) => <Bone key={i} h={h} w={i === n - 1 ? last : "100%"} />)}
    </span>
  );
}

/** A calm "couldn't load" note with a way to try again; used by every screen instead of a raw error string. */
export function LoadProblem({ what, detail, onRetry }: { what: string; detail?: string | null; onRetry?: () => void }) {
  return (
    <div className="load-problem" role="alert">
      <p className="load-problem-lead">Couldn’t load {what}.</p>
      {detail && <p className="muted small sans">{detail}</p>}
      {onRetry && <button className="btn" onClick={onRetry}>Try again</button>}
    </div>
  );
}
