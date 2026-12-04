"""
history_store/factors.py - HDR-4b: the factor engine (contract v1 section 3.2, HDC1:84), cumulative backwards from adjustment_as_of.

factor(d) is the product of the ratio-equivalents of the qualifying events with effective session in (d, adjustment_as_of]; it is 1.0 on
and after the last one. The ratio-equivalents:
  SPLIT, REVERSE_SPLIT, STOCK_DIVIDEND  its ratio (new shares per old share)                         -> the split part
  CASH_DIVIDEND, SPECIAL_DIVIDEND       raw_close(e-1) / (raw_close(e-1) - cash_amount)              -> the distribution part
  SPIN_OFF                              the same with D = child_ratio x the child's raw close on e  -> the distribution part
                                        (the child must be an instrument of the same series with a valid bar on e)
split_factor = the split part; total_return_factor = the split part x the distribution part.
e-1 is the previous port session. If it has no valid bar, or is before the instrument's first bar, that event's distribution part is
UNAVAILABLE (PREVIOUS_CLOSE_UNAVAILABLE), so total_return_factor is UNAVAILABLE on every session before e; cash_amount >= raw_close(e-1)
gives DISTRIBUTION_NOT_BELOW_CLOSE, a spin-off child without its close on e SPIN_OFF_CHILD_UNAVAILABLE, in the same way. SYMBOL_CHANGE,
MERGER, DELISTING and TICKER_REUSE change no factor. Products are taken in ascending effective-session order, starting from 1.0.
The inputs are only the written (valid) bars of a bound build's series and the series' member events (contract_form.py); nothing else.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Tuple

SHARE_TYPES = ("SPLIT", "REVERSE_SPLIT", "STOCK_DIVIDEND")
CASH_TYPES = ("CASH_DIVIDEND", "SPECIAL_DIVIDEND")
DISTRIBUTION_TYPES = CASH_TYPES + ("SPIN_OFF",)
FACTOR_TYPES = SHARE_TYPES + DISTRIBUTION_TYPES
PREVIOUS_CLOSE_UNAVAILABLE = "PREVIOUS_CLOSE_UNAVAILABLE"
DISTRIBUTION_NOT_BELOW_CLOSE = "DISTRIBUTION_NOT_BELOW_CLOSE"
SPIN_OFF_CHILD_UNAVAILABLE = "SPIN_OFF_CHILD_UNAVAILABLE"


def unavailable(reason: str) -> dict:
    return {"status": "UNAVAILABLE", "reason": reason}


def _parts(iid: str, first: str, events: List[dict], closes: Dict[tuple, float], calendar, adjustment_as_of: str) -> List[tuple]:
    """[(effective_session, "split" | "distribution", ratio-equivalent or an UNAVAILABLE object)] of one instrument, ascending."""
    out = []
    for e in sorted(events, key=lambda x: (x["effective_session"], x["type"], x.get("provider_event_id", ""))):
        s, f = e["effective_session"], e["fields"]
        if e["type"] not in FACTOR_TYPES or not first < s <= adjustment_as_of:
            continue                                                       # no written session d < s, or after adjustment_as_of
        if e["type"] in SHARE_TYPES:
            out.append((s, "split", float(f["ratio"])))
            continue
        if e["type"] == "SPIN_OFF":
            child = closes.get((f["child_instrument_id"], s))
            if child is None:
                out.append((s, "distribution", unavailable(SPIN_OFF_CHILD_UNAVAILABLE)))
                continue
            amount = float(f["child_ratio"]) * child
        else:
            amount = float(f["cash_amount"])
        days = calendar.sessions(first, s)
        prev = days[-2] if len(days) >= 2 and days[-1] == s else None      # e-1: the previous port session, not before the first bar
        pc = closes.get((iid, prev)) if prev else None
        if pc is None:
            out.append((s, "distribution", unavailable(PREVIOUS_CLOSE_UNAVAILABLE)))
        elif amount >= pc:
            out.append((s, "distribution", unavailable(DISTRIBUTION_NOT_BELOW_CLOSE)))
        else:
            out.append((s, "distribution", pc / (pc - amount)))
    return out


def compute(bars: Iterable[dict], events: Iterable[dict], calendar, adjustment_as_of) -> Dict[Tuple[str, str], tuple]:
    """{(instrument_id, session): (split_factor, total_return_factor)} for every bar given; a factor is a float or an UNAVAILABLE object.

    bars: the series' written bars {instrument_id, session, close}; events: its member events {instrument_id, type, effective_session,
    provider_event_id, fields}; calendar: the guarded port (its sessions()); adjustment_as_of: the last written bar session."""
    closes = {(b["instrument_id"], b["session"]): float(b["close"]) for b in bars}
    sessions: Dict[str, List[str]] = {}
    for iid, s in sorted(closes):
        sessions.setdefault(iid, []).append(s)
    by_inst: Dict[str, List[dict]] = {}
    for e in events:
        by_inst.setdefault(e["instrument_id"], []).append(e)
    out = {}
    for iid, days in sessions.items():
        parts = _parts(iid, days[0], by_inst.get(iid, []), closes, calendar, adjustment_as_of)
        for d in days:
            split, dist = 1.0, 1.0
            for s, part, v in parts:
                if d >= s:
                    continue                                               # only events with effective session in (d, adjustment_as_of]
                if part == "split":
                    split *= v
                elif isinstance(v, dict):
                    dist = dist if isinstance(dist, dict) else v
                elif not isinstance(dist, dict):
                    dist *= v
            out[(iid, d)] = (split, split * dist if not isinstance(dist, dict) else dist)
    return out
