// Read-through cache for screen data. Coming back to a screen shows what was there last time straight away and
// quietly re-reads it, so page changes never blink through a placeholder; a placeholder only shows on first load.
import { useCallback, useEffect, useRef, useState } from "react";
import { EngineDown } from "./api";

const cache = new Map<string, unknown>();
/** Latest request number per key: only the newest request for a key may write the cache, so a slow answer from
 *  before a refresh can never overwrite a newer one. */
const latest = new Map<string, number>();

function message(e: unknown): string {
  if (e instanceof EngineDown) return "The forecast engine didn't answer.";
  return String((e as Error)?.message ?? e);
}

export interface ApiState<T> {
  /** Data for the current key (fresh, or cached while it re-reads). */
  data: T | null;
  /** With `keep`: what was on screen just before (another key's data), to leave there while this key loads for the
   *  first time. */
  previous: T | null;
  error: string | null;
  loading: boolean;
  reload: () => void;
}

export function useApi<T>(key: string | null, fetcher: () => Promise<T>, opts: { version?: string | number | null; keep?: boolean } = {}): ApiState<T> {
  const [state, setState] = useState<{ key: string | null; data: T | null; error: string | null }>(
    () => ({ key, data: key ? ((cache.get(key) as T | undefined) ?? null) : null, error: null }));
  const [nonce, setNonce] = useState(0);
  const f = useRef(fetcher);
  f.current = fetcher;
  useEffect(() => {
    if (!key) { setState({ key: null, data: null, error: null }); return; }
    let live = true;
    const n = (latest.get(key) ?? 0) + 1;
    latest.set(key, n);
    f.current()
      .then((d) => {
        if (latest.get(key) === n) cache.set(key, d);
        if (live) setState({ key, data: d, error: null });
      })
      .catch((e) => {
        if (live) setState((s) => ({ key, data: s.key === key ? s.data : ((cache.get(key) as T | undefined) ?? null), error: message(e) }));
      });
    return () => { live = false; };
  }, [key, opts.version, nonce]);
  const reload = useCallback(() => { setState((s) => ({ ...s, error: null })); setNonce((n) => n + 1); }, []);
  const current = state.key === key;
  const data = !key ? null : current ? state.data : ((cache.get(key) as T | undefined) ?? null);
  const error = current && data == null ? state.error : null;
  // What this hook last put on screen, whichever way it got there (fetched, or straight from the cache): going
  // A → B (cached) → C keeps B in place while C loads, never A.
  const shown = useRef<{ key: string; data: T } | null>(null);
  if (!key) shown.current = null;
  else if (data != null) shown.current = { key, data };
  const previous = key && data == null && !error && opts.keep && shown.current && shown.current.key !== key ? shown.current.data : null;
  return { data, previous, error, loading: !!key && data == null && !error, reload };
}
