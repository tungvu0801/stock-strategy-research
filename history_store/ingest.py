"""
history_store/ingest.py - HDR-4a: incremental ingest of an archive snapshot into the store, by natural key (architecture section 5.2).

Keys: a bar is (provider, feed, instrument, session); an event is (instrument, type, effective session, provider event id). The provider is
the archive manifest's; the feed, the bars and the events come from the body. Records are taken in the canonical order of the snapshot
(retrieved_at, then fetch_id, then their place in the body), every body is parsed before anything is written, and one transaction holds
the whole ingest:
  absent                -> revision 0;
  same content hash     -> a duplicate: counted, no row;
  different             -> a new revision row that names the one it supersedes (the key's latest revision), flagged REVISED_BAR (an event:
                           REVISED_EVENT) when its values differ from that row's. The old row never changes.
"Same" is judged against the row that was current as known at the incoming record's retrieved_at - the key's latest revision whenever
archives arrive in time order - so an archive ingested out of time order neither hides an earlier observation nor advances one.
The content hash covers the values only, never a retrieval time: for a bar its symbol, status, open, high, low, close and volume (as
floats); for an event its provider and fields. Values are stored as received: a bar that fails a sanity rule is kept, and validation makes
it a REMOVED_INVALID gap, never a repaired bar. A body that is not the format below refuses the whole ingest (IngestRefused): nothing is
stored.

The body format history_store_body_v1 (the form of HDR-4a's synthetic fixtures):
  {"format": "history_store_body_v1", "feed": <text>,
   "bars": [{"instrument_id", "symbol", "session": "YYYY-MM-DD", "status": BAR | HALT | SUSPENDED | UNKNOWN (default BAR),
             "open", "high", "low", "close", "volume": a number or null (all null or absent unless the status is BAR)}],
   "events": [{"instrument_id", "type": a contract event type, "effective_session": "YYYY-MM-DD", "provider_event_id", "fields": {...}}]}
"""
from __future__ import annotations

import json
import math
from typing import Dict, List, Optional, Tuple

from history_store.archive import ArchiveSnapshot, Fetch, utc_text
from history_store.store import Store, canonical, sha256_of

BODY_FORMAT = "history_store_body_v1"
BAR_STATUSES = ("BAR", "HALT", "SUSPENDED", "UNKNOWN")
EVENT_TYPES = ("SPLIT", "REVERSE_SPLIT", "STOCK_DIVIDEND", "CASH_DIVIDEND", "SPECIAL_DIVIDEND", "SPIN_OFF", "SYMBOL_CHANGE", "MERGER",
               "DELISTING", "TICKER_REUSE")
VALUE_FIELDS = ("open", "high", "low", "close", "volume")
REVISED_BAR, REVISED_EVENT = "REVISED_BAR", "REVISED_EVENT"
COUNTS = ("bars_inserted", "bars_revised", "bars_duplicate", "events_inserted", "events_revised", "events_duplicate")
BAR_KEY = ("provider", "feed", "instrument_id", "session")
EVENT_KEY = ("instrument_id", "type", "effective_session", "provider_event_id")


class IngestRefused(ValueError):
    """A body is not the documented format: the ingest stores nothing."""


def _text(rec: dict, key: str, where: str) -> str:
    v = rec.get(key)
    if not isinstance(v, str) or not v:
        raise IngestRefused(f"{where}: {key} must be a non-empty text")
    return v


def _day(rec: dict, key: str, where: str) -> str:
    v = _text(rec, key, where)
    if len(v) != 10 or v[4] != "-" or v[7] != "-" or not (v[:4] + v[5:7] + v[8:]).isdigit():
        raise IngestRefused(f"{where}: {key} must be YYYY-MM-DD")
    return v


def _number(v, where: str) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise IngestRefused(f"{where}: a price or a volume is a number or null")
    v = float(v)
    return v if math.isfinite(v) else None        # not a finite number: kept as missing, so validation removes the bar (never repaired)


