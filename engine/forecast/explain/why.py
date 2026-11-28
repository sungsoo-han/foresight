"""Verdicts and "why they could win / lose" bullets (spec 7.2): rank each candidate's drivers by contribution,
fill templates, and pick the verdict from ordered rules. Every bullet carries the ID of the input it came from."""
from __future__ import annotations

from typing import Any, Optional

from ..api.schemas import Bullet
from .text import fill, ordinal, pct_txt, pts, rule, templates


def _party_word(p: str) -> str:
    return {"D": "Democratic", "R": "Republican", "I": "Independent / third-party"}.get(p, p)


def bullets(cid: str, inputs: dict, details: dict, profile: Optional[dict], board_row: Optional[dict],
            moves_since: Optional[dict], ref_date: Optional[str] = None) -> tuple[list[Bullet], list[Bullet], str]:
    T = templates()
    cand = inputs["candidates"].get(cid)
    if cand is None:
        return [], [], T["verdict_rules"][-1]["text"]
    party = cand["party"]
    pw = _party_word(party)
    C = ((inputs.get("nomination") or {}).get(party) or {}).get("candidates") or {}
    me = C.get(cid, {})
    det = details.get("candidates", {}).get(cid, {})
    drivers: dict[str, float] = dict(det.get("drivers", {}))
    e = det.get("electability") or 0.0
    if abs(e) >= 0.5:
        drivers["h2h"] = e / 10          # points → score-ish scale, only for ordering
    flags = (profile or {}).get("flags") or {}

    def poll_rival() -> tuple[Optional[str], Optional[float]]:
        leader = det.get("poll_leader")
        if leader and leader != cid and C.get(leader, {}).get("poll"):
            return inputs["candidates"][leader]["short"], C[leader]["poll"]["value"]
        return None, None

    def win_text(k: str) -> Optional[str]:
        w = T["win"]
        if k == "market":
            r = det.get("market_rank_in_party")
            if me.get("market_raw") is None:
                return None
            if party == "I":
                return fill(w["market_pres_ind"], value=pct_txt(me["market_raw"]))
            if r == 1:
                return fill(w["market_lead"], party=pw, value=pct_txt(me["market_raw"]))
            return fill(w["market_good"], party=pw, value=pct_txt(me["market_raw"]), rank=ordinal(r))
        if k == "polls":
            r = det.get("poll_rank_in_party")
            v = (me.get("poll") or {}).get("value")
            if v is None:
                return None
            return fill(w["poll_lead"] if r == 1 else w["poll_good"], party=pw, value=f"{v:.1f}", rank=ordinal(r))
        if k == "endorsements":
            n = me.get("endorsement_count") or 0
            if n >= 2:
                return fill(w["endorsements"], count=n, top_endorser=me.get("top_endorser"))
            return fill(w["endorsements_one"], top_endorser=me.get("top_endorser")) if n == 1 else None
        if k == "favorability":
            fv = me.get("favorability")
            return fill(w["favorability"], party=pw, value=f"{fv:.0f}") if fv is not None and fv > 0 else None
        if k == "structural":
            sf = me.get("structural_flags") or {}
            if sf.get("sitting_vp"):
                return w["structural_vp"]
            if sf.get("backed_by_sitting_president"):
                return w["structural_backed"]
            if sf.get("former_nominee"):
                return w["former_nominee"]
            if sf.get("prior_runner_up"):
                return w["prior_runner_up"]
            return None
        if k == "early_states":
            v = me.get("early_states")
            return fill(w["early_states"], value=f"{v:.0f}", rank=ordinal(det.get("early_rank"))) if v is not None else None
        if k == "money":
            return fill(w["donors"], party=pw) if det.get("money_rank") == 1 else None
        if k == "h2h":
            return fill(w["h2h_strong"], value=pts(e)) if e > 0 else None
        return None

    def lose_text(k: str) -> Optional[str]:
        l = T["lose"]
        if k == "market":
            if me.get("market_raw") is None:
                return None
            if party == "I":
                return fill(l["market_low_ind"], value=pct_txt(me.get("market_raw")))
            return fill(l["market_low"], party=pw, value=pct_txt(me.get("market_raw")))
        if k == "polls":
            if party == "I":
                return None
            v = (me.get("poll") or {}).get("value")
            if v is None:
                return l["no_polls"]
            rival, rv = poll_rival()
            return fill(l["poll_trail"], rival=rival, party=pw, value=f"{v:.1f}", rival_value=f"{rv:.1f}" if rv else None)
        if k == "endorsements":
            rivals = [x.get("endorsement_count") or 0 for i, x in C.items() if i != cid]
            best = max(rivals) if rivals else 0
            return fill(l["no_endorse"], rival_count=best) if (me.get("endorsement_count") or 0) == 0 and best > 0 else None
        if k == "favorability":
            u = me.get("unfavorable")
            return fill(l["fav_ceiling"], value=f"{u:.0f}", party=pw) if u is not None and u >= 25 else None
        if k == "h2h":
            return fill(l["h2h_weak"], value=pts(e)) if e < 0 else None
        return None

    pos = sorted([k for k, v in drivers.items() if v > 0.01], key=lambda k: -drivers[k])
    neg = sorted([k for k, v in drivers.items() if v < -0.01], key=lambda k: drivers[k])
    win: list[Bullet] = []
    lose: list[Bullet] = []
    for k in pos:
        t = win_text(k)
        if t and len(win) < 3:
            win.append(Bullet(text=t, input_id=k))
    win = win[:3]
    # Hand-written facts from the profile (flags), and market momentum since the reference date.
    def add(lst: list, text: Optional[str], input_id: str) -> None:
        if text and len(lst) < 3 and all(b.text != text for b in lst):    # skipped templates never take a slot
            lst.append(Bullet(text=text, input_id=input_id))

    since = (board_row or {}).get("since")
    date_txt = None
    if ref_date:
        from datetime import date as _date
        try:
            dd = _date.fromisoformat(str(ref_date)[:10])
            date_txt = f"{dd:%b} {dd.day}"
        except ValueError:
            date_txt = None
    if moves_since and since is not None:
        vals = [v for v in moves_since.values() if isinstance(v, (int, float))]
        if vals and since == max(vals) and since >= 0.01:
            add(win, fill(T["win"]["market_rise"], change=pts(since * 100), date=date_txt), "since")
        if vals and since == min(vals) and since <= -0.01:
            add(lose, fill(T["lose"]["market_drop"], change=pts(since * 100), date=date_txt), "since")
    if flags.get("won_swing_state"):
        add(win, fill(T["win"]["swing_state"], state=flags["won_swing_state"]), "profile")
    nr = me.get("name_recognition")
    if nr is not None and nr <= 0.70:          # 30%+ of their own party have no opinion of them yet
        add(lose, fill(T["lose"]["name_recog"], value=f"{(1 - nr) * 100:.0f}", party=pw), "favorability")
    for k in neg:
        add(lose, lose_text(k), k)
    if flags.get("never_national_campaign"):
        add(lose, T["lose"]["no_national"], "profile")
    if party == "I" and me.get("market_raw") is not None and not win:
        add(win, fill(T["win"]["market_pres_ind"], value=pct_txt(me["market_raw"])), "market")
    if party == "I":
        add(lose, T["lose"]["third_party_hurdle"], "party")
    if cand.get("status") in ("declined", "withdrawn"):
        lose.insert(0, Bullet(text=T["lose"]["declined"], input_id="status"))
    if board_row and "model_market_disagree" in (board_row.get("flags") or []) and len(lose) < 3:
        mk, md = board_row.get("market_avg"), (board_row.get("p_pres") or {}).get("median")
        if mk is not None and md is not None:
            key = "disagree_low" if mk > md else "disagree_high"
            add(lose, fill(T["lose"][key], market=pct_txt(mk), model=pct_txt(md)), "market")
    win = [b for b in win if b.text][:3]
    lose = [b for b in lose if b.text][:3]

    ctx: dict[str, Any] = {
        "rank": det.get("rank"), "status": cand.get("status"), "provisional": bool(cand.get("provisional")),
        "name_recognition": nr, "structural_vp": bool((me.get("structural_flags") or {}).get("sitting_vp")),
        "poll_rank_in_party": det.get("poll_rank_in_party"), "market_rank_in_party": det.get("market_rank_in_party"),
    }
    verdict = T["verdict_rules"][-1]["text"]
    for r in T["verdict_rules"]:
        if rule(r["when"], ctx):
            v = fill(r["text"], party=pw) if "{" in r["text"] else r["text"]
            if v:
                verdict = v
                break
    try:
        from .verdict import verdict as dynamic_verdict
        verdict = dynamic_verdict(cid, inputs, details, ref_date) or verdict
    except Exception:  # the fixed tiers above stay as the fallback
        pass
    return win, lose, verdict
