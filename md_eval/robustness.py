"""md_eval/robustness.py - LF1 / R4-T4: reported robustness of one engine result. It REPORTS and never gates: report() returns one new dict, no
other md_eval module imports this one, and nothing here feeds back into a run, a ledger or the verdict (R-7: verdict.verdict gives the same
output before and after a report, and every result_sha256 / identity_sha256 stays the same).

  trade_r          R-1: trades paired from the result's fills (an ENTRY fill, then the EXIT fill of the same instrument) and its ledger_log (the
                   SELL entry's realised net P/L, both fills' costs included). R = net P/L / the risk at entry, entry shares x (entry price -
                   stop_raw); the stop is the ENTRY decision's stop_raw, or its PENDING_LEVELS_RESCALED level when a split was booked on the fill
                   session. The mean net R, and an ENTRY-DATE BLOCK BOOTSTRAP: the trades grouped by entry session, the groups (in session
                   order) resampled in blocks of geometric length with the given mean (Politis-Romano, wrapping) and the given seed; the
                   percentiles 5 / 50 / 95 of the resampled mean R and the sha256 of the draws. A trade with no positive risk at entry has no R
                   (NO_RISK); entries that never exit (OPEN_AT_END, CLOSED_BY_EVENT) and exits without an entry (EXIT_WITHOUT_ENTRY) are counted
  vs_control       R-2: strategy minus control, trade-level (the difference of the two mean net R) and daily (the daily return difference over
                   the same sessions: its mean and its stationary-bootstrap percentiles, md_eval.inference)
  vs_equal_weight  R-3: the abnormal return against the equal-weight universe (B4: a signals.EqualWeight run over the same sessions): the daily
                   return difference, its mean and its stationary-bootstrap percentiles
  drawdown         R-4: the maximum marked-to-market drawdown of rows[*].equity ((peak - equity) / peak), with exceeds_10pct and exceeds_15pct;
                   reported only
  concentration    R-5: the shares of positive P/L (the paired trades with net P/L > 0) by calendar year of the exit, by symbol (the
                   instrument_id: the result carries no symbol) and by sector (from the sector map the caller passes: instrument_id -> sector;
                   an instrument it does not name is UNKNOWN); each set of shares sums to 1 when the total positive P/L is > 0, otherwise the
                   field is None with a reason
R-6: no input is mutated: every input is deep-copied before it is read."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random
from typing import Dict, List, Mapping, Optional, Sequence

from md_eval import inference as IN
from md_eval import metrics as MT

ROBUSTNESS_VERSION = "md_eval_robustness_v1"
PERCENTILES = (5.0, 50.0, 95.0)


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _mean(xs) -> Optional[float]:
    return math.fsum(xs) / len(xs) if xs else None


def _sha256(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


def _percentile(srt: Sequence[float], q: float) -> float:
    """md_eval.inference's rule: the nearest rank on (n - 1)."""
    return srt[min(len(srt) - 1, max(0, int(math.floor(q / 100.0 * (len(srt) - 1) + 0.5))))]


