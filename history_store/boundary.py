"""
history_store/boundary.py - HDR-4c-A: the pinned fetch boundary, checked at every HDR layer, and the one quarantine writer (HDR-4c specification
chain r3 R3-1, r4 R4-2 / R4-4 / R4-7, r5 R5-3 / R5-4).

A boundary is one JSON file pinned by sha256. Every layer takes it as a path plus the expected sha256 and refuses BOUNDARY_PIN_MISMATCH when the
bytes do not hash to that value; no layer accepts a boundary object by value. Its fields: boundary_id, provider, endpoint, query_template (the
canonical query, every parameter fixed as text except {SYMBOLS}), universe_symbols, benchmark_symbols, first_session, last_session, storage_root,
and, for the benchmark's dividend and corporate-action records (route A), an optional `records` object {endpoint, query_template, symbols,
first_session, last_session}.

The checks (each refusal names its code; nothing is repaired):
  endpoint     the archived request equals the bars template with {SYMBOLS} a non-empty list of boundary symbols in boundary order, or the records
               template, each plus an optional trailing &page_token=<token>; else BOUNDARY_PARAMETER
  bars         the instrument id is <boundary_id>:<SYM>:<first_session> and SYM is the row's symbol and a boundary symbol (records bodies: a records
               symbol); else BOUNDARY_SYMBOL. The session lies in [first_session, last_session] (BOUNDARY_BEFORE_START, BOUNDARY_AFTER_END) and
               is a calendar session (NOT_A_SESSION). A calendar that does not cover the day or answers wrongly is the caller's fault, not the
               archive's: CALENDAR_REFUSED with the exception's type name, never quarantined
  events       only in records bodies; the instrument is a records symbol's; effective_session in the window; a known_at, if the key is there, is
               an ISO-8601 text with a date, a time and a zone (KNOWN_AT_INVALID, never quarantined) and its UTC date <= last_session
               (a conservative reading of its New York date). A record_session or pay_session after last_session is stored as
               {"status": "UNAVAILABLE", "reason": "AFTER_BOUNDARY"}, never as a date, and the event is kept (r6 R6-5)
quarantine(): only under a verified boundary and only for a refusal of the archive's own content (QUARANTINE_CODES); one canonical JSON line
appended to <storage_root>/quarantine.jsonl through the fixed temporary name quarantine.jsonl.tmp and os.replace. It never moves, copies or
deletes an archive; deleting one is the owner's act. A quarantined fetch id is refused on every later ingest (QUARANTINED).
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Set, Tuple

BOUNDARY_PIN_MISMATCH, BOUNDARY_INVALID = "BOUNDARY_PIN_MISMATCH", "BOUNDARY_INVALID"
BOUNDARY_REQUIRED, BOUNDARY_STORE_MISMATCH, BOUNDARY_STORAGE_ROOT = "BOUNDARY_REQUIRED", "BOUNDARY_STORE_MISMATCH", "BOUNDARY_STORAGE_ROOT"
BOUNDARY_PROVIDER, BOUNDARY_PARAMETER, BOUNDARY_SYMBOL = "BOUNDARY_PROVIDER", "BOUNDARY_PARAMETER", "BOUNDARY_SYMBOL"
BOUNDARY_AFTER_END, BOUNDARY_BEFORE_START, NOT_A_SESSION = "BOUNDARY_AFTER_END", "BOUNDARY_BEFORE_START", "NOT_A_SESSION"
QUARANTINED, BUILD_UNBOUNDED_STORE, BUILD_UNBOUNDED_OBSERVATION = "QUARANTINED", "BUILD_UNBOUNDED_STORE", "BUILD_UNBOUNDED_OBSERVATION"
KNOWN_AT_INVALID, CALENDAR_REFUSED = "KNOWN_AT_INVALID", "CALENDAR_REFUSED"          # refused and nothing stored, but never quarantined
QUARANTINE_CODES = (BOUNDARY_SYMBOL, BOUNDARY_AFTER_END, BOUNDARY_BEFORE_START, BOUNDARY_PROVIDER, BOUNDARY_PARAMETER, NOT_A_SESSION)
QUARANTINE_FILE, QUARANTINE_TMP = "quarantine.jsonl", "quarantine.jsonl.tmp"
AFTER_BOUNDARY = {"status": "UNAVAILABLE", "reason": "AFTER_BOUNDARY"}
FIELDS = ("boundary_id", "provider", "endpoint", "query_template", "universe_symbols", "benchmark_symbols", "first_session", "last_session",
          "storage_root")
RECORD_FIELDS = ("endpoint", "query_template", "symbols", "first_session", "last_session")
PAGE_TOKEN = "&page_token="


class BoundaryRefused(ValueError):
    """A boundary check failed (code: one of the module's codes); the caller stores nothing."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def _is_day(v) -> bool:
    return isinstance(v, str) and len(v) == 10 and v[4] == "-" and v[7] == "-" and (v[:4] + v[5:7] + v[8:]).isdigit()


@dataclass(frozen=True)
class Boundary:
    path: str
    sha256: str
    raw: bytes
    doc: dict

    @property
    def boundary_id(self) -> str:
        return self.doc["boundary_id"]

    @property
    def provider(self) -> str:
        return self.doc["provider"]

    @property
    def first_session(self) -> str:
        return self.doc["first_session"]

    @property
    def last_session(self) -> str:
        return self.doc["last_session"]

    @property
    def storage_root(self) -> str:
        return self.doc["storage_root"]

    @property
    def benchmark_symbols(self) -> Tuple[str, ...]:
        return tuple(self.doc["benchmark_symbols"])

    @property
    def symbols(self) -> Tuple[str, ...]:
        """The universe, then the benchmark, in boundary order."""
        return tuple(self.doc["universe_symbols"]) + tuple(self.doc["benchmark_symbols"])

    @property
    def records(self) -> Optional[dict]:
        return self.doc.get("records")


def load(path, sha256) -> Boundary:
    """The boundary at `path`, whose bytes must hash to `sha256` (BOUNDARY_PIN_MISMATCH) and whose fields must be the form above
    (BOUNDARY_INVALID)."""
    if not isinstance(sha256, str) or len(sha256) != 64:
        raise BoundaryRefused(BOUNDARY_PIN_MISMATCH, "the expected sha256 is 64 hex digits")
    try:
        raw = Path(path).read_bytes()
    except (OSError, TypeError) as exc:
        raise BoundaryRefused(BOUNDARY_PIN_MISMATCH, f"the boundary file is unreadable ({type(exc).__name__})") from exc
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise BoundaryRefused(BOUNDARY_PIN_MISMATCH, f"{path} does not hash to the pinned sha256")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise BoundaryRefused(BOUNDARY_INVALID, "not UTF-8 JSON") from exc
    if not isinstance(doc, dict) or any(k not in doc for k in FIELDS):
        raise BoundaryRefused(BOUNDARY_INVALID, f"the boundary needs {FIELDS}")
    syms = list(doc["universe_symbols"]) + list(doc["benchmark_symbols"]) if all(isinstance(doc[k], list) for k in ("universe_symbols", "benchmark_symbols")) else None
    if (not all(isinstance(doc[k], str) and doc[k] for k in ("boundary_id", "provider", "endpoint", "query_template", "storage_root"))
            or ":" in doc["boundary_id"] or doc["query_template"].count("{SYMBOLS}") != 1 or syms is None or not syms
            or not all(isinstance(s, str) and s and "," not in s for s in syms) or len(set(syms)) != len(syms)
            or not (_is_day(doc["first_session"]) and _is_day(doc["last_session"]) and doc["first_session"] <= doc["last_session"])):
        raise BoundaryRefused(BOUNDARY_INVALID, "a field is not of the boundary's form")
    rec = doc.get("records")
    if rec is not None and (not isinstance(rec, dict) or any(k not in rec for k in RECORD_FIELDS) or not isinstance(rec["symbols"], list)
                            or not set(rec["symbols"]) <= set(syms) or not (_is_day(rec["first_session"]) and _is_day(rec["last_session"]))
                            or not (doc["first_session"] <= rec["first_session"] <= rec["last_session"] <= doc["last_session"])):
        raise BoundaryRefused(BOUNDARY_INVALID, "the records object is not of the boundary's form")
    return Boundary(str(path), sha256, raw, doc)


def instrument_id(b: Boundary, symbol: str) -> str:
    return f"{b.boundary_id}:{symbol}:{b.first_session}"


def symbol_of(b: Boundary, iid) -> Optional[str]:
    """The symbol of an instrument id of this boundary's form, else None."""
    parts = iid.split(":") if isinstance(iid, str) else []
    return parts[1] if len(parts) == 3 and parts[0] == b.boundary_id and parts[2] == b.first_session and parts[1] else None


def endpoint_family(b: Boundary, endpoint: str) -> str:
    """"bars" or "records": the template the archived request equals (optionally plus one trailing page token); else BOUNDARY_PARAMETER."""
    path, sep, query = endpoint.partition("?") if isinstance(endpoint, str) else ("", "", "")
    if PAGE_TOKEN in query:
        query, token = query.rsplit(PAGE_TOKEN, 1)
        if not token or "&" in token or "=" in token:
            raise BoundaryRefused(BOUNDARY_PARAMETER, "a malformed page token")
    if sep and path == b.doc["endpoint"]:
        head, tail = b.doc["query_template"].split("{SYMBOLS}")
        if query.startswith(head) and query.endswith(tail) and len(query) > len(head) + len(tail):
            asked = query[len(head):len(query) - len(tail)].split(",")
            order = {s: k for k, s in enumerate(b.symbols)}
            if all(s in order for s in asked) and all(order[x] < order[y] for x, y in zip(asked, asked[1:])):
                return "bars"
    rec = b.records
    if sep and rec is not None and path == rec["endpoint"] and query == rec["query_template"]:
        return "records"
    raise BoundaryRefused(BOUNDARY_PARAMETER, f"the request {endpoint!r} is not the boundary's template")


def check_storage_root(b: Boundary, root) -> None:
    if Path(root).resolve() != Path(b.storage_root).resolve():
        raise BoundaryRefused(BOUNDARY_STORAGE_ROOT, f"the archive root {root} is not the boundary's storage_root")


def _window(b: Boundary, day: str, what: str) -> None:
    if day < b.first_session:
        raise BoundaryRefused(BOUNDARY_BEFORE_START, f"{what} {day} < {b.first_session}")
    if day > b.last_session:
        raise BoundaryRefused(BOUNDARY_AFTER_END, f"{what} {day} > {b.last_session}")


def check_bar(b: Boundary, calendar, family: str, iid: str, symbol: str, session: str) -> None:
    allowed = b.symbols if family == "bars" else tuple(b.records["symbols"])
    sym = symbol_of(b, iid)
    if sym is None or sym != symbol or sym not in allowed:
        raise BoundaryRefused(BOUNDARY_SYMBOL, f"bar {iid} {symbol}")
    _window(b, session, "bar session")
    try:
        ok = bool(calendar.is_session(session))
    except Exception as exc:  # noqa: BLE001 - whatever the calendar raises is the caller's fault, never the archive's
        raise BoundaryRefused(CALENDAR_REFUSED, type(exc).__name__) from exc
    if not ok:
        raise BoundaryRefused(NOT_A_SESSION, f"bar session {session}")


def check_event(b: Boundary, family: str, key: tuple, fields: dict) -> dict:
    """The event's fields as stored (post-boundary record and pay dates as AFTER_BOUNDARY), or a refusal."""
    iid, etype, effective, peid = key
    if family != "records":
        raise BoundaryRefused(BOUNDARY_PARAMETER, f"event {etype} {peid} outside a records response")
    sym = symbol_of(b, iid)
    if sym is None or sym not in b.records["symbols"]:
        raise BoundaryRefused(BOUNDARY_SYMBOL, f"event {iid} {etype} {peid}")
    _window(b, effective, "event effective_session")
    if "known_at" in fields:
        from datetime import datetime, timezone
        known = fields["known_at"]
        try:
            t = datetime.fromisoformat(known) if isinstance(known, str) else None
        except ValueError:
            t = None
        if t is None or t.tzinfo is None or t.utcoffset() is None:
            raise BoundaryRefused(KNOWN_AT_INVALID, f"event {peid} known_at is not an ISO-8601 time with a zone")
        if t.astimezone(timezone.utc).date().isoformat() > b.last_session:
            raise BoundaryRefused(BOUNDARY_AFTER_END, f"event {peid} known_at {known}")
    out = dict(fields)
    for k in ("record_session", "pay_session"):
        if _is_day(out.get(k)) and out[k] > b.last_session:
            out[k] = dict(AFTER_BOUNDARY)
    return out


def quarantine(storage_root, *, fetch_id: str, archive_sha256: str, boundary_sha256: str, layer: str, reason: str) -> None:
    """Append one line to <storage_root>/quarantine.jsonl (see the module text)."""
    if reason not in QUARANTINE_CODES or layer not in ("L1", "INGEST"):
        raise ValueError(f"quarantine is only for archive content ({QUARANTINE_CODES}) at L1 or INGEST")
    root = Path(storage_root)
    target, tmp = root / QUARANTINE_FILE, root / QUARANTINE_TMP
    old = target.read_bytes() if target.exists() else b""
    line = _canonical({"archive_sha256": archive_sha256, "boundary_sha256": boundary_sha256, "fetch_id": fetch_id, "layer": layer,
                       "reason": reason}) + "\n"
    with open(tmp, "wb") as f:
        f.write(old + line.encode("utf-8"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, target)


def quarantined(storage_root) -> Set[str]:
    p = Path(storage_root) / QUARANTINE_FILE
    if not p.exists():
        return set()
    return {json.loads(x)["fetch_id"] for x in p.read_text(encoding="utf-8").splitlines() if x.strip()}
