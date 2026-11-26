"""Market microstructure (Workstream B1): order books and hourly price history for the contracts the model reads.

Kalshi: one event call, then batched order books and batched hourly candlesticks per event.
Polymarket: one Gamma event call, then one batched CLOB order-book call (/books) per event, and the hourly history
(/prices-history) per contract, cached for 6 hours (volatility over a week barely moves in an hour).
Same public hosts as the price scrapers, no key. Only nomination and party-winner contracts priced at 1% or more
are fetched (the presidency market never feeds the model), so a run stays small and polite."""
from __future__ import annotations

import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Optional

from ..config_loader import sources_cfg
from .base import get_json, post_json, to_float, to_prob
from .records import MicroRecord, ScrapeResult

SOURCE_ID = "market_depth"
MARKETS = ("nom_d", "nom_r", "party")
MIN_PRICE = 0.01
# Depth counts resting size near the best price: within 20% of it, at least 1 cent (a fixed 5-cent band would count
# every resting order on a 2-cent long shot).
def band(best: float) -> float:
    return max(0.01, 0.2 * best)
HISTORY_HOURS = 7 * 24
HISTORY_CACHE_S = 6 * 3600


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def summarize(points: list[tuple[float, float]], now: float) -> dict:
    """Hourly (timestamp, price) points → 24-hour time-weighted price and realised daily volatility.

    TWAP: the mean of the hourly prices in the last 24 hours (hours without a quote carry the previous price).
    Volatility: standard deviation of hourly changes over the last 7 days, scaled to a day (× √24)."""
    pts = sorted((t, p) for t, p in points if p is not None and 0 <= p <= 1)
    if not pts:
        return {"twap_24h": None, "rv_daily": None, "n_points": 0, "last_point_at": None}
    # Forward-fill onto an hourly grid so quiet hours don't drop out of the average.
    start = max(pts[0][0], now - HISTORY_HOURS * 3600)
    grid, j, last = [], 0, None
    t = start
    while t <= now + 1:
        while j < len(pts) and pts[j][0] <= t:
            last = pts[j][1]
            j += 1
        if last is not None:
            grid.append((t, last))
        t += 3600
    day = [p for t_, p in grid if t_ > now - 86400]
    twap = sum(day) / len(day) if len(day) >= 6 else None
    diffs = [b[1] - a[1] for a, b in zip(grid, grid[1:])]
    rv = None
    if len(diffs) >= 24:
        m = sum(diffs) / len(diffs)
        rv = math.sqrt(sum((d - m) ** 2 for d in diffs) / (len(diffs) - 1)) * math.sqrt(24)
    return {"twap_24h": twap, "rv_daily": rv, "n_points": len(pts), "last_point_at": _iso(pts[-1][0])}


def depth(levels: list[tuple[float, float]], best: Optional[float]) -> Optional[float]:
    """Bid-side resting size within band() of the best bid (levels are (price, size))."""
    if best is None:
        return None
    return sum(s for p, s in levels if p >= best - band(best) - 1e-9)


# ───────────────────────── Kalshi ─────────────────────────

def _kalshi_book(ob: dict) -> tuple[list, list]:
    """Kalshi books list YES bids and NO bids. A NO bid at q is a YES ask at 1 − q."""
    book = ob.get("orderbook_fp") or ob.get("orderbook") or {}
    yes = [(to_prob(p), to_float(s)) for p, s in (book.get("yes_dollars") or [])]
    no = [(to_prob(p), to_float(s)) for p, s in (book.get("no_dollars") or [])]
    return [(p, s) for p, s in yes if p is not None and s], [(p, s) for p, s in no if p is not None and s]


def _kalshi_points(candles: list[dict]) -> list[tuple[float, float]]:
    out = []
    for c in candles:
        bid = to_prob((c.get("yes_bid") or {}).get("close_dollars"))
        ask = to_prob((c.get("yes_ask") or {}).get("close_dollars"))
        px = c.get("price") or {}
        if bid and ask and ask >= bid and ask - bid <= 0.10:
            p = (bid + ask) / 2
        else:
            p = to_prob(px.get("close_dollars")) or to_prob(px.get("previous_dollars"))
        if p is not None:
            out.append((float(c["end_period_ts"]), p))
    return out


