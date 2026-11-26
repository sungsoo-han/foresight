"""Shared polite fetching: on-disk cache, per-host rate limits, retries with backoff, honest User-Agent,
and saving failed responses to cache/failed/ for debugging (spec 4.3, rule 10)."""
from __future__ import annotations

import hashlib
import re
import threading
import time
from datetime import datetime, timezone
from http.cookiejar import DefaultCookiePolicy
from typing import Any, Optional
from urllib.parse import urlparse

import requests
import requests_cache

from ..config_loader import api_key, settings
from ..paths import cache_dir


_SECRET = re.compile(r"((?:api_?key|key|token|access_token)=)[^&\s'\"]+", re.I)


def redact(s: str) -> str:
    """Strip API keys from URLs and error text before they are logged, saved or returned (QC Phase 2 #4)."""
    return _SECRET.sub(r"\1***", s)


class FetchError(Exception):
    def __init__(self, msg: str, status: Optional[int] = None):
        super().__init__(redact(msg))
        self.status = status


class LayoutChanged(Exception):
    """A scraper that used to return N records now returns fewer than half: treat as failed."""


class _HostGate:
    """At most one in-flight request per host, with a minimum gap between them."""

    def __init__(self) -> None:
        self._locks: dict[str, threading.Lock] = {}
        self._last: dict[str, float] = {}
        self._guard = threading.Lock()

    def lock(self, host: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(host, threading.Lock())

    def wait(self, host: str, gap: float) -> None:
        last = self._last.get(host)
        if last is not None:
            delta = time.monotonic() - last
            if delta < gap:
                time.sleep(gap - delta)

    def mark(self, host: str) -> None:
        self._last[host] = time.monotonic()


_gate = _HostGate()
_session_lock = threading.Lock()
_sessions: dict[str, requests_cache.CachedSession] = {}
SLEEP = time.sleep  # patched in tests


def _session() -> requests_cache.CachedSession:
    key = str(cache_dir())
    with _session_lock:
        s = _sessions.get(key)
        if s is None:
            s = requests_cache.CachedSession(
                str(cache_dir() / "http_cache"), backend="sqlite", expire_after=0,
                allowable_codes=(200,), stale_if_error=False,
            )
            s.headers["User-Agent"] = user_agent()
            # No cookies, ever. Wikipedia answers with "Vary: Cookie" and sets tracking cookies, so a session that
            # kept them never matched its own cached pages again and re-fetched everything on every run.
            s.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))
            _sessions[key] = s
        return s


def contact() -> Optional[str]:
    """Optional contact (URL or email) for the User-Agent, from FORESIGHT_CONTACT in the env or keys.env, never the repo.
    Wikimedia allows far more requests per minute from clients that name a contact."""
    c = (api_key("FORESIGHT_CONTACT") or "").strip()
    return c or None


def user_agent() -> str:
    ua = settings()["user_agent"]
    c = contact()
    return f"{ua[:-1]}; {c})" if c and ua.endswith(")") else (f"{ua} ({c})" if c else ua)


def min_gap(host: str) -> float:
    h = settings()["http"]
    if host in h.get("api_hosts", []):
        return float(h["min_gap_s_api"])
    if contact() and host in h.get("host_gaps_with_contact", {}):
        return float(h["host_gaps_with_contact"][host])
    return float(h.get("host_gaps", {}).get(host, h["min_gap_s_default"]))


def save_failed(source_id: str, url: str, body: bytes | str, note: str = "") -> None:
    d = cache_dir() / "failed"
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    h = hashlib.sha1(url.encode()).hexdigest()[:8]
    data = body.encode() if isinstance(body, str) else (body or b"")
    (d / f"{source_id}_{ts}_{h}.txt").write_bytes(f"URL: {redact(url)}\nNOTE: {redact(note)}\n\n".encode() + data[:2_000_000])