def trades(result: dict):
    """([trade], {reason: count}): every ENTRY fill paired with the next EXIT fill of the same instrument and that exit's SELL ledger entry."""
    stops = {(d["session"], d["instrument_id"]): d.get("stop_raw") for d in result.get("decisions", []) if d.get("action") == "ENTRY"}
    rescaled = {(e["session"], e["instrument_id"]): (e.get("after") or [None])[0] for e in result.get("ledger_log", [])
                if e.get("kind") == "PENDING_LEVELS_RESCALED"}
    sells = {(e["session"], e["instrument_id"]): e for e in result.get("ledger_log", []) if e.get("kind") == "SELL"}
    still_open = {p["instrument_id"] for p in result.get("open_positions", [])}
    opened: Dict[str, dict] = {}
    out: List[dict] = []
    excluded: Dict[str, int] = {}

    def skip(reason):
        excluded[reason] = excluded.get(reason, 0) + 1
    for f in result.get("fills", []):
        iid = f["instrument_id"]
        if f["kind"] == "ENTRY":
            if iid in opened:
                skip("CLOSED_BY_EVENT")                      # held again: the earlier position left the book without an exit fill
            opened[iid] = f
            continue
        e = opened.pop(iid, None)
        if e is None:
            skip("EXIT_WITHOUT_ENTRY")                       # received shares (spin-off child, merger acquirer)
            continue
        sell = sells.get((f["session"], iid))
        if sell is None or not _num(sell.get("realised")):
            skip("NO_LEDGER_SELL")
            continue
        key = (e["session"], iid)
        stop = rescaled[key] if key in rescaled else stops.get((e["decision_session"], iid))
        risk = e["shares"] * (e["price"] - stop) if _num(stop) else None
        r = sell["realised"] / risk if risk is not None and risk > 0 else None
        if r is None:
            skip("NO_RISK")
        out.append({"instrument_id": iid, "entry_session": e["session"], "exit_session": f["session"], "shares": e["shares"],
                    "entry_price": e["price"], "stop_raw": stop, "net_pnl": float(sell["realised"]), "risk": risk, "r": r})
    for iid in sorted(opened):
        skip("OPEN_AT_END" if iid in still_open else "CLOSED_BY_EVENT")
    return out, dict(sorted(excluded.items()))


def _group_bootstrap(groups: List[List[float]], mean_block: float, resamples: int, seed: int) -> dict:
    rng = random.Random(int(seed))
    p, m = 1.0 / float(mean_block), len(groups)
    draws = []
    for _ in range(int(resamples)):
        k, vals = rng.randrange(m), []
        for _t in range(m):
            vals.extend(groups[k])
            k = rng.randrange(m) if rng.random() < p else (k + 1) % m
        draws.append(math.fsum(vals) / len(vals))
    srt = sorted(draws)
    return {"method": "ENTRY_DATE_BLOCK_BOOTSTRAP", "percentiles": {str(q): _percentile(srt, q) for q in PERCENTILES}, "mean_block": float(mean_block),
            "resamples": int(resamples), "seed": int(seed), "groups": m, "draws_sha256": _sha256(draws)}


def _trade_r(tr: List[dict], mean_block: float, resamples: int, seed: int) -> dict:
    with_r = [t for t in tr if t["r"] is not None]
    by_session: Dict[str, List[float]] = {}
    for t in with_r:
        by_session.setdefault(t["entry_session"], []).append(t["r"])
    groups = [by_session[s] for s in sorted(by_session)]
    boot = _group_bootstrap(groups, mean_block, resamples, seed) if len(groups) >= 2 else None
    return {"n_trades": len(with_r), "mean_net_r": _mean([t["r"] for t in with_r]), "interval": boot,
            "interval_reason": None if boot is not None else "FEWER_THAN_TWO_ENTRY_SESSIONS"}


def _daily(a: dict, b: dict, what: str, mean_block: float, resamples: int, seed: int) -> dict:
    sa, sb = [r["session"] for r in a.get("rows", [])], [r["session"] for r in b.get("rows", [])]
    if sa != sb:
        raise ValueError(f"{what}: the two results cover different sessions")
    ra, rb = MT.daily_returns([r["equity"] for r in a["rows"]]), MT.daily_returns([r["equity"] for r in b["rows"]])
    diffs = [x - y for x, y in zip(ra[1:], rb[1:])]
    boot = None
    if len(diffs) >= 2:
        bs = IN.stationary_bootstrap(diffs, mean_block, resamples, seed, percentiles=PERCENTILES)
        boot = {k: bs[k] for k in ("method", "percentiles", "mean_block", "resamples", "seed", "n")}
    return {"n_sessions": len(diffs), "mean_daily_difference": _mean(diffs), "interval": boot,
            "interval_reason": None if boot is not None else "FEWER_THAN_TWO_DAILY_DIFFERENCES"}