def scrape_kalshi(now: float) -> list[MicroRecord]:
    cfg = sources_cfg()["kalshi"]
    base = cfg["base"]
    out: list[MicroRecord] = []
    for market in MARKETS:
        ticker = cfg["events"].get(market)
        if not ticker:
            continue
        ev = get_json(f"{base}/events/{ticker}", source_id=SOURCE_ID, params={"with_nested_markets": "true"})
        ms = []
        for m in (ev.get("event") or {}).get("markets") or ev.get("markets") or []:
            if (m.get("status") or "").lower() not in ("active", "open") or m.get("result"):
                continue
            bid, ask = to_prob(m.get("yes_bid_dollars")), to_prob(m.get("yes_ask_dollars"))
            last = to_prob(m.get("last_price_dollars"))
            ref = (bid + ask) / 2 if bid and ask else last
            if market != "party" and (ref or 0) < MIN_PRICE:
                continue
            ms.append(m)
        for i in range(0, len(ms), 20):
            chunk = ms[i:i + 20]
            tickers = [m["ticker"] for m in chunk]
            books = get_json(f"{base}/markets/orderbooks", source_id=SOURCE_ID, params={"tickers": tickers})
            by_t = {b.get("ticker"): b for b in books.get("orderbooks") or []}
            cs = get_json(f"{base}/markets/candlesticks", source_id=SOURCE_ID, params={
                "market_tickers": ",".join(tickers), "start_ts": int(now - HISTORY_HOURS * 3600), "end_ts": int(now),
                "period_interval": 60})
            by_c = {c.get("market_ticker") or c.get("ticker"): c.get("candlesticks") or [] for c in cs.get("markets") or []}
            for m in chunk:
                yes, no = _kalshi_book(by_t.get(m["ticker"], {}))
                best_bid = max((p for p, _ in yes), default=None)
                best_no = max((p for p, _ in no), default=None)
                summ = summarize(_kalshi_points(by_c.get(m["ticker"], [])), now)
                out.append(MicroRecord(
                    venue="kalshi", market=market, raw_name=(m.get("yes_sub_title") or m.get("title") or "").strip(),
                    contract=m["ticker"], bid=best_bid, ask=round(1 - best_no, 4) if best_no is not None else None,
                    # A NO bid at q is a YES ask at 1 − q: measure the ask side's band on the YES price.
                    bid_depth=depth(yes, best_bid),
                    ask_depth=(sum(s for p, s in no if 1 - p <= (1 - best_no) + band(1 - best_no) + 1e-9) if best_no is not None else None),
                    bid_size=to_float(m.get("yes_bid_size_fp")), ask_size=to_float(m.get("yes_ask_size_fp")), **summ))
    return out


# ───────────────────────── Polymarket ─────────────────────────

def _poly_levels(side: list[dict]) -> list[tuple[float, float]]:
    out = []
    for lv in side or []:
        p, s = to_prob(lv.get("price")), to_float(lv.get("size"))
        if p is not None and s:
            out.append((p, s))
    return out


def scrape_polymarket(now: float) -> list[MicroRecord]:
    cfg = sources_cfg()["polymarket"]
    clob = cfg.get("clob", "https://clob.polymarket.com")
    out: list[MicroRecord] = []
    for market in MARKETS:
        slug = cfg["events"].get(market)
        if not slug:
            continue
        evs = get_json(f"{cfg['base']}/events", source_id=SOURCE_ID, params={"slug": slug})
        ev = (evs or [{}])[0] if isinstance(evs, list) else evs
        picked = []
        for m in ev.get("markets") or []:
            if not m.get("active") or m.get("closed"):
                continue
            bid, ask = to_prob(m.get("bestBid")), to_prob(m.get("bestAsk"))
            try:
                ref = (bid + ask) / 2 if bid and ask else to_prob(json.loads(m.get("outcomePrices") or "[]")[0])
                token = json.loads(m.get("clobTokenIds") or "[]")[0]
            except (ValueError, IndexError, TypeError):
                continue
            if market != "party" and (ref or 0) < MIN_PRICE:
                continue
            picked.append((m, str(token)))
        books: dict[str, dict] = {}
        for i in range(0, len(picked), 50):
            for b in post_json(f"{clob}/books", [{"token_id": t} for _, t in picked[i:i + 50]], source_id=SOURCE_ID) or []:
                books[str(b.get("asset_id"))] = b
        for m, token in picked:
            book = books.get(token, {})
            bids, asks = _poly_levels(book.get("bids")), _poly_levels(book.get("asks"))
            best_bid = max((p for p, _ in bids), default=None)
            best_ask = min((p for p, _ in asks), default=None)
            hist = get_json(f"{clob}/prices-history", source_id=SOURCE_ID, cache_s=HISTORY_CACHE_S,
                            params={"market": token, "interval": "1w", "fidelity": 60})
            pts = [(float(h["t"]), to_prob(h.get("p"))) for h in hist.get("history") or []]
            summ = summarize(pts, now)
            ask_depth = sum(s for p, s in asks if p <= best_ask + band(best_ask) + 1e-9) if best_ask is not None else None
            out.append(MicroRecord(
                venue="polymarket", market=market, raw_name=(m.get("groupItemTitle") or m.get("question") or "").strip(),
                contract=token, bid=best_bid, ask=best_ask, bid_depth=depth(bids, best_bid), ask_depth=ask_depth,
                bid_size=next((s for p, s in bids if p == best_bid), None),
                ask_size=next((s for p, s in asks if p == best_ask), None), **summ))
    return out


def scrape() -> ScrapeResult:
    res = ScrapeResult(SOURCE_ID)
    now = time.time()
    errors = []
    venues = (("kalshi", scrape_kalshi), ("polymarket", scrape_polymarket))
    with ThreadPoolExecutor(max_workers=2) as ex:      # different hosts: run side by side
        futs = [(venue, ex.submit(fn, now)) for venue, fn in venues]
        for venue, f in futs:
            try:
                recs = f.result()
                res.records.extend(recs)
                res.meta[venue] = len(recs)
            except Exception as e:  # one venue failing keeps the other's numbers
                errors.append(f"{venue}: {type(e).__name__}")
    if errors and not res.records:
        raise RuntimeError("; ".join(errors))
    res.warnings.extend(f"{e} failed" for e in errors)
    return res
