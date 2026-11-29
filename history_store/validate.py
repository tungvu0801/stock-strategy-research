"""
history_store/validate.py - HDR-4a: the validation record over a build's selected rows.

Gaps (contract v1 section 3.2): for each series (provider, feed, instrument), every calendar session between its first and last bar row that
has no valid bar is a typed gap, never filled, interpolated or carried forward (SD-9): REMOVED_INVALID (a bar that fails a sanity rule:
removed from the build, never repaired), HALT, SUSPENDED or UNKNOWN (a row the provider sent with that status), or NO_BAR (no row at all).

Codes: the contract's (HDC1:156-174; POSSIBLE_DELISTING is the v2 amendment's A5), one to one, no new code:
  BLOCK  DUPLICATE_KEY            two different contents for one natural key at its latest retrieved_at at or before T
         NON_CALENDAR_SESSION     a bar row or an event on a covered day that is not a session
         CALENDAR_NOT_COVERED     a bar row or an event outside the calendar's coverage
         TICKER_REUSE_COLLISION   two instruments share a symbol at one session
         MANIFEST_HASH_MISMATCH   two different anchors (seals) for one archive dataset across the ingested archives
  WARN   GAP_2_OR_MORE_SESSIONS   a run of 2 or more consecutive gap sessions
         DAY_JUMP_UNCLASSIFIED    a raw close-to-close move strictly over 25 % between consecutive valid bars, with no event at that session
         POSSIBLE_DELISTING       a series whose last valid bar is before the build's last one, with no DELISTING event
Not computed in HDR-4a (no factors, no known_at column, no cross-check series): KNOWN_AT_MISMATCH, the two FACTOR codes,
SPLIT_SERIES_MISSING, CALENDAR_CROSSCHECK_DISAGREEMENT, TZDATA_UNAVAILABLE, and the contract's other WARN codes.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, Sequence, Tuple

BLOCK, WARN, CLEAN = "BLOCK", "WARN", "CLEAN"
DUPLICATE_KEY = "DUPLICATE_KEY"
NON_CALENDAR_SESSION = "NON_CALENDAR_SESSION"
CALENDAR_NOT_COVERED = "CALENDAR_NOT_COVERED"
TICKER_REUSE_COLLISION = "TICKER_REUSE_COLLISION"
MANIFEST_HASH_MISMATCH = "MANIFEST_HASH_MISMATCH"
BLOCK_CODES = (DUPLICATE_KEY, NON_CALENDAR_SESSION, CALENDAR_NOT_COVERED, TICKER_REUSE_COLLISION, MANIFEST_HASH_MISMATCH)
GAP_2_OR_MORE_SESSIONS = "GAP_2_OR_MORE_SESSIONS"
DAY_JUMP_UNCLASSIFIED = "DAY_JUMP_UNCLASSIFIED"
POSSIBLE_DELISTING = "POSSIBLE_DELISTING"
WARN_CODES = (GAP_2_OR_MORE_SESSIONS, DAY_JUMP_UNCLASSIFIED, POSSIBLE_DELISTING)
GAP_REASONS = ("NO_BAR", "HALT", "SUSPENDED", "REMOVED_INVALID", "UNKNOWN")
DAY_JUMP_THRESHOLD = 0.25          # a raw close-to-close move strictly over 25 %
GAP_WARN_SESSIONS = 2              # a run of 2 or more gap sessions
GAP_FIELDS = ("provider", "feed", "instrument_id", "session", "reason")
VALUES = ("open", "high", "low", "close", "volume")


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def sane(bar: dict) -> bool:
    """Contract v1 section 3.2: prices finite and > 0, volume finite and >= 0, low <= min(open, close) and high >= max(open, close)."""
    o, h, low, c, v = (bar.get(k) for k in VALUES)
    if not all(_finite(x) for x in (o, h, low, c, v)):
        return False
    return min(o, h, low, c) > 0 and v >= 0 and low <= min(o, c) and h >= max(o, c)


def _reason(level: str, code: str, instrument_id, session, detail: str) -> dict:
    return {"level": level, "code": code, "instrument_id": instrument_id, "session": session, "detail": detail}


def validate(bars: Sequence[dict], events: Sequence[dict], calendar, *, duplicates: Iterable[Tuple[str, str, str]] = (),
             anchor_conflicts: Iterable[str] = ()) -> dict:
    """The validation record of a build over its selected rows.

    bars: one dict per selected bar row (provider, feed, instrument_id, session, symbol, status, open, high, low, close, volume);
    events: one dict per selected event (instrument_id, type, effective_session, provider_event_id, provider, fields);
    calendar: the guarded calendar port; duplicates: (instrument_id, session, detail) of every natural key with two contents at its
    latest retrieved_at; anchor_conflicts: the dataset ids with two different anchors.
    Returns {status, reasons, gaps, bars (the valid bars: the build's bars), events}, each list in a fixed order."""
    reasons = [_reason(BLOCK, DUPLICATE_KEY, iid, s, d) for iid, s, d in duplicates]
    reasons += [_reason(BLOCK, MANIFEST_HASH_MISMATCH, None, None, f"dataset {did} has two different anchors") for did in anchor_conflicts]

    def placed(day: str, iid: str, what: str) -> bool:
        code = CALENDAR_NOT_COVERED if not calendar.covered(day) else (None if calendar.is_session(day) else NON_CALENDAR_SESSION)
        if code:
            reasons.append(_reason(BLOCK, code, iid, day, what))
        return code is None

    series: Dict[tuple, Dict[str, dict]] = {}
    for b in bars:
        if placed(b["session"], b["instrument_id"], f"bar row {b['provider']}/{b['feed']}"):
            series.setdefault((b["provider"], b["feed"], b["instrument_id"]), {})[b["session"]] = b
    event_days: Dict[str, set] = {}
    delisted = set()
    for e in events:
        if placed(e["effective_session"], e["instrument_id"], f"event {e['type']} {e['provider_event_id']}"):
            event_days.setdefault(e["instrument_id"], set()).add(e["effective_session"])
            if e["type"] == "DELISTING":
                delisted.add(e["instrument_id"])
    users: Dict[tuple, set] = {}
    for (_provider, _feed, iid), rows in series.items():
        for s, r in rows.items():
            users.setdefault((r["symbol"], s), set()).add(iid)
    for (symbol, s), iids in sorted(users.items()):
        if len(iids) > 1:
            reasons.append(_reason(BLOCK, TICKER_REUSE_COLLISION, None, s, f"symbol {symbol} names {sorted(iids)}"))
    out_bars, gaps, last_valid = [], [], {}
    for skey in sorted(series):
        rows = series[skey]
        bar_days = sorted(s for s, r in rows.items() if r["status"] == "BAR")
        if not bar_days:
            continue
        prev, run = None, []
        for s in calendar.sessions(bar_days[0], bar_days[-1]) + [None]:
            r = rows.get(s) if s is not None else None
            if s is not None and not (r is not None and r["status"] == "BAR" and sane(r)):
                reason = "NO_BAR" if r is None else ("REMOVED_INVALID" if r["status"] == "BAR" else r["status"])
                gaps.append(dict(zip(GAP_FIELDS, (*skey, s, reason))))
                run.append(s)
                continue
            if len(run) >= GAP_WARN_SESSIONS:
                reasons.append(_reason(WARN, GAP_2_OR_MORE_SESSIONS, skey[2], run[0], f"{len(run)} sessions {run[0]}..{run[-1]}"))
            run = []
            if s is None:
                break
            if prev is not None and abs(r["close"] / prev["close"] - 1.0) > DAY_JUMP_THRESHOLD and s not in event_days.get(skey[2], ()):
                reasons.append(_reason(WARN, DAY_JUMP_UNCLASSIFIED, skey[2], s, f"raw close {prev['close']!r} -> {r['close']!r}"))
            out_bars.append(r)
            prev = r
        if prev is not None:
            last_valid[skey] = prev["session"]
    end = max(last_valid.values(), default=None)
    for skey, last in sorted(last_valid.items()):
        if last < end and skey[2] not in delisted:
            reasons.append(_reason(WARN, POSSIBLE_DELISTING, skey[2], last, f"no bar after {last} up to {end} and no DELISTING event"))
    reasons.sort(key=lambda x: (x["level"], x["code"], x["instrument_id"] or "", x["session"] or "", x["detail"]))
    status = BLOCK if any(x["level"] == BLOCK for x in reasons) else (WARN if reasons else CLEAN)
    return {"status": status, "reasons": reasons, "gaps": gaps, "bars": out_bars,
            "events": sorted(events, key=lambda e: (e["instrument_id"], e["type"], e["effective_session"], e["provider_event_id"]))}
