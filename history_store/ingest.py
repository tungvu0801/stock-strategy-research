"""
history_store/ingest.py - HDR-4a: incremental ingest of an archive snapshot into the store, by natural key (architecture section 5.2).

Keys: a bar is (provider, feed, instrument, session); an event is (instrument, type, effective session, provider event id). The provider is
the archive manifest's; the feed, the bars and the events come from the body. Records are taken in the canonical order of the snapshot
(retrieved_at, then fetch_id, then their place in the body), every body is parsed before anything is written, and one transaction holds
the whole ingest.

HDR-4b (the L-1 / L-2 fix, OD-4B-2): every record is recorded as an OBSERVATION - its key, its content hash and where it was seen (fetch,
file sha256, body sha256, its place in the body as row_index, retrieved_at, run) - inserted unless that exact observation is already stored,
so a duplicate is never dropped and re-ingesting one archive adds nothing. Builds select over the observations (builds.py), so the result
never depends on the order in which archives are ingested. The revision rows (bars, events) are CONTENT-ADDRESSED: a record whose content
equals any stored row of its key creates no row and counts a duplicate; otherwise a new revision row names the key's last row and is
flagged REVISED_BAR (an event: REVISED_EVENT) when its values differ from that row's. The old row never changes.
The content hash covers the values only, never a retrieval time: for a bar its symbol, status, open, high, low, close and volume (as
floats); for an event its provider and fields. Values are stored as received: a bar that fails a sanity rule is kept, and validation makes
it a REMOVED_INVALID gap, never a repaired bar. A body that is not the format below refuses the whole ingest (IngestRefused): nothing is
stored.

The body format history_store_body_v1 (the form of HDR-4a's synthetic fixtures; HDR-4b adds none):
  {"format": "history_store_body_v1", "feed": <text>,
   "bars": [{"instrument_id", "symbol", "session": "YYYY-MM-DD", "status": BAR | HALT | SUSPENDED | UNKNOWN (default BAR),
             "open", "high", "low", "close", "volume": a number or null (all null or absent unless the status is BAR)}],
   "events": [{"instrument_id", "type": a contract event type, "effective_session": "YYYY-MM-DD", "provider_event_id", "fields": {...}}]}
"""
from __future__ import annotations

import json
import math
from typing import Dict, List, Optional, Tuple

import dataclasses

from history_store import boundary as BD
from history_store import vendors as VN
from history_store.archive import ArchiveSnapshot, Fetch, utc_text
from history_store.calendar_port import guard
from history_store.store import Store, canonical, sha256_of

# HDR-4c-A (r2 section 5.2, r3 R3-1.2, r4 R4-2 / R4-4 / R4-7, r5 R5-4): ingest(..., boundary=<path>, boundary_sha256=<sha>, calendar=<port>) checks
# every body against the pinned boundary, whatever its provider: the archive root is the boundary's storage_root (BOUNDARY_STORAGE_ROOT); a
# quarantined fetch id is refused (QUARANTINED); per fetch, the manifest provider is the boundary's (BOUNDARY_PROVIDER) and its request is the
# boundary's template (BOUNDARY_PARAMETER), both at L1; a registered (provider, endpoint family)'s body is normalized by its vendor module
# first, then every bar and event is checked (BOUNDARY_SYMBOL, BOUNDARY_BEFORE_START, BOUNDARY_AFTER_END, NOT_A_SESSION; every dated field,
# record and pay dates after the window stored UNAVAILABLE). Any refusal stores nothing; a refusal of the archive's own content is
# quarantined. A bounded store needs its boundary (BOUNDARY_REQUIRED) and that one (BOUNDARY_STORE_MISMATCH); a boundary ingest into an
# unbounded store is BOUNDARY_STORE_MISMATCH; a registered provider's body without a boundary is BOUNDARY_REQUIRED. A bounded run records its
# boundary sha256 (ingest_run_boundaries) before its first observation. Without a boundary, an unbounded store ingests exactly as HDR-4b.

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
    """A body is not the documented format, or (HDR-4c-A) a boundary check failed: the ingest stores nothing. code: INGEST_FORMAT or the
    boundary's code."""
    code = "INGEST_FORMAT"

    def __init__(self, message: str, code: Optional[str] = None):
        super().__init__(message)
        if code is not None:
            self.code = code