def _drawdown(rows: List[dict]) -> dict:
    if not rows:
        return {"max_drawdown": None, "peak_session": None, "trough_session": None, "exceeds_10pct": None, "exceeds_15pct": None, "reason": "NO_ROWS"}
    peak, peak_s, best, at = float(rows[0]["equity"]), rows[0]["session"], 0.0, (rows[0]["session"], rows[0]["session"])
    for r in rows:
        e = float(r["equity"])
        if e > peak:
            peak, peak_s = e, r["session"]
        dd = (peak - e) / peak if peak > 0 else 0.0
        if dd > best:
            best, at = dd, (peak_s, r["session"])
    return {"max_drawdown": best, "peak_session": at[0], "trough_session": at[1], "exceeds_10pct": best > 0.10, "exceeds_15pct": best > 0.15,
            "reason": None}


def _shares(pos: List[dict], key) -> Dict[str, float]:
    total, by = math.fsum(t["net_pnl"] for t in pos), {}
    for t in pos:
        by.setdefault(key(t), []).append(t["net_pnl"])
    return {k: math.fsum(v) / total for k, v in sorted(by.items())}


def _concentration(tr: List[dict], sectors: Optional[Mapping[str, str]]) -> dict:
    pos = [t for t in tr if t["net_pnl"] > 0]
    total = math.fsum(t["net_pnl"] for t in pos)
    if not total > 0:
        return {"total_positive_pnl": total, "by_year": None, "by_symbol": None, "by_sector": None, "reason": "NO_POSITIVE_PNL", "sector_reason": None}
    return {"total_positive_pnl": total, "by_year": _shares(pos, lambda t: t["exit_session"][:4]), "by_symbol": _shares(pos, lambda t: t["instrument_id"]),
            "by_sector": _shares(pos, lambda t: str(sectors.get(t["instrument_id"]) or "UNKNOWN")) if sectors is not None else None,
            "reason": None, "sector_reason": None if sectors is not None else "NO_SECTOR_MAP"}


def report(result: dict, *, control: Optional[dict] = None, universe: Optional[dict] = None, sectors: Optional[Mapping[str, str]] = None,
           seed: int = 0, resamples: int = 1000, mean_block: float = 5.0) -> dict:
    """The robustness report of `result` (an engine result). control: the control's result (R-2); universe: the equal-weight universe's result
    (R-3); sectors: instrument_id -> sector (R-5). Reported only: the caller's inputs are never changed and nothing reads the report back."""
    if not (isinstance(resamples, int) and resamples >= 1 and _num(mean_block) and mean_block >= 1):
        raise ValueError("the bootstrap needs resamples >= 1 (an int) and a mean block >= 1")
    result, control, universe = copy.deepcopy(result), copy.deepcopy(control), copy.deepcopy(universe)
    sectors = dict(sectors) if sectors is not None else None
    tr, excluded = trades(result)
    out = {"robustness_version": ROBUSTNESS_VERSION, "reports_only": True, "identity_sha256": result.get("identity_sha256"),
           "result_sha256": result.get("result_sha256"), "seed": int(seed), "resamples": int(resamples), "mean_block": float(mean_block),
           "trade_r": dict(_trade_r(tr, mean_block, resamples, seed), excluded=excluded)}
    if control is None:
        out["vs_control"] = {"status": "NOT_GIVEN"}
    else:
        mine, theirs = out["trade_r"]["mean_net_r"], _trade_r(trades(control)[0], mean_block, resamples, seed)["mean_net_r"]
        out["vs_control"] = {"status": "COMPUTED", "control_identity_sha256": control.get("identity_sha256"),
                             "trade_level_mean_net_r_difference": mine - theirs if mine is not None and theirs is not None else None,
                             "daily": _daily(result, control, "R-2", mean_block, resamples, seed)}
    if universe is None:
        out["vs_equal_weight"] = {"status": "NOT_GIVEN"}
    else:
        name = ((universe.get("identity") or {}).get("source") or {}).get("name")
        if name != "EQUAL_WEIGHT":
            raise ValueError(f"R-3 is against the equal-weight universe (signals.EqualWeight); got the source {name!r}")
        out["vs_equal_weight"] = dict(_daily(result, universe, "R-3", mean_block, resamples, seed), status="COMPUTED",
                                      universe_identity_sha256=universe.get("identity_sha256"))
    out["drawdown"] = _drawdown(result.get("rows", []))
    out["concentration"] = _concentration(tr, sectors)
    return out
