"""
history_store/app_index.py - HDR-4b: the L3b app-index writer (HDR's specification r3 section 2.6; the owner's direction OD-HDR-2: "a
separate read-only index file per build").

write_app_index(store, build_hash, root, *, provider, feed, contract, calendar, events_completeness, recorded_at, provider_series=None) calls
builds.bound_selection first, with the bundle writer's refusals (contract_form.prepare), and builds only from that selection, never from a
bundle. The file is one SQLite file per build and series, written as .<name>.partial, closed, fsynced and renamed by os.replace; an existing
target or .partial raises FileExistsError, so an existing index is never opened for writing. Its tables:
  instruments  an integer key inside the build, the instrument_id, its symbol, first and last session
  bars         the raw values (read from the key's content row of the selection), the factors (NULL with the missing object beside it when
               UNAVAILABLE), known_at and the provenance columns fetch_id, file_sha256, body_sha256, row_index, retrieved_at (never run_id,
               which depends on the ingest order)
  gaps, events (the contract form of each, as JSON), meta (build hash, selection_sha256, the series document's content_sha256 - the
               bundle's when one is written -, the calendar's version and sha256, VERSION, the contract identity, the findings)
The pointer current.json ({build_hash, file, file_sha256}) is replaced by os.replace of .current.json.partial only after the index file is
complete and renamed; a failure before that leaves the previous pointer. A build_outputs row records the result. Readers open the file with
mode=ro&immutable=1 (open_app_index).
"""
from __future__ import annotations

import hashlib
import os
import sqlite3
from pathlib import Path

from history_store import VERSION
from history_store import contract_form as CF
from history_store.archive import utc_text

POINTER = "current.json"
_TABLES = (
    "CREATE TABLE instruments (instrument_key INTEGER PRIMARY KEY, instrument_id TEXT NOT NULL UNIQUE, symbol TEXT NOT NULL, "
    "first_session TEXT NOT NULL, last_session TEXT NOT NULL)",
    "CREATE TABLE bars (instrument_key INTEGER NOT NULL, session TEXT NOT NULL, raw_open REAL NOT NULL, raw_high REAL NOT NULL, "
    "raw_low REAL NOT NULL, raw_close REAL NOT NULL, raw_volume REAL NOT NULL, split_factor REAL, split_factor_missing TEXT, "
    "total_return_factor REAL, total_return_factor_missing TEXT, known_at TEXT NOT NULL, fetch_id TEXT NOT NULL, file_sha256 TEXT NOT NULL, "
    "body_sha256 TEXT NOT NULL, row_index INTEGER NOT NULL, retrieved_at TEXT NOT NULL, PRIMARY KEY (instrument_key, session))",
    "CREATE TABLE gaps (instrument_key INTEGER NOT NULL, session TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY (instrument_key, session, reason))",
    "CREATE TABLE events (event_id TEXT PRIMARY KEY, instrument_key INTEGER NOT NULL, type TEXT NOT NULL, effective_session TEXT NOT NULL, "
    "event_json TEXT NOT NULL)",
    "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
)


def _text(v) -> str:
    return CF.dumps(v).decode("utf-8")


def _factor(v):
    return (v, None) if isinstance(v, float) else (None, _text(v))