def fetch(url: str, *, source_id: str, params: Optional[dict] = None, cache_s: float = 0,
          headers: Optional[dict] = None, expect_json: bool = False, retries: Optional[list] = None,
          timeout: Optional[float] = None) -> requests.Response:
    """GET with cache (cache_s seconds; 0 = always re-fetch), per-host gap, 15 s timeout,
    3 retries (2 s, 6 s, 18 s) on network errors or 5xx/429, none on other 4xx."""
    cfg = settings()["http"]
    host = urlparse(url).netloc
    sess = _session()
    backoffs = list(cfg["retries"] if retries is None else retries)
    tmo = timeout or cfg["timeout_s"]
    attempt = 0
    while True:
        lock = _gate.lock(host)
        with lock:
            # Cached hits don't touch the network, so they skip the gap.
            if cache_s > 0:
                try:
                    r = sess.get(url, params=params, headers=headers, timeout=tmo,
                                 expire_after=cache_s, only_if_cached=True)
                    if r.status_code == 200 and getattr(r, "from_cache", False):
                        return r
                except requests.RequestException:
                    pass
            _gate.wait(host, min_gap(host))
            try:
                r = sess.get(url, params=params, headers=headers, timeout=tmo,
                             expire_after=cache_s if cache_s > 0 else 0)
                err: Optional[Exception] = None
            except requests.RequestException as e:
                r, err = None, e
            finally:
                _gate.mark(host)
        if err is None and r is not None:
            if r.status_code < 400:
                if expect_json:
                    try:
                        r.json()
                    except ValueError:
                        save_failed(source_id, r.url, r.content, "invalid JSON")
                        raise FetchError(f"invalid JSON from {host}", r.status_code)
                return r
            retryable = r.status_code >= 500 or r.status_code == 429
            if not retryable or attempt >= len(backoffs):
                save_failed(source_id, r.url, r.content, f"HTTP {r.status_code}")
                raise FetchError(f"HTTP {r.status_code} from {host}", r.status_code)
        elif attempt >= len(backoffs):
            raise FetchError(f"{type(err).__name__}: {err}"[:300])
        SLEEP(backoffs[attempt])
        attempt += 1


def get_json(url: str, **kw: Any) -> Any:
    return fetch(url, expect_json=True, **kw).json()


def post_json(url: str, body: Any, *, source_id: str, timeout: Optional[float] = None) -> Any:
    """POST a JSON body (batch endpoints) under the same per-host gap; never cached, one retry on 5xx/429."""
    host = urlparse(url).netloc
    for attempt in range(2):
        with _gate.lock(host):
            _gate.wait(host, min_gap(host))
            try:
                r = _session().post(url, json=body, timeout=timeout or settings()["http"]["timeout_s"])
            finally:
                _gate.mark(host)
        if r.status_code < 400:
            return r.json()
        if attempt == 0 and (r.status_code >= 500 or r.status_code == 429):
            SLEEP(5)
            continue
        save_failed(source_id, url, r.content, f"HTTP {r.status_code}")
        raise FetchError(f"HTTP {r.status_code} from {host}", r.status_code)


def get_mediawiki(url: str, **kw: Any) -> Any:
    """get_json for the MediaWiki/Wikidata action API, which reports errors (rate limits, bad titles) as HTTP 200
    with an "error" object. Those are dropped from the cache and raised, so they never pass for real (empty) data."""
    r = fetch(url, expect_json=True, **kw)
    d = r.json()
    if isinstance(d, dict) and d.get("error"):
        try:
            _session().cache.delete(requests=[r.request])
        except Exception:      # noqa: BLE001  (an uncached response has nothing to delete)
            pass
        code = (d["error"] or {}).get("code", "error") if isinstance(d["error"], dict) else "error"
        raise FetchError(f"MediaWiki error from {urlparse(url).netloc}: {code}")
    return d


def to_prob(v: Any, cents: bool = False) -> Optional[float]:
    """Price → 0–1 float. Dollar strings/floats ("0.17") by default; cents=True for integer-cent fields (17)."""
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f / 100.0 if cents else f


def to_float(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
