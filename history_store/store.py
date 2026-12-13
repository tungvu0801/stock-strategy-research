"""
history_store/store.py - HDR-4a: the L2 canonical store, one SQLite file at a path passed in, never the app database.

Tables: instruments, symbol_history, bars (raw prices and volume as received, with a revision chain), events, calendar_versions, ingest_runs,
builds. Every row carries retrieved_at - operational knowability: when this system obtained the bytes, or, for a run, a build or a calendar
version, when it was recorded - beside its session or event date (session knowability). UPDATE and DELETE are refused by triggers on every
table (the pattern of the backtest store's immutable triggers); recursive triggers are on, so an INSERT OR REPLACE that would delete a row is
refused as well. The file carries the store's application id in its SQLite header: an existing file without it (the app database, any
other file) is refused from its first 100 bytes, before an SQLite connection is opened on it.

HDR-4b (schema version 2): four more append-only tables. bar_observations and event_observations hold every record ever ingested (the
natural key, its content hash and where it was seen: fetch, file and body sha256, place in the body, retrieved_at, run), one row per distinct
(key, fetch, file, retrieved_at, content); builds select over them. build_selections holds each build's provenance digest, written in the
build's transaction. build_outputs records every bundle and app-index write, WRITTEN or REFUSED with its reason. An existing store whose
header carries another schema version (a version 1 store) is refused from its header, before anything is opened or written.

HDR-4c-A (r4 R4-2, r5 R5-3): a store created with a pinned boundary is BOUNDED. In the creation transaction only it gets the table store_boundary
(one row: boundary_id, boundary_sha256) and ingest_run_boundaries (run_id -> boundary_sha256), with triggers: a second store_boundary row, any
update or delete of either table, and an observation whose ingest run does not carry the store's boundary_sha256 are refused. Neither table
is in ALL_TABLES or PRIMARY_KEYS, so Store.insert cannot name them; SCHEMA_VERSION is unchanged and an unbounded store (every HDR-4a/4b use) is
unchanged. A bounded store is recognised by the table's presence (bounded_sha256). The residual, named: a session of the same account can drop
the triggers through Store.connection or any SQLite client; builds (BUILD_UNBOUNDED_STORE, BUILD_UNBOUNDED_OBSERVATION) and the HISTORICAL
writer still refuse what they find.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterator, List, Sequence

APPLICATION_ID = 0x48535431                   # "HST1": the SQLite header's application id (offset 68)
SCHEMA_VERSION = 2                            # the header's user_version (offset 60); HDR-4b's tables
SQLITE_MAGIC = b"SQLite format 3\x00"
TABLES = ("instruments", "symbol_history", "bars", "events", "calendar_versions", "ingest_runs", "builds")
ALL_TABLES = TABLES + ("bar_observations", "event_observations", "build_selections", "build_outputs")
PRIMARY_KEYS = {"instruments": "instrument_seq", "symbol_history": "symbol_seq", "bars": "bar_id", "events": "event_row",
                "calendar_versions": "calendar_seq", "ingest_runs": "run_seq", "builds": "build_seq", "bar_observations": "observation_seq",
                "event_observations": "observation_seq", "build_selections": "selection_seq", "build_outputs": "output_seq"}
_SEEN = ("content_sha256 TEXT NOT NULL, fetch_id TEXT NOT NULL, file_sha256 TEXT NOT NULL, body_sha256 TEXT NOT NULL, row_index INTEGER NOT NULL, "
         "retrieved_at TEXT NOT NULL, run_id TEXT NOT NULL")

_SCHEMA = (
    "CREATE TABLE instruments (instrument_seq INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, instrument_id TEXT NOT NULL, "
    "fetch_id TEXT NOT NULL, retrieved_at TEXT NOT NULL, run_id TEXT NOT NULL, UNIQUE (provider, instrument_id))",
    "CREATE TABLE symbol_history (symbol_seq INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, instrument_id TEXT NOT NULL, "
    "symbol TEXT NOT NULL, first_session TEXT NOT NULL, fetch_id TEXT NOT NULL, retrieved_at TEXT NOT NULL, run_id TEXT NOT NULL, "
    "UNIQUE (provider, instrument_id, symbol))",
    "CREATE TABLE bars (bar_id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, feed TEXT NOT NULL, instrument_id TEXT NOT NULL, "
    "session TEXT NOT NULL, revision INTEGER NOT NULL, supersedes INTEGER, flag TEXT, symbol TEXT NOT NULL, status TEXT NOT NULL, "
    "open REAL, high REAL, low REAL, close REAL, volume REAL, content_sha256 TEXT NOT NULL, fetch_id TEXT NOT NULL, "
    "retrieved_at TEXT NOT NULL, run_id TEXT NOT NULL, UNIQUE (provider, feed, instrument_id, session, revision))",
    "CREATE TABLE events (event_row INTEGER PRIMARY KEY AUTOINCREMENT, instrument_id TEXT NOT NULL, type TEXT NOT NULL, "
    "effective_session TEXT NOT NULL, provider_event_id TEXT NOT NULL, revision INTEGER NOT NULL, supersedes INTEGER, flag TEXT, "
    "provider TEXT NOT NULL, fields_json TEXT NOT NULL, content_sha256 TEXT NOT NULL, fetch_id TEXT NOT NULL, retrieved_at TEXT NOT NULL, "
    "run_id TEXT NOT NULL, UNIQUE (instrument_id, type, effective_session, provider_event_id, revision))",
    "CREATE TABLE calendar_versions (calendar_seq INTEGER PRIMARY KEY AUTOINCREMENT, version TEXT NOT NULL, sha256 TEXT NOT NULL, "
    "retrieved_at TEXT NOT NULL, UNIQUE (version, sha256))",
    "CREATE TABLE ingest_runs (run_seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL UNIQUE, archive_root TEXT NOT NULL, "
    "anchors_json TEXT NOT NULL, fetches INTEGER NOT NULL, counts_json TEXT NOT NULL, retrieved_at TEXT NOT NULL)",
    "CREATE TABLE builds (build_seq INTEGER PRIMARY KEY AUTOINCREMENT, build_hash TEXT NOT NULL, "
    "status TEXT NOT NULL CHECK (status IN ('PUBLISHED', 'REFUSED')), cutoff TEXT NOT NULL, calendar_version TEXT NOT NULL, "
    "calendar_sha256 TEXT NOT NULL, builder_version TEXT NOT NULL, anchors_json TEXT NOT NULL, content_sha256 TEXT NOT NULL, "
    "validation_json TEXT NOT NULL, previous_build_hash TEXT, retrieved_at TEXT NOT NULL)",
    "CREATE INDEX bars_key ON bars (provider, feed, instrument_id, session)",
    "CREATE INDEX events_key ON events (instrument_id, type, effective_session, provider_event_id)",
    "CREATE TABLE bar_observations (observation_seq INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, feed TEXT NOT NULL, "
    f"instrument_id TEXT NOT NULL, session TEXT NOT NULL, {_SEEN}, "
    "UNIQUE (provider, feed, instrument_id, session, fetch_id, file_sha256, retrieved_at, content_sha256))",
    "CREATE TABLE event_observations (observation_seq INTEGER PRIMARY KEY AUTOINCREMENT, instrument_id TEXT NOT NULL, type TEXT NOT NULL, "
    f"effective_session TEXT NOT NULL, provider_event_id TEXT NOT NULL, {_SEEN}, "
    "UNIQUE (instrument_id, type, effective_session, provider_event_id, fetch_id, file_sha256, retrieved_at, content_sha256))",
    "CREATE TABLE build_selections (selection_seq INTEGER PRIMARY KEY AUTOINCREMENT, build_seq INTEGER NOT NULL UNIQUE, build_hash TEXT NOT NULL, "
    "selection_sha256 TEXT NOT NULL, recorded_at TEXT NOT NULL)",
    "CREATE TABLE build_outputs (output_seq INTEGER PRIMARY KEY AUTOINCREMENT, build_seq INTEGER, build_hash TEXT NOT NULL, "
    "kind TEXT NOT NULL CHECK (kind IN ('BUNDLE', 'APP_INDEX')), provider TEXT NOT NULL, feed TEXT NOT NULL, "
    "status TEXT NOT NULL CHECK (status IN ('WRITTEN', 'REFUSED')), reason TEXT, content_sha256 TEXT, file_sha256 TEXT, name TEXT, "
    "findings_json TEXT NOT NULL, recorded_at TEXT NOT NULL)",
    "CREATE INDEX bar_observations_key ON bar_observations (provider, feed, instrument_id, session)",
    "CREATE INDEX event_observations_key ON event_observations (instrument_id, type, effective_session, provider_event_id)",
)


def _bounded_schema(boundary_id: str, boundary_sha256: str) -> List[tuple]:
    """HDR-4c-A: the bounded store's tables, its one row and its triggers, as (statement, parameters), in creation order."""
    run_check = ("SELECT RAISE(ABORT, 'BOUNDARY_RUN_MISMATCH: the observation''s ingest run does not carry the store''s boundary') "
                 "WHERE (SELECT boundary_sha256 FROM ingest_run_boundaries WHERE run_id = NEW.run_id) IS NOT (SELECT boundary_sha256 FROM store_boundary)")
    out = [("CREATE TABLE store_boundary (boundary_id TEXT NOT NULL, boundary_sha256 TEXT NOT NULL)", ()),
           ("CREATE TABLE ingest_run_boundaries (run_id TEXT NOT NULL UNIQUE, boundary_sha256 TEXT NOT NULL)", ()),
           ("INSERT INTO store_boundary (boundary_id, boundary_sha256) VALUES (?, ?)", (boundary_id, boundary_sha256)),
           ("CREATE TRIGGER store_boundary_single BEFORE INSERT ON store_boundary BEGIN "
            "SELECT RAISE(ABORT, 'store_boundary holds one row, written at creation'); END", ())]
    for table in ("store_boundary", "ingest_run_boundaries"):
        out += [(s, ()) for s in _append_only(table)]
    for table in ("bar_observations", "event_observations"):
        out.append((f"CREATE TRIGGER {table}_boundary_run BEFORE INSERT ON {table} BEGIN {run_check}; END", ()))
    return out


