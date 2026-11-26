// Small motion helpers. All of them go quiet under prefers-reduced-motion; the CSS half lives in styles/motion.css.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { RefreshProgress } from "./types";

export const EASE = "cubic-bezier(0.22, 0.61, 0.36, 1)";

export function reducedMotion(): boolean {
  return typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

/** Text that gets a brief highlighter mark when it changes (never on first paint). */
export function Flash({ children, className = "" }: { children: string; className?: string }) {
  const [prev, setPrev] = useState(children);
  const [n, setN] = useState(0);
  if (children !== prev) { setPrev(children); setN(n + 1); }
  // The key restarts the CSS animation each time the text changes.
  return <span key={n} className={`${className}${n ? " flash" : ""}`}>{children}</span>;
}

/** False for the first value a screen shows, true once it has been replaced by another: lets content that arrives
 *  with its page ride the page transition, while later swaps (another profile, another issue) get their own. */
export function useSwapped(key: string | null): boolean {
  const [shown, setShown] = useState<string | null>(null);
  const [swapped, setSwapped] = useState(false);
  if (key != null && key !== shown) { setShown(key); if (shown != null) setSwapped(true); }
  return swapped;
}

/** Layout position of every data-flip row inside `el`, relative to its top. */
function rowTops(el: HTMLElement): Map<string, number> {
  const base = el.getBoundingClientRect().top;
  const tops = new Map<string, number>();
  el.querySelectorAll<HTMLElement>("[data-flip]").forEach((row) => tops.set(row.dataset.flip!, row.getBoundingClientRect().top - base));
  return tops;
}

/** Rows marked with data-flip="id" glide to their new place when `order` changes (re-ranking after a refresh, or
 *  switching between Ranked and By party). Returns the ref to put on their container.
 *  Rows are measured only when the order changes or the container changes size (window resize, a row growing),
 *  never on ordinary re-renders, and any glide still in flight is cancelled first so a measurement is always the
 *  rows' resting place, not a point mid-animation. */
export function useFlip(order: string): (el: HTMLElement | null) => void {
  const [el, setEl] = useState<HTMLElement | null>(null);
  const tops = useRef(new Map<string, number>());
  const anims = useRef<Animation[]>([]);
  const last = useRef<{ el: HTMLElement | null; order: string }>({ el: null, order });
  useLayoutEffect(() => {
    anims.current.forEach((a) => a.cancel());
    anims.current = [];
    const before = tops.current;
    const reordered = last.current.el === el && last.current.order !== order;
    last.current = { el, order };
    if (!el) { tops.current = new Map(); return; }
    const now = rowTops(el);
    tops.current = now;
    if (!reordered || reducedMotion()) return;
    el.querySelectorAll<HTMLElement>("[data-flip]").forEach((row) => {
      const from = before.get(row.dataset.flip!), to = now.get(row.dataset.flip!)!;
      if (from == null || Math.abs(from - to) <= 1 || typeof row.animate !== "function") return;
      anims.current.push(row.animate([{ transform: `translateY(${from - to}px)` }, { transform: "none" }], { duration: 480, easing: EASE }));
    });
  }, [el, order]);
  useEffect(() => {
    if (!el || typeof ResizeObserver === "undefined") return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const ro = new ResizeObserver(() => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        // mid-glide the rows were measured a moment ago (at the reorder), and measuring now would catch them moving
        if (!anims.current.some((a) => a.playState === "running")) tops.current = rowTops(el);
      }, 150);
    });
    ro.observe(el);
    return () => { ro.disconnect(); clearTimeout(timer); };
  }, [el]);
  useEffect(() => () => { anims.current.forEach((a) => a.cancel()); }, []);
  return setEl;
}

/** Plays a one-off entrance on mount through the Web Animations API (it is cancelled if the element goes away
 *  first). The wait before it starts is held inside the keyframes rather than as a delay, so the animation is live
 *  from the first frame. */
export function useEnter<T extends Element>(from: Keyframe, to: Keyframe, delay = 0, duration = 420) {
  const ref = useRef<T>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion() || typeof el.animate !== "function") return;
    const total = delay + duration;
    const anim = el.animate([{ ...from, offset: 0 }, { ...from, offset: delay / total, easing: EASE }, { ...to, offset: 1 }], { duration: total });
    return () => anim.cancel();
  }, []);
  return ref;
}

export interface JobProgress { total: number; finished: number; running: string[]; failed: string[]; frac: number }

/** How far along a refresh is, from its per-source states. Skipped sources (not due) don't count. */
export function jobProgress(job: RefreshProgress | null): JobProgress {
  const entries = Object.entries(job?.sources ?? {}).filter(([, v]) => v !== "skipped");
  const total = entries.length;
  const running = entries.filter(([, v]) => v === "running").map(([k]) => k);
  const failed = entries.filter(([, v]) => v === "failed").map(([k]) => k);
  const finished = entries.filter(([, v]) => v === "ok" || v === "stale" || v === "failed").length;
  // A source that is being read counts a little, so the bar starts moving straight away.
  const frac = job?.done ? 1 : total ? Math.min(1, (finished + 0.3 * running.length) / total) : 0;
  return { total, finished, running, failed, frac };
}