def _boundary_refused(exc: BD.BoundaryRefused) -> IngestRefused:
    return IngestRefused(str(exc), exc.code)


def _bounded_parse(f: Fetch, b: BD.Boundary, cal) -> Tuple[List[tuple], List[tuple]]:
    """parse_body under the boundary (see the module comment); quarantines a refusal of the archive's own content."""
    layer = "L1"
    try:
        if f.provider != b.provider:
            raise BD.BoundaryRefused(BD.BOUNDARY_PROVIDER, f"fetch {f.fetch_id}: provider {f.provider!r}")
        family = BD.endpoint_family(b, f.endpoint)
        layer = "INGEST"
        if family == "bars" and VN.registered(f.provider, f.endpoint):
            f = dataclasses.replace(f, body=VN.normalize(f, b, cal))
        bars, events = parse_body(f)
        for key, values, _i in bars:
            BD.check_bar(b, cal, family, key[2], values["symbol"], key[3])
        events = [(key, {**values, "fields": BD.check_event(b, family, key, values["fields"])}, i) for key, values, i in events]
    except BD.BoundaryRefused as exc:
        if exc.code in BD.QUARANTINE_CODES:
            BD.quarantine(b.storage_root, fetch_id=f.fetch_id, archive_sha256=f.file_sha256, boundary_sha256=b.sha256, layer=layer, reason=exc.code)
        raise _boundary_refused(exc) from exc
    return bars, events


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
    """([(bar key, bar values, row_index)], [(event key, event values, row_index)]) of one archived body, in body order (row_index is the
    record's place in the body's bars or events list); IngestRefused if it is not the format."""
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
        out_bars.append((key, {"symbol": _text(r, "symbol", w), "status": status, **values}, i))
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
        out_events.append((key, {"provider": fetch.provider, "fields": fields}, i))
    return out_bars, out_events


def _seen(f: Fetch, index: int, run_id: str) -> dict:
    """Where an observation was seen."""
    return {"fetch_id": f.fetch_id, "file_sha256": f.file_sha256, "body_sha256": f.sha256, "row_index": index, "retrieved_at": f.retrieved_at,
            "run_id": run_id}


def _revision(rows: List[dict], sha: str, pk: str) -> Tuple[int, Optional[int], bool]:
    """(the new content row's revision, the row it supersedes - the key's last row - and whether its values differ from that row's)."""
    if not rows:
        return 0, None, False
    head = rows[-1]
    return head["revision"] + 1, head[pk], head["content_sha256"] != sha