def _append_only(table: str) -> List[str]:
    return [f"CREATE TRIGGER {table}_no_update BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, '{table} rows are append-only'); END",
            f"CREATE TRIGGER {table}_no_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, '{table} rows are append-only'); END"]


class StoreRefused(ValueError):
    """The path is not a history store of this schema version (or not a file): nothing is opened or written."""


def _known(table: str) -> str:
    if table not in PRIMARY_KEYS:
        raise ValueError(f"{table!r} is not a table of the store")
    return table


def canonical(obj) -> str:
    """The one JSON text of obj that every hash of the package uses (sorted keys, no spaces, no NaN or infinity)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def sha256_of(obj) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


class Store:
    """The store at `path`: created with its schema and triggers when the file does not exist; otherwise its header must carry the id and
    the schema version."""

    def __init__(self, path, *, boundary=None, boundary_sha256=None):
        self.path = Path(path)
        bound = None
        if boundary is not None:                                    # HDR-4c-A: a bounded store is created only with a verified boundary
            from history_store.boundary import load
            if self.path.exists():
                raise StoreRefused(f"{self.path} exists: a boundary is given only when a store is created")
            bound = load(boundary, boundary_sha256)
        if self.path.exists():
            if not self.path.is_file():
                raise StoreRefused(f"{self.path} is not a file")
            with self.path.open("rb") as f:
                head = f.read(100)
            if len(head) < 100 or head[:16] != SQLITE_MAGIC or int.from_bytes(head[68:72], "big") != APPLICATION_ID:
                raise StoreRefused(f"{self.path} is not a history store (refused from its header, never opened)")
            version = int.from_bytes(head[60:64], "big")
            if version != SCHEMA_VERSION:
                raise StoreRefused(f"{self.path} is a history store of schema version {version}, not {SCHEMA_VERSION} (refused from its header, "
                                   "never opened or written)")
            self._conn = self._connect()
            return
        self._conn = self._connect()
        with self.transaction() as c:
            c.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            c.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            for stmt in _SCHEMA:
                c.execute(stmt)
            for table in ALL_TABLES:
                for stmt in _append_only(table):
                    c.execute(stmt)
            if bound is not None:
                for stmt, params in _bounded_schema(bound.boundary_id, bound.sha256):
                    c.execute(stmt, params)

    @property
    def bounded_sha256(self):
        """The boundary sha256 of a bounded store, or None (HDR-4c-A)."""
        if self._conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'store_boundary'").fetchone() is None:
            return None
        rows = self._conn.execute("SELECT boundary_sha256 FROM store_boundary").fetchall()
        return rows[0][0] if len(rows) == 1 else None

    def run_boundaries(self) -> Dict[str, str]:
        """{run_id: boundary_sha256} of a bounded store's ingest runs ({} for an unbounded store)."""
        if self._conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ingest_run_boundaries'").fetchone() is None:
            return {}
        return {r[0]: r[1] for r in self._conn.execute("SELECT run_id, boundary_sha256 FROM ingest_run_boundaries")}

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA recursive_triggers = ON")      # a REPLACE that deletes a row fires the delete trigger, which refuses it
        return conn

    @property
    def connection(self) -> sqlite3.Connection:
        return self._conn

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """All or nothing: the block's writes commit together, or an exception rolls every one of them back."""
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield self._conn
        except BaseException:
            if self._conn.in_transaction:
                self._conn.execute("ROLLBACK")
            raise
        self._conn.execute("COMMIT")

    def rows(self, table: str, where: str = "", params: Sequence = ()) -> List[dict]:
        """The rows of `table` in insertion order, as dicts; `where` is a fixed SQL condition with ? parameters."""
        pk = PRIMARY_KEYS[table]
        return [dict(r) for r in self._conn.execute(f"SELECT * FROM {table} {where} ORDER BY {pk}", tuple(params))]

    def insert(self, table: str, row: Dict) -> int:
        _known(table)
        cols = sorted(row)
        cur = self._conn.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})", [row[c] for c in cols])
        return cur.lastrowid

    def insert_if_absent(self, table: str, row: Dict) -> bool:
        """Insert unless a row with the same unique key exists (that row is left as it is); True when a row was inserted."""
        _known(table)
        cols = sorted(row)
        cur = self._conn.execute(f"INSERT OR IGNORE INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
                                 [row[c] for c in cols])
        return cur.rowcount == 1
