"""
history_store/increment.py - M-P (PAR1 part 1, PAR1_DATA_PACKAGE.md): the pure next-window planner of incremental ingestion.

  store_view(store, *, provider, feed, as_of)
                               -> {instrument_id: the last stored session with status BAR} of that one provider and feed, as known at `as_of`;
                                  reads the store, never writes it. Per instrument and session it takes the latest bar observation with
                                  retrieved_at <= as_of, by the rule of builds.select, so neither the ingest order nor a later retrieval
                                  changes the view. Two different contents at the same latest time: the session does not count as stored. The
                                  status is that of the bars row with the chosen content (a bar last observed as HALT is not a stored BAR)
  next_window(store_view, *, instruments, last_completed_session, overlap_sessions, calendar, as_of)
                               -> a plan dict {"format": PLAN_FORMAT, "as_of", "last_completed_session", "overlap_sessions", "calendar":
                                  {"version", "sha256"}, "windows": {instrument_id: {"first_session", "last_session"} or NOTHING_DUE}}; per
                                  instrument [max(first_session, last_stored - overlap + 1 session), last_completed_session] (instruments:
                                  {instrument_id: first_session}, e.g. the boundary's). The overlap re-reads the last `overlap_sessions` stored
                                  sessions, so a late correction lands as a revision. It refuses (IncrementRefused) a first_session that is not
                                  a real YYYY-MM-DD date (FIRST_SESSION_INVALID, for every instrument, before any comparison), a window with a
                                  calendar day the calendar does not cover (CALENDAR_NOT_COVERED) or a last_completed_session that has not
                                  closed by as_of (INCOMPLETE_SESSION). `as_of` is passed in: the module reads no clock.
Pure: no clock, no network, no store write; it never fetches. The fetch stays in the HDR-D-16 tool, under HDR-D-25 and backfill NO-GO.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, Optional

from history_store.archive import utc_text
from history_store.builds import BAR_KEY, select
from history_store.calendar_port import guard

PLAN_FORMAT = "hdr_increment_plan_v1"
NOTHING_DUE = "NOTHING_DUE"
CALENDAR_NOT_COVERED = "CALENDAR_NOT_COVERED"
INCOMPLETE_SESSION = "INCOMPLETE_SESSION"
FIRST_SESSION_INVALID = "FIRST_SESSION_INVALID"


class IncrementRefused(ValueError):
    """A plan request is refused (code: FIRST_SESSION_INVALID, CALENDAR_NOT_COVERED or INCOMPLETE_SESSION); no plan is returned."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


def first_uncovered_day(calendar, first: str, last: str) -> Optional[str]:
    """The first calendar day of [first, last] the guarded calendar does not cover, or None."""
    day, end = date.fromisoformat(first), date.fromisoformat(last)
    while day <= end:
        if not calendar.covered(day.isoformat()):
            return day.isoformat()
        day += timedelta(days=1)
    return None


def store_view(store, *, provider, feed, as_of) -> Dict[str, str]:
    """{instrument_id: the last stored session with status BAR} of one provider and feed, as known at `as_of` (see the module text)."""
    series = ("WHERE provider = ? AND feed = ?", (provider, feed))
    chosen, _two_contents = select(store.rows("bar_observations", *series), BAR_KEY, utc_text(as_of))
    status_of = {(tuple(r[k] for k in BAR_KEY), r["content_sha256"]): r["status"] for r in store.rows("bars", *series)}
    view: Dict[str, str] = {}
    for key, content, _seen in chosen:
        _provider, _feed, iid, session = key
        if status_of[(key, content)] == "BAR" and session > view.get(iid, ""):
            view[iid] = session
    return dict(sorted(view.items()))


def _is_real_date(v) -> bool:
    """A text of the one form YYYY-MM-DD that names a real day."""
    try:
        return isinstance(v, str) and date.fromisoformat(v).isoformat() == v
    except ValueError:
        return False


def _require_covered(cal, first: str, last: str, what: str) -> None:
    day = first_uncovered_day(cal, first, last)
    if day is not None:
        raise IncrementRefused(CALENDAR_NOT_COVERED, f"{what}: {day} is outside the coverage of the calendar {cal.version}")


def next_window(store_view, *, instruments, last_completed_session, overlap_sessions, calendar, as_of) -> dict:
    """The plan of the next window of every instrument (see the module text)."""
    if isinstance(overlap_sessions, bool) or not isinstance(overlap_sessions, int) or overlap_sessions < 1:
        raise ValueError(f"overlap_sessions is a whole number of sessions >= 1, not {overlap_sessions!r}")
    for iid in sorted(instruments):
        if not _is_real_date(instruments[iid]):
            raise IncrementRefused(FIRST_SESSION_INVALID, f"{iid}: first_session is a real YYYY-MM-DD date, not {instruments[iid]!r}")
    cal, at, last = guard(calendar), utc_text(as_of), last_completed_session
    _require_covered(cal, last, last, "last_completed_session")
    if not cal.is_session(last) or utc_text(cal.close_utc(last)) > at:
        raise IncrementRefused(INCOMPLETE_SESSION, f"{last} is not a session closed by {at}")
    windows: Dict[str, object] = {}
    for iid in sorted(instruments):
        start, stored = instruments[iid], store_view.get(iid)
        if start > last or (stored is not None and stored >= last):
            windows[iid] = NOTHING_DUE
            continue
        if stored is not None and stored >= start:
            _require_covered(cal, start, stored, f"{iid} stored sessions")
            kept = cal.sessions(start, stored)[-overlap_sessions:]         # the last `overlap` stored sessions, from first_session on
            start = kept[0] if kept else start
        _require_covered(cal, start, last, iid)
        windows[iid] = {"first_session": start, "last_session": last}
    return {"format": PLAN_FORMAT, "as_of": at, "last_completed_session": last, "overlap_sessions": overlap_sessions,
            "calendar": {"version": cal.version, "sha256": cal.sha256}, "windows": windows}