def ingest(store: Store, snapshot: ArchiveSnapshot, *, run_at, boundary=None, boundary_sha256=None, calendar=None) -> Dict:
    """Ingest every record of `snapshot` (see the module text); returns the six counts, the fetch count, the run id and, separately,
    observations_inserted."""
    at_run = utc_text(run_at)
    fetches = sorted(snapshot.fetches, key=lambda f: (f.retrieved_at, f.fetch_id))
    bounded, b = store.bounded_sha256, None
    if boundary is None:
        if bounded is not None:
            raise IngestRefused(f"{BD.BOUNDARY_REQUIRED}: the store is bounded", BD.BOUNDARY_REQUIRED)
        if any(VN.registered(f.provider, f.endpoint) for f in fetches):
            raise IngestRefused(f"{BD.BOUNDARY_REQUIRED}: a registered provider's body needs the pinned boundary", BD.BOUNDARY_REQUIRED)
        parsed = [(f, *parse_body(f)) for f in fetches]                          # every body is parsed before anything is written
    else:
        try:
            b = BD.load(boundary, boundary_sha256)
            if bounded != b.sha256:
                raise BD.BoundaryRefused(BD.BOUNDARY_STORE_MISMATCH, "the store is not bounded by this boundary")
            BD.check_storage_root(b, snapshot.root)
            held = BD.quarantined(b.storage_root) & {f.fetch_id for f in fetches}
            if held:
                raise BD.BoundaryRefused(BD.QUARANTINED, f"quarantined fetch ids {sorted(held)}")
        except BD.BoundaryRefused as exc:
            raise _boundary_refused(exc) from exc
        if calendar is None:
            raise ValueError("a bounded ingest takes the calendar port")
        cal = guard(calendar)
        parsed = [(f, *_bounded_parse(f, b, cal)) for f in fetches]
    counts = dict.fromkeys(COUNTS, 0)
    observed = 0
    run_id = sha256_of({"root": snapshot.root, "run_at": at_run, "runs_before": len(store.rows("ingest_runs")),
                        "fetches": [[f.fetch_id, f.sha256] for f in fetches]})
    with store.transaction():
        if b is not None:
            store.connection.execute("INSERT INTO ingest_run_boundaries (run_id, boundary_sha256) VALUES (?, ?)", (run_id, b.sha256))
        for f, bars, events in parsed:
            for key, values, index in bars:
                store.insert_if_absent("instruments", {"provider": key[0], "instrument_id": key[2], "fetch_id": f.fetch_id,
                                                       "retrieved_at": f.retrieved_at, "run_id": run_id})
                store.insert_if_absent("symbol_history", {"provider": key[0], "instrument_id": key[2], "symbol": values["symbol"],
                                                          "first_session": key[3], "fetch_id": f.fetch_id, "retrieved_at": f.retrieved_at,
                                                          "run_id": run_id})
                sha = sha256_of(values)
                rows = store.rows("bars", "WHERE provider = ? AND feed = ? AND instrument_id = ? AND session = ?", key)
                dup = any(r["content_sha256"] == sha for r in rows)
                observed += store.insert_if_absent("bar_observations", {**dict(zip(BAR_KEY, key)), "content_sha256": sha, **_seen(f, index, run_id)})
                if dup:
                    counts["bars_duplicate"] += 1
                    continue
                revision, supersedes, differs = _revision(rows, sha, "bar_id")
                row = {**dict(zip(BAR_KEY, key)), **values, "revision": revision, "supersedes": supersedes,
                       "flag": REVISED_BAR if differs else None, "content_sha256": sha, "fetch_id": f.fetch_id,
                       "retrieved_at": f.retrieved_at, "run_id": run_id}
                store.insert("bars", row)
                counts["bars_revised" if revision else "bars_inserted"] += 1
            for key, values, index in events:
                sha = sha256_of(values)
                rows = store.rows("events", "WHERE instrument_id = ? AND type = ? AND effective_session = ? AND provider_event_id = ?", key)
                dup = any(r["content_sha256"] == sha for r in rows)
                observed += store.insert_if_absent("event_observations", {**dict(zip(EVENT_KEY, key)), "content_sha256": sha, **_seen(f, index, run_id)})
                if dup:
                    counts["events_duplicate"] += 1
                    continue
                revision, supersedes, differs = _revision(rows, sha, "event_row")
                row = {**dict(zip(EVENT_KEY, key)), "provider": values["provider"], "fields_json": canonical(values["fields"]),
                       "revision": revision, "supersedes": supersedes, "flag": REVISED_EVENT if differs else None, "content_sha256": sha,
                       "fetch_id": f.fetch_id, "retrieved_at": f.retrieved_at, "run_id": run_id}
                store.insert("events", row)
                counts["events_revised" if revision else "events_inserted"] += 1
        store.insert("ingest_runs", {"run_id": run_id, "archive_root": snapshot.root, "anchors_json": canonical(snapshot.anchors),
                                     "fetches": len(fetches), "counts_json": canonical(counts), "retrieved_at": at_run})
    return {**counts, "fetches": len(fetches), "run_id": run_id, "observations_inserted": observed}