def _sync(path: Path) -> None:
    with open(path, "r+b") as f:
        os.fsync(f.fileno())


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _fill(path: Path, sd, sel, content: dict, meta: dict) -> None:
    """Every table of the index file at `path` (a new file), in one transaction; the connection is closed before the file is renamed."""
    doc = sd.document
    keys = {iid: n for n, iid in enumerate(sd.instrument_ids, 1)}
    conn = sqlite3.connect(str(path), isolation_level=None)
    try:
        conn.execute("BEGIN")
        for stmt in _TABLES:
            conn.execute(stmt)
        for inst in doc["instruments"]:
            sessions = [b["session"] for b in doc["bars"] if b["instrument_id"] == inst["instrument_id"]]
            conn.execute("INSERT INTO instruments VALUES (?, ?, ?, ?, ?)", (keys[inst["instrument_id"]], inst["instrument_id"],
                                                                            inst["symbol_history"][0]["symbol"], sessions[0], sessions[-1]))
        for b in doc["bars"]:
            key = (b["instrument_id"], b["session"])
            values, prov = content[key], sd.provenance[key]
            conn.execute("INSERT INTO bars VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (keys[key[0]], key[1], values["open"], values["high"], values["low"], values["close"], values["volume"],
                          *_factor(b["split_factor"]), *_factor(b["total_return_factor"]), b["known_at"],
                          *(prov[k] for k in ("fetch_id", "file_sha256", "body_sha256", "row_index", "retrieved_at"))))
        for g in doc["gaps"]:
            conn.execute("INSERT INTO gaps VALUES (?, ?, ?)", (keys[g["instrument_id"]], g["session"], g["reason"]))
        for e in doc["events"]:
            conn.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?)", (e["event_id"], keys[e["instrument_id"]], e["type"], e["effective_session"],
                                                                       _text(e)))
        for k in sorted(meta):
            conn.execute("INSERT INTO meta VALUES (?, ?)", (k, _text(meta[k])))
        conn.execute("COMMIT")
    finally:
        conn.close()


def _pointer(root: Path, payload: dict) -> None:
    tmp = root / f".{POINTER}.partial"
    with open(tmp, "wb") as f:
        f.write(CF.dumps(payload))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, root / POINTER)


def write_app_index(store, build_hash, root, *, provider, feed, contract, calendar, events_completeness, recorded_at, provider_series=None,
                    kind=CF.KIND) -> dict:
    """Write the app index of one series of a bound build and then its pointer (see the module text); returns the build_outputs result."""
    at = utc_text(recorded_at)
    root = Path(root)
    name = CF.output_name(build_hash, provider, feed) + ".sqlite"
    target, partial = root / name, root / f".{name}.partial"
    if target.exists() or partial.exists():
        raise FileExistsError(f"{target} (or its .partial) exists: an index is never opened for writing")
    try:
        sel, sd = CF.prepare(store, build_hash, provider=provider, feed=feed, contract=contract, calendar=calendar,
                             events_completeness=events_completeness, provider_series=provider_series, kind=kind)
    except CF.OutputRefused as exc:
        return {**CF.refused(store, exc, kind="APP_INDEX", build_hash=build_hash, provider=provider, feed=feed, recorded_at=at), "path": None}
    content = {(r["instrument_id"], r["session"]): r for r in sel.bars if r["provider"] == provider and r["feed"] == feed}
    series_sha = CF.content_sha256(sd.document)
    meta = {"build_hash": build_hash, "selection_sha256": sel.selection_sha256, "content_sha256": series_sha, "provider": provider, "feed": feed,
            "calendar_version": sel.build["calendar_version"], "calendar_sha256": sel.build["calendar_sha256"], "builder_version": VERSION,
            "contract": {"version": contract.version, "sha256": contract.sha256, "base_sha256": contract.base_sha256},
            "events_completeness": events_completeness, "findings": sd.findings}
    root.mkdir(parents=True, exist_ok=True)
    _fill(partial, sd, sel, content, meta)
    _sync(partial)
    digest = _sha256_file(partial)
    os.replace(partial, target)                                            # the index is complete: only now is it named
    _pointer(root, {"build_hash": build_hash, "file": name, "file_sha256": digest})
    out = CF.record_output(store, kind="APP_INDEX", build_hash=build_hash, build_seq=sel.build["build_seq"], provider=provider, feed=feed,
                           status="WRITTEN", reason=None, content_sha256=series_sha, file_sha256=digest, name=name, findings=sd.findings,
                           recorded_at=at)
    return {**out, "path": str(target)}


def open_app_index(path) -> sqlite3.Connection:
    """A read-only connection to an index file (mode=ro&immutable=1): any write raises."""
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
