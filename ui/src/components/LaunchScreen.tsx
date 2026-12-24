import { useEffect, useRef, useState } from "react";

// Follow the center of the glass ribbon in launch.png, starting at its front crossing.
// The mask reveals both ends at once, then a highlight travels around the same loop.
const RIBBON = "M500 494 L360 370 Q312 328 265 370 L190 447 Q142 494 190 541 L265 617 Q312 660 360 617 " +
  "L640 370 Q688 328 735 370 L810 447 Q858 494 810 541 L735 617 Q688 660 640 617 Z";

const QUIPS = [
  "Starting the forecast engine…",
  "Checking the betting markets…",
  "Reading the latest polls…",
  "Checking approval and the economy…",
  "Simulating a thousand elections…",
  "Lining up the candidates…",
];

const MIN_MS = 2300;

export function LaunchScreen({ ready, appName = "ForeSight", cycleYear, onDone }: {
  ready: boolean; appName?: string; cycleYear?: number; onDone: () => void;
}) {
  const t0 = useRef(performance.now());
  const [quip, setQuip] = useState(0);
  const [progress, setProgress] = useState(0.04);
  const [leaving, setLeaving] = useState(false);

  // Status lines take turns.
  useEffect(() => {
    if (leaving) return;
    const t = setInterval(() => setQuip((q) => (q + 1) % QUIPS.length), 1500);
    return () => clearInterval(t);
  }, [leaving]);

  // The bar creeps towards 90% while waiting, then completes when the forecast has arrived.
  useEffect(() => {
    let raf = 0;
    const tick = () => {
      const s = (performance.now() - t0.current) / 1000;
      setProgress((p) => (ready ? Math.min(1, p + 0.06) : Math.max(p, 0.9 * (1 - Math.exp(-s / 2.2)))));
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [ready]);

  useEffect(() => {
    if (!ready || leaving) return;
    const wait = Math.max(0, MIN_MS - (performance.now() - t0.current));
    const a = setTimeout(() => setLeaving(true), wait + 250);
    return () => clearTimeout(a);
  }, [ready, leaving]);
  useEffect(() => {
    if (!leaving) return;
    const t = setTimeout(onDone, 650);
    return () => clearTimeout(t);
  }, [leaving, onDone]);

  return (
    <div className={`launch${leaving ? " is-leaving" : ""}${ready ? " is-ready" : ""}`} role="status" aria-live="polite"
      aria-label={ready ? `${appName} is ready` : `Starting ${appName}`}>
      <div className="launch-stage">
        <svg className="launch-mark" viewBox="90 250 820 490" aria-hidden="true">
          <defs>
            <mask id="launch-ribbon" maskUnits="userSpaceOnUse" x="0" y="0" width="1000" height="1000">
              <g fill="none" stroke="white" strokeWidth="180" strokeLinecap="round">
                <path className="lm-reveal" d={RIBBON} pathLength={100} />
                <path className="lm-light" d={RIBBON} pathLength={100} />
              </g>
            </mask>
          </defs>
          <image href="/launch.png" width="1000" height="1000" mask="url(#launch-ribbon)" />
        </svg>
        <div className="launch-word">
          <span className="launch-name">{appName}</span>
          {cycleYear && <span className="launch-year">{cycleYear}</span>}
        </div>
        <div className="launch-quip sans" key={leaving ? "ready" : quip}>{leaving ? "Ready." : QUIPS[quip]}</div>
        <div className="launch-bar" role="progressbar" aria-label="Loading" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress * 100)}>
          <span style={{ transform: `scaleX(${progress})` }} />
        </div>
      </div>
    </div>
  );
}
