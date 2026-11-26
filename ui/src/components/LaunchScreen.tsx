import { useEffect, useRef, useState } from "react";

/** The launch screen: the ForeSight mark draws itself (a blue path and a red path sweep in and merge), the dot drops in
 *  with a squash-and-bounce and keeps hopping while the engine wakes and the forecast loads, then everything springs
 *  away. Stays at least long enough for the mark to finish drawing, so a fast start still gets the full moment. */

const QUIPS = [
  "Waking up the engine…",
  "Asking the markets nicely…",
  "Counting votes nobody's cast yet…",
  "Reading the polls (all of them)…",
  "Polishing the crystal ball…",
  "Running a thousand tiny elections…",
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
        <svg className="launch-mark" viewBox="-300 -210 600 420" aria-hidden>
          <defs>
            <linearGradient id="lm-blue" x1="-255" y1="-150" x2="135" y2="0" gradientUnits="userSpaceOnUse">
              <stop offset="0" stopColor="#1E8BFF" /><stop offset="0.65" stopColor="#4A3BE0" /><stop offset="1" stopColor="#7A2AD0" />
            </linearGradient>
            <linearGradient id="lm-red" x1="-255" y1="150" x2="135" y2="0" gradientUnits="userSpaceOnUse">
              <stop offset="0" stopColor="#FF4A3A" /><stop offset="0.65" stopColor="#D6266E" /><stop offset="1" stopColor="#7A2AD0" />
            </linearGradient>
            <radialGradient id="lm-dot" cx="0.35" cy="0.35" r="0.75">
              <stop offset="0" stopColor="#9A5BFF" /><stop offset="1" stopColor="#6A22C8" />
            </radialGradient>
          </defs>
          <path className="lm-path lm-top" d="M-255 -150 C -60 -150 -50 0 90 0 L135 0" stroke="url(#lm-blue)" pathLength={1} />
          <path className="lm-path lm-bot" d="M-255 150 C -60 150 -50 0 90 0 L135 0" stroke="url(#lm-red)" pathLength={1} />
          <g className="lm-dot-wrap">
            <ellipse className="lm-shadow" cx="262" cy="70" rx="40" ry="8" />
            <g className="lm-dot-hop"><circle className="lm-dot" cx="262" cy="0" r="52" fill="url(#lm-dot)" /></g>
          </g>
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
