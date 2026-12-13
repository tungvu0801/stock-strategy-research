"""
history_store/vendors/alpaca_basic_daily_v1.py - HDR-4c-A: Alpaca Basic daily bars, one archived response of GET /v2/stocks/bars to one
history_store_body_v1 body (HDR-4c specification chain r2 sections 3.1-3.2, r3 R3-2).

The response shape is exactly {"bars": {"<SYM>": [{"t", "o", "h", "l", "c", "v", ...}]}, "next_page_token": <text or null>}; anything else is
ALPACA_SHAPE (fail closed, never a guess). A row's t must be New York midnight of its session expressed in UTC (T04:00:00Z or T05:00:00Z),
the one the calendar port implies for that session (open_utc - 9h30m); o, h, l, c, v are numbers (a bool or a text is ALPACA_SHAPE). Fields
outside the contract (a trade count, a VWAP) are not emitted; they stay in the archived bytes.

The mapping: feed CONSOLIDATED (the boundary's template fixes feed=sip); instrument_id <boundary_id>:<SYM>:<first_session>; symbol the key of
"bars"; session the date of t; status BAR (a missing session becomes a NO_BAR gap in validation, never a filled bar); open..volume from o..v;
events empty. Rows keep the response's own order. The boundary's symbol, window and session checks run at ingest on the emitted body.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone

from history_store.boundary import BoundaryRefused, instrument_id

ALPACA_SHAPE = "ALPACA_SHAPE"
BODY_FORMAT = "history_store_body_v1"
STAMPS = ("T04:00:00Z", "T05:00:00Z")
VALUE_KEYS = (("open", "o"), ("high", "h"), ("low", "l"), ("close", "c"), ("volume", "v"))


def _shape(detail: str) -> BoundaryRefused:
    return BoundaryRefused(ALPACA_SHAPE, detail)


def _session_of(t, calendar) -> str:
    if not isinstance(t, str) or len(t) != 20 or t[10:] not in STAMPS:
        raise _shape(f"t {t!r} is not New York midnight in UTC")
    day = t[:10]
    try:
        is_session = bool(calendar.is_session(day))
    except Exception:  # noqa: BLE001 - an uncovered day: the boundary's session check refuses it
        is_session = False
    if is_session:
        midnight = calendar.open_utc(day).astimezone(timezone.utc) - timedelta(hours=9, minutes=30)
        if midnight != datetime.fromisoformat(t.replace("Z", "+00:00")):
            raise _shape(f"t {t} is not New York midnight of {day}")
    return day


def normalize(fetch, boundary, calendar) -> bytes:
    """The canonical history_store_body_v1 bytes of one archived response (see the module text)."""
    try:
        body = json.loads(fetch.body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise _shape("the response is not UTF-8 JSON") from exc
    if not isinstance(body, dict) or set(body) != {"bars", "next_page_token"} or not isinstance(body["bars"], dict) \
            or not (body["next_page_token"] is None or isinstance(body["next_page_token"], str)):
        raise _shape("the response is not {bars: {SYM: [...]}, next_page_token}")
    bars = []
    for sym, rows in body["bars"].items():
        if not isinstance(sym, str) or not sym or not isinstance(rows, list) or not rows:
            raise _shape(f"bars[{sym!r}] is not a non-empty list")
        for r in rows:
            if not isinstance(r, dict) or any(k not in r for k in ("t", "o", "h", "l", "c", "v")):
                raise _shape(f"{sym}: a row lacks t, o, h, l, c or v")
            values = {}
            for name, k in VALUE_KEYS:
                v = r[k]
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    raise _shape(f"{sym} {r.get('t')}: {k} is not a number")
                values[name] = v if math.isfinite(v) else None
            bars.append({"instrument_id": instrument_id(boundary, sym), "symbol": sym, "session": _session_of(r["t"], calendar), "status": "BAR",
                         **values})
    out = {"format": BODY_FORMAT, "feed": "CONSOLIDATED", "bars": bars, "events": []}
    return json.dumps(out, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")