def parse_body(fetch: Fetch) -> Tuple[List[tuple], List[tuple]]:
    """([(bar key, bar values)], [(event key, event values)]) of one archived body, in body order; IngestRefused if it is not the format."""
    where = f"fetch {fetch.fetch_id}"
    try:
        body = json.loads(fetch.body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise IngestRefused(f"{where}: the body is not UTF-8 JSON") from exc
    if not isinstance(body, dict) or body.get("format") != BODY_FORMAT:
        raise IngestRefused(f"{where}: the body is not {BODY_FORMAT}")
    feed = _text(body, "feed", where)
    bars, events = body.get("bars", []), body.get("events", [])
    if not isinstance(bars, list) or not isinstance(events, list):
        raise IngestRefused(f"{where}: bars and events are lists")
    out_bars = []
    for i, r in enumerate(bars):
        w = f"{where} bar {i}"
        if not isinstance(r, dict):
            raise IngestRefused(f"{w}: not an object")
        status = r.get("status", "BAR")
        if status not in BAR_STATUSES:
            raise IngestRefused(f"{w}: the status {status!r} is not one of {BAR_STATUSES}")
        values = {k: _number(r.get(k), w) for k in VALUE_FIELDS}
        if status != "BAR" and any(values[k] is not None for k in VALUE_FIELDS):
            raise IngestRefused(f"{w}: a {status} row carries no price or volume")
        key = (fetch.provider, feed, _text(r, "instrument_id", w), _day(r, "session", w))
        out_bars.append((key, {"symbol": _text(r, "symbol", w), "status": status, **values}))
    out_events = []
    for i, r in enumerate(events):
        w = f"{where} event {i}"
        if not isinstance(r, dict):
            raise IngestRefused(f"{w}: not an object")
        etype = _text(r, "type", w)
        if etype not in EVENT_TYPES:
            raise IngestRefused(f"{w}: {etype!r} is not a contract event type")
        fields = r.get("fields", {})
        if not isinstance(fields, dict):
            raise IngestRefused(f"{w}: the fields are an object")
        try:
            canonical(fields)
        except (TypeError, ValueError) as exc:
            raise IngestRefused(f"{w}: the fields are not finite JSON values") from exc
        key = (_text(r, "instrument_id", w), etype, _day(r, "effective_session", w), _text(r, "provider_event_id", w))
        out_events.append((key, {"provider": fetch.provider, "fields": fields}))
    return out_bars, out_events


def _decide(rows: List[dict], sha: str, at: str, pk: str) -> Optional[Tuple[int, Optional[int], bool]]:
    """None for a duplicate; else (the new row's revision, the row it supersedes, whether its values differ from that row's).
    `rows` are the key's stored rows in revision order."""
    if not rows:
        return 0, None, False
    known = [r for r in rows if r["retrieved_at"] <= at]
    latest = max((r["retrieved_at"] for r in known), default=None)
    current = {r["content_sha256"] for r in known if r["retrieved_at"] == latest}
    if sha in current:
        return None
    head = rows[-1]
    return head["revision"] + 1, head[pk], head["content_sha256"] != sha


def ingest(store: Store, snapshot: ArchiveSnapshot, *, run_at) -> Dict:
    """Ingest every record of `snapshot` (see the module text); returns the six counts, the fetch count and the run id."""
    at_run = utc_text(run_at)
    fetches = sorted(snapshot.fetches, key=lambda f: (f.retrieved_at, f.fetch_id))
    parsed = [(f, *parse_body(f)) for f in fetches]                              # every body is parsed before anything is written
    counts = dict.fromkeys(COUNTS, 0)
    run_id = sha256_of({"root": snapshot.root, "run_at": at_run, "runs_before": len(store.rows("ingest_runs")),
                        "fetches": [[f.fetch_id, f.sha256] for f in fetches]})
    with store.transaction():
        for f, bars, events in parsed:
            for key, values in bars:
                store.insert_if_absent("instruments", {"provider": key[0], "instrument_id": key[2], "fetch_id": f.fetch_id,
                                                       "retrieved_at": f.retrieved_at, "run_id": run_id})
                store.insert_if_absent("symbol_history", {"provider": key[0], "instrument_id": key[2], "symbol": values["symbol"],
                                                          "first_session": key[3], "fetch_id": f.fetch_id, "retrieved_at": f.retrieved_at,
                                                          "run_id": run_id})
                sha = sha256_of(values)
                d = _decide(store.rows("bars", "WHERE provider = ? AND feed = ? AND instrument_id = ? AND session = ?", key), sha,
                            f.retrieved_at, "bar_id")
                if d is None:
                    counts["bars_duplicate"] += 1
                    continue
                revision, supersedes, differs = d
                row = {**dict(zip(BAR_KEY, key)), **values, "revision": revision, "supersedes": supersedes,
                       "flag": REVISED_BAR if differs else None, "content_sha256": sha, "fetch_id": f.fetch_id,
                       "retrieved_at": f.retrieved_at, "run_id": run_id}
                store.insert("bars", row)
                counts["bars_revised" if revision else "bars_inserted"] += 1
            for key, values in events:
                sha = sha256_of(values)
                d = _decide(store.rows("events", "WHERE instrument_id = ? AND type = ? AND effective_session = ? AND provider_event_id = ?",
                                       key), sha, f.retrieved_at, "event_row")
                if d is None:
                    counts["events_duplicate"] += 1
                    continue
                revision, supersedes, differs = d
                row = {**dict(zip(EVENT_KEY, key)), "provider": values["provider"], "fields_json": canonical(values["fields"]),
                       "revision": revision, "supersedes": supersedes, "flag": REVISED_EVENT if differs else None, "content_sha256": sha,
                       "fetch_id": f.fetch_id, "retrieved_at": f.retrieved_at, "run_id": run_id}
                store.insert("events", row)
                counts["events_revised" if revision else "events_inserted"] += 1
        store.insert("ingest_runs", {"run_id": run_id, "archive_root": snapshot.root, "anchors_json": canonical(snapshot.anchors),
                                     "fetches": len(fetches), "counts_json": canonical(counts), "retrieved_at": at_run})
    return {**counts, "fetches": len(fetches), "run_id": run_id}
