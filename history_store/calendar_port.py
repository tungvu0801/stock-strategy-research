"""
history_store/calendar_port.py - HDR-4a: the calendar as an injected dependency (specification section 3). The store never imports a
calendar module itself.

The port: covered(day) -> bool; sessions(first, last) -> list; is_session(day) -> bool; last_session_closed_by(t) -> a session or None;
version; sha256. Days and sessions are YYYY-MM-DD texts and t is a timezone-aware datetime. guard(source) wraps any object with those four
functions and the two attributes: a fixture calendar built in a test, or, for a real build later, a thin read-only adapter over the v2
contract calendar module, whose four functions carry these names and raise outside its coverage. The guard fails closed: every function
but covered() raises CalendarNotCovered on a date outside the coverage, whatever the source answers, and an answer of the wrong type raises
CalendarPortError. A calendar change is a new version or sha256, and every build hash covers both.
HDR-4b: the guard also offers close_utc(session) and open_utc(session), checked on call. A source without them still guards (a fixture that
only selects); calling a missing one raises CalendarPortError, a date outside the coverage raises CalendarNotCovered, a covered day that is
not a session raises NotASession, and an answer that is not a timezone-aware datetime raises CalendarPortError. The answer is in UTC.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import List, Optional, Protocol

_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class CalendarNotCovered(ValueError):
    reason = "CALENDAR_NOT_COVERED"


class CalendarPortError(TypeError):
    """The source is not a calendar port, or it answered with the wrong type."""


class NotASession(ValueError):
    reason = "NON_CALENDAR_SESSION"


class CalendarPort(Protocol):
    version: str
    sha256: str

    def covered(self, day: str) -> bool: ...

    def sessions(self, first: str, last: str) -> List[str]: ...

    def is_session(self, day: str) -> bool: ...

    def last_session_closed_by(self, t: datetime) -> Optional[str]: ...

    def close_utc(self, session: str) -> datetime: ...

    def open_utc(self, session: str) -> datetime: ...


def _day(value) -> str:
    if not isinstance(value, str) or not _DAY.match(value):
        raise CalendarPortError(f"a day is a YYYY-MM-DD text, not {value!r}")
    return value


class GuardedCalendar:
    """The fail-closed port over a calendar source."""

    def __init__(self, source):
        for name in ("covered", "sessions", "is_session", "last_session_closed_by"):
            if not callable(getattr(source, name, None)):
                raise CalendarPortError(f"the calendar source has no {name}()")
        version, sha = getattr(source, "version", None), getattr(source, "sha256", None)
        if not isinstance(version, str) or not version:
            raise CalendarPortError("the calendar source has no version text")
        if not isinstance(sha, str) or not _HEX64.match(sha):
            raise CalendarPortError("the calendar source has no sha256 (64 lowercase hex digits)")
        self._source, self.version, self.sha256 = source, version, sha

    def covered(self, day) -> bool:
        out = self._source.covered(_day(day))
        if out is not True and out is not False:
            raise CalendarPortError(f"covered({day!r}) answered {out!r}, not True or False")
        return out

    def _require(self, day) -> str:
        if not self.covered(day):
            raise CalendarNotCovered(f"{day} is outside the coverage of the calendar {self.version}")
        return day

    def is_session(self, day) -> bool:
        self._require(day)
        out = self._source.is_session(day)
        if out is not True and out is not False:
            raise CalendarPortError(f"is_session({day!r}) answered {out!r}, not True or False")
        return out

    def sessions(self, first, last) -> List[str]:
        self._require(first)
        self._require(last)
        if first > last:
            raise ValueError(f"the first day {first} is after the last {last}")
        out = list(self._source.sessions(first, last))
        if any(not isinstance(s, str) or not _DAY.match(s) or not first <= s <= last for s in out) or out != sorted(set(out)):
            raise CalendarPortError(f"sessions({first}, {last}) is not an ascending list of days inside the range")
        return out

    def last_session_closed_by(self, t) -> Optional[str]:
        if not isinstance(t, datetime) or t.tzinfo is None or t.utcoffset() is None:
            raise CalendarPortError("t must be a timezone-aware datetime")
        self._require(t.astimezone(timezone.utc).date().isoformat())
        out = self._source.last_session_closed_by(t)
        if out is not None:
            self._require(_day(out))
        return out

    def _session_time(self, name: str, session) -> datetime:
        fn = getattr(self._source, name, None)
        if not callable(fn):
            raise CalendarPortError(f"the calendar source has no {name}()")
        if not self.is_session(_day(session)):
            raise NotASession(f"{session} is not a session of the calendar {self.version}")
        out = fn(session)
        if not isinstance(out, datetime) or out.tzinfo is None or out.utcoffset() is None:
            raise CalendarPortError(f"{name}({session!r}) answered {out!r}, not a timezone-aware datetime")
        return out.astimezone(timezone.utc)

    def close_utc(self, session) -> datetime:
        return self._session_time("close_utc", session)

    def open_utc(self, session) -> datetime:
        return self._session_time("open_utc", session)


def guard(source) -> GuardedCalendar:
    return source if isinstance(source, GuardedCalendar) else GuardedCalendar(source)
