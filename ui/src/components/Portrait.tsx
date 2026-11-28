import { useEffect, useState } from "react";
import { engineBase, engineBaseSync } from "../api";

/** Photos already shown this session appear at once; only a first arrival fades in. */
const seen = new Set<string>();

/** Black-and-white portrait (Samuel's reference: classic presidential portraits). The initials sit underneath as the
 *  placeholder and the photo fades in over them when it arrives (it may come seconds late from a background download). */
export function Portrait({ id, name, size = 120, photoUrl }: { id: string; name: string; size?: number; photoUrl?: string | null }) {
  // The engine's address is normally known by now (any earlier API call resolved it), so the photo's URL is ready
  // on the first render and a photo seen before is there at once, with no flash of initials.
  const [lateBase, setLateBase] = useState<string | null>(null);
  const [baseFailed, setBaseFailed] = useState(false);
  const base = engineBaseSync() ?? lateBase;
  useEffect(() => {
    if (base != null) return;
    let live = true;
    engineBase().then((b) => { if (live) setLateBase(b); }).catch(() => { if (live) setBaseFailed(true); });
    return () => { live = false; };
  }, [base]);

  // Retry count, loaded and failed are all tied to the photo they describe, so switching candidate never shows a
  // stale state for a frame.
  const who = `${id}|${photoUrl ?? ""}`;
  const [tries, setTries] = useState({ who, n: 0 });
  const attempt = tries.who === who ? tries.n : 0;
  const src = base != null && photoUrl ? `${base}/api/photo/${encodeURIComponent(id)}${attempt ? `?try=${attempt}` : ""}` : null;
  const [loadedSrc, setLoadedSrc] = useState<string | null>(null);
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const failed = baseFailed || (!!src && failedSrc === src);
  // The engine prepares portraits in the background: show initials and try again a few times.
  useEffect(() => {
    if (!src || failedSrc !== src || attempt >= 6) return;
    const t = setTimeout(() => setTries({ who, n: attempt + 1 }), 4000 + attempt * 2000);
    return () => clearTimeout(t);
  }, [src, failedSrc, attempt, who]);

  const words = name
    .replace(/['"“”‘’][^'"“”‘’]*['"“”‘’]/g, " ")
    .split(/\s+/)
    .map((p) => p.replace(/^[^A-Za-z]+|[^A-Za-z]+$/g, ""))
    .filter((p) => p && !/^(jr|sr|ii|iii|iv)$/i.test(p));
  const initials = (words.length >= 2 ? words[0][0] + words[words.length - 1][0] : (words[0] ?? name).slice(0, 2)).toUpperCase();
  const instant = !!src && seen.has(src);
  const show = !!src && !failed;
  const loaded = show && (instant || loadedSrc === src);
  const done = (s: string) => { seen.add(s); setLoadedSrc(s); };
  return (
    <span className={`portrait${loaded ? " is-loaded" : ""}${instant ? " is-instant" : ""}`} style={{ width: size, height: size * 1.2 }}>
      <span className="portrait-initials" aria-hidden style={{ fontSize: size * 0.32 }}>{initials}</span>
      {show && (
        <img key={src} src={src!} alt={`Portrait of ${name}`} decoding={instant ? "sync" : "async"}
          ref={(el) => { if (el?.complete && el.naturalWidth > 0 && loadedSrc !== src) done(src!); }}
          onLoad={() => done(src!)} onError={() => setFailedSrc(src)} />
      )}
    </span>
  );
}
