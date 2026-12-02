"""
history_store/actions.py - HDR-4b: the corporate-action findings of a series. Each is a finding, never a repair: no finding changes a factor,
a price view, the canonical document or publication.

  CORPORATE_ACTION_UNACCOUNTED                 every written instrument, when events_completeness is PARTIAL or NONE (the contract's flag, A7)
  PAY_DATE_UNKNOWN                             a cash event whose pay_session is UNKNOWN (the contract's code)
  SPLIT_FACTOR_CROSSCHECK_DISAGREEMENT         cross-check 2: our split factor against provider_series["split"] (raw / split-adjusted)
  TOTAL_RETURN_FACTOR_CROSSCHECK_DISAGREEMENT  cross-check 3: our total-return factor against provider_series["all"] (raw / all-adjusted)
  COMBINED_CORPORATE_ACTION                    two or more factor-changing events of one instrument on one effective session (the product
                                               rule is applied unchanged)
  EVENT_OUTSIDE_SERIES                         a selected event excluded from the series (another provider, or an instrument the series does not
                                               write), counted per (instrument_id, provider)
A cross-check compares where both values exist, after both are rebased to 1.0 on their last common session (A6); it disagrees when
|ours / theirs - 1| > max(1e-5, 5e-7 / theirs). provider_series is None or {"split" and / or "all": {instrument_id: {session: ratio}}} with
finite positive numbers; any other form is PROVIDER_SERIES_INVALID. Findings are sorted by (code, instrument_id, session).
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional

from history_store.factors import CASH_TYPES, FACTOR_TYPES

CORPORATE_ACTION_UNACCOUNTED = "CORPORATE_ACTION_UNACCOUNTED"
PAY_DATE_UNKNOWN = "PAY_DATE_UNKNOWN"
SPLIT_FACTOR_CROSSCHECK_DISAGREEMENT = "SPLIT_FACTOR_CROSSCHECK_DISAGREEMENT"
TOTAL_RETURN_FACTOR_CROSSCHECK_DISAGREEMENT = "TOTAL_RETURN_FACTOR_CROSSCHECK_DISAGREEMENT"
COMBINED_CORPORATE_ACTION = "COMBINED_CORPORATE_ACTION"
EVENT_OUTSIDE_SERIES = "EVENT_OUTSIDE_SERIES"
CODES = (CORPORATE_ACTION_UNACCOUNTED, PAY_DATE_UNKNOWN, SPLIT_FACTOR_CROSSCHECK_DISAGREEMENT, TOTAL_RETURN_FACTOR_CROSSCHECK_DISAGREEMENT,
         COMBINED_CORPORATE_ACTION, EVENT_OUTSIDE_SERIES)
SERIES_KINDS = {"split": ("split", SPLIT_FACTOR_CROSSCHECK_DISAGREEMENT), "all": ("total_return", TOTAL_RETURN_FACTOR_CROSSCHECK_DISAGREEMENT)}
REL_TOLERANCE, ROUNDING = 1e-5, 5e-7


def provider_series_valid(ps) -> bool:
    """None, or a dict whose keys are among "split" and "all", each {instrument_id: {session: a finite positive number}}."""
    if ps is None:
        return True
    if not isinstance(ps, dict) or not set(ps) <= set(SERIES_KINDS):
        return False
    for series in ps.values():
        if not isinstance(series, dict):
            return False
        for iid, values in series.items():
            if not isinstance(iid, str) or not isinstance(values, dict):
                return False
            for s, v in values.items():
                if not isinstance(s, str) or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                    return False
    return True


def _finding(code: str, instrument_id: Optional[str], session: Optional[str], detail: str) -> dict:
    return {"code": code, "instrument_id": instrument_id, "session": session, "detail": detail}


def _crosscheck(findings: List[dict], factors: Dict[tuple, dict], part: str, code: str, theirs_all: dict) -> None:
    for iid in sorted(theirs_all):
        theirs = theirs_all[iid]
        ours = {s: f[part] for (i, s), f in factors.items() if i == iid and isinstance(f[part], float)}
        common = sorted(s for s in theirs if s in ours)
        if not common:
            continue
        last = common[-1]
        for s in common:
            o, t = ours[s] / ours[last], float(theirs[s]) / float(theirs[last])
            if abs(o / t - 1.0) > max(REL_TOLERANCE, ROUNDING / t):
                findings.append(_finding(code, iid, s, f"ours {o!r} theirs {t!r} (both rebased to 1.0 on {last})"))


def findings(*, written: Iterable[str], member_events: Iterable[dict], excluded_events: Iterable[dict], factors: Dict[tuple, dict],
             events_completeness: str, provider_series=None) -> List[dict]:
    """Every finding of a series. factors: {(instrument_id, session): {"split", "total_return"}}, the engine's factors (read, never
    changed); member_events / excluded_events: the selected events in and outside the series (contract_form.py)."""
    out: List[dict] = []
    written = sorted(set(written))
    if events_completeness != "COMPLETE":
        out += [_finding(CORPORATE_ACTION_UNACCOUNTED, iid, None, f"events_completeness {events_completeness}") for iid in written]
    member_events = list(member_events)
    for e in member_events:
        if e["type"] in CASH_TYPES and "pay_session" not in e["fields"]:
            out.append(_finding(PAY_DATE_UNKNOWN, e["instrument_id"], e["effective_session"], f"{e['type']} {e['provider_event_id']}"))
    same_day: Dict[tuple, List[str]] = {}
    for e in member_events:
        if e["type"] in FACTOR_TYPES:
            same_day.setdefault((e["instrument_id"], e["effective_session"]), []).append(f"{e['type']} {e['provider_event_id']}")
    for (iid, s), names in sorted(same_day.items()):
        if len(names) >= 2:
            out.append(_finding(COMBINED_CORPORATE_ACTION, iid, s, "; ".join(sorted(names)) + " (the product is applied unchanged)"))
    outside: Dict[tuple, int] = {}
    for e in excluded_events:
        outside[(e["instrument_id"], e["provider"])] = outside.get((e["instrument_id"], e["provider"]), 0) + 1
    for (iid, provider), n in sorted(outside.items()):
        out.append(_finding(EVENT_OUTSIDE_SERIES, iid, None, f"{n} event(s) of provider {provider} outside the series"))
    for name, (part, code) in sorted(SERIES_KINDS.items()):
        if provider_series is not None and name in provider_series:
            _crosscheck(out, factors, part, code, provider_series[name])
    out.sort(key=lambda f: (f["code"], f["instrument_id"] or "", f["session"] or "", f["detail"]))
    return out
