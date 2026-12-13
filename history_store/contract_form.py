"""
history_store/contract_form.py - HDR-4b: the contract's canonical form (HDC1 section 6.3), the injected contract identity, and the field
mapping of one series of a bound build (HDR's specification r3 section 3), shared by bundle.py and app_index.py.

The canonical form: UTF-8 JSON, sort_keys, separators (",", ":"), allow_nan=False, ensure_ascii=False; floats by repr; a missing value is
{"status", "reason"}; timestamps ISO-8601 UTC ending in Z; sessions YYYY-MM-DD. Orders: instruments by instrument_id; bars by
(instrument_id, session); gaps by (instrument_id, session, reason); events by (effective_session, event_id); membership by (universe_id,
session, instrument_id, action). The document is exactly {"manifest" (minus content_sha256), "instruments", "bars", "gaps", "events",
"membership", "scheduled_events"}, and content_sha256 is the sha256 of its bytes.

ContractIdentity(version, sha256, base_sha256) is passed in by the caller; this package holds no contract literal and checks form only.

The mapping (r3 section 3): one series is one (provider, feed) of the bound build; an instrument with bars under two feeds of the provider is
MULTI_SOURCE_SERIES. Written bars are the bound record's valid bars of the series; their raw values are the selected content's, their
factors the engine's under events_completeness COMPLETE and otherwise UNAVAILABLE (EVENTS_NOT_COMPLETE); known_at is the port's
close_utc(session); source_ref is the provenance observation's {file_sha256, body_sha256, index}. Gaps are the bound record's typed gaps of
the series, never recomputed. A selected event belongs to the series iff its instrument is written by the series and its stored provider is
the series' provider; every other one is counted as EVENT_OUTSIDE_SERIES (actions.py), never silently dropped. The fail-closed event rules
mirror the contract's schema (EVENT_FIELDS_MISSING); a key that is not the contract's for the type is FIELD_NOT_IN_CONTRACT.

HDR-4c-A (HDR-4c specification chain r2 sections 5.1 / 5.3 / 5.4, r3 R3-5, r5 R5-2, r6 R6-1 / R6-2 / R6-5):
  L-1        an instrument of the series with selected rows or gaps but no valid bar refuses the series in both writers:
             "INSTRUMENT_NO_VALID_BAR: <ids>" (the precedent form of "BUILD_NOT_REPRODUCIBLE: <detail>")
  start      the manifest's start_session is the least session of the written bars
  HISTORICAL only the bundle writer, only with the pinned boundary of a store bounded by it and a pinned owner licence record (load_licence_record):
             kind HISTORICAL; retrieved_at the latest retrieved_at of the written rows' sources; licence {licence_ref = the record's sha256,
             personal_research_use as the record states it, redistribution NONE}; every written bar re-checked against the boundary (symbol,
             window) and its observation's ingest run against the boundary sha256 (BOUNDARY_RUN_MISMATCH); the boundary's benchmark instruments get
             bars and an instrument row but no membership row. The app-index writer refuses HISTORICAL (APP_INDEX_HISTORICAL_REFUSED).
  route A    only on the caller's statement events_complete_for: the benchmark symbols whose records the caller states to be complete over the
             whole window. The statement is refused (TOTAL_RETURN_SCOPE_INVALID) unless it is a tuple or list of texts that names exactly the
             boundary's benchmark_symbols, each once, the boundary has a records object whose symbols hold every one of them, and the records
             window is the boundary's. The scope is then all benchmark instruments, and one without a written bar is refused: their bars take
             the engine's factors, every other bar's total_return_factor is UNAVAILABLE("DISTRIBUTIONS_NOT_IN_SCOPE"); checks 1-5 of r6 R6-1.4
             (else TOTAL_RETURN_SCOPE_INVALID); TOTAL_RETURN declared iff they hold; SPLIT_ADJUSTED keeps the whole-dataset rule. The scope is
             never in the manifest: the bundle writes total_return_scope.json beside boundary.json (extras). The ex-date factor-step check:
             between consecutive written sessions a scoped instrument's total_return_factor steps by exactly the product of the events in
             between, recomputed from each event (BENCHMARK_FACTOR_STEP_MISMATCH).
             LIMITATION: the statement is the caller's. Its form and its scope are checked here, not whether a response or a page is missing:
             the store keeps one row per event, so an absent records response leaves no trace. Before any real data the completeness of the
             records needs its own evidence and the owner's approval.
  route C    without a statement a HISTORICAL series has no scope: no TOTAL_RETURN, no total_return_scope.json and no float total_return_factor,
             whatever events_completeness says. A statement with another kind than HISTORICAL is a ValueError.
  dates      a record_session or pay_session the ingest stored as UNAVAILABLE (AFTER_BOUNDARY) is written as that object; the pay date raises
             PAY_DATE_UNKNOWN and the record date RECORD_DATE_AFTER_BOUNDARY as findings.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from history_store import VERSION
from history_store import actions as A
from history_store import boundary as BD
from history_store import factors as F
from history_store.builds import BuildNotPublished, BuildNotReproducible, bound_selection
from history_store.calendar_port import guard
from history_store.store import Store, canonical

ADAPTER = "HistoryStoreBundleWriter"
KIND = "SYNTHETIC"
EVENTS_COMPLETENESS = ("COMPLETE", "PARTIAL", "NONE")
PRICE_VIEWS = ("RAW_CLOSE", "RAW_OHL", "SPLIT_ADJUSTED", "TOTAL_RETURN")
UNIVERSE_ID = "STORE_BUILD_UNIVERSE"
FEED_RE = re.compile(r"^(CONSOLIDATED|SINGLE_VENUE:[A-Z0-9_]+)$")
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,11}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TYPE_FIELDS = ("ratio", "cash_amount", "cash_in_lieu_per_share", "child_instrument_id", "child_ratio", "cost_basis_allocation",
               "acquirer_instrument_id", "stock_ratio", "last_trade_session", "last_raw_price", "delisting_reason", "delisting_return")
NUMBER_FIELDS = ("ratio", "cash_amount", "cash_in_lieu_per_share", "child_ratio", "cost_basis_allocation", "stock_ratio", "last_raw_price",
                 "delisting_return")
APPLIES = {**{t: ("ratio", "cash_in_lieu_per_share") for t in F.SHARE_TYPES},
           "CASH_DIVIDEND": ("cash_amount",), "SPECIAL_DIVIDEND": ("cash_amount",),
           "SPIN_OFF": ("child_instrument_id", "child_ratio", "cost_basis_allocation", "cash_in_lieu_per_share"),
           "MERGER": ("acquirer_instrument_id", "stock_ratio", "cash_amount", "cash_in_lieu_per_share"),
           "DELISTING": ("last_trade_session", "last_raw_price", "delisting_reason", "delisting_return"),
           "SYMBOL_CHANGE": (), "TICKER_REUSE": ()}
COMMON_FIELDS = ("known_at", "record_session", "pay_session")

REFUSALS = ("BUILD_NOT_PUBLISHED", "BUILD_NOT_REPRODUCIBLE", "MULTI_SOURCE_SERIES", "FEED_NOT_CONTRACT_FORM", "EVENT_FIELDS_MISSING",
            "FIELD_NOT_IN_CONTRACT", "SYMBOL_HISTORY_NOT_SUPPORTED", "SYMBOL_NOT_CONTRACT_FORM", "SOURCE_PATH_COLLISION",
            "PROVIDER_SERIES_INVALID", "INSTRUMENT_NO_VALID_BAR", "APP_INDEX_HISTORICAL_REFUSED")     # HDR-4c-A: HISTORICAL_NOT_IN_HDR4B withdrawn
HISTORICAL_REFUSALS = ("BOUNDARY_REQUIRED", "BOUNDARY_PIN_MISMATCH", "BOUNDARY_INVALID", "BOUNDARY_STORE_MISMATCH", "BOUNDARY_SYMBOL",
                       "BOUNDARY_AFTER_END", "BOUNDARY_BEFORE_START", "BOUNDARY_RUN_MISMATCH", "LICENCE_RECORD_REQUIRED", "LICENCE_RECORD_PIN_MISMATCH",
                       "LICENCE_RECORD_INCONSISTENT", "TOTAL_RETURN_SCOPE_INVALID", "BENCHMARK_FACTOR_STEP_MISMATCH")
HISTORICAL = "HISTORICAL"
# the licence-evidence record's fields, held here because this package imports no other package (a test in tests/ asserts the two lists equal)
LICENCE_REQUIRED_FIELDS = ("provider", "evidence_source", "permitted_usage", "retention_rights", "expiry", "commercial_restrictions")
LICENCE_TYPED = ("t1_personal_noncommercial", "t2_non_professional", "t3_local_storage", "t3b_no_cloud_sync", "t10_records_permitted")
PERSONAL_RESEARCH_USE = ("CONFIRMED", "NOT_PERMITTED", "UNKNOWN")
DISTRIBUTIONS_NOT_IN_SCOPE = "DISTRIBUTIONS_NOT_IN_SCOPE"
RECORD_DATE_AFTER_BOUNDARY = "RECORD_DATE_AFTER_BOUNDARY"
FACTOR_STEP_TOLERANCE = 1e-9


class OutputRefused(ValueError):
    """A series cannot be written in the contract's form: the writer records a REFUSED build_outputs row and writes no file."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason, self.detail = reason, detail


@dataclass(frozen=True)
class ContractIdentity:
    """The contract a bundle names, injected by the caller (form checks only; no literal is held here)."""
    version: str
    sha256: str
    base_sha256: str

    def __post_init__(self):
        if not isinstance(self.version, str) or not self.version:
            raise ValueError("the contract version is a non-empty text")
        for k in ("sha256", "base_sha256"):
            if not isinstance(getattr(self, k), str) or not HEX64.match(getattr(self, k)):
                raise ValueError(f"the contract {k} is 64 lower-case hex digits")


# ------------------------------------------------------------------------------------------------ the canonical form
def dumps(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False).encode("utf-8")


def content_sha256(document: dict) -> str:
    return hashlib.sha256(dumps(document)).hexdigest()


def missing(status: str, reason: str) -> dict:
    return {"status": status, "reason": reason}


def unknown(reason: str) -> dict:
    return missing("UNKNOWN", reason)


def unavailable(reason: str) -> dict:
    return missing("UNAVAILABLE", reason)


def iso_z(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def output_name(build_hash: str, provider: str, feed: str) -> str:
    """The deterministic name of a series' output (a bundle folder; the app index adds .sqlite)."""
    return f"hs-{build_hash[:16]}-{hashlib.sha256(canonical([provider, feed]).encode('utf-8')).hexdigest()[:12]}"


def bar_order(row: dict) -> tuple:
    return row["instrument_id"], row["session"]


def gap_order(row: dict) -> tuple:
    return row["instrument_id"], row["session"], row["reason"]


def event_order(row: dict) -> tuple:
    return row["effective_session"], row["event_id"]


def membership_order(row: dict) -> tuple:
    return row["universe_id"], row["session"], row["instrument_id"], row["action"]


# ------------------------------------------------------------------------------------------------ the events (r3 section 3.5)
def _event_refused(e: dict, why: str) -> OutputRefused:
    return OutputRefused("EVENT_FIELDS_MISSING", f"{e['instrument_id']} {e['type']} {e['effective_session']} {e['provider_event_id']}: {why}")


def _number(e: dict, k: str, v) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise _event_refused(e, f"{k} is not a finite number")
    return float(v)


def contract_event(e: dict) -> dict:
    """The contract form of one selected event (fail closed)."""
    f, t = e["fields"], e["type"]
    extra = sorted(set(f) - set(COMMON_FIELDS) - set(APPLIES[t]))
    if extra:
        raise OutputRefused("FIELD_NOT_IN_CONTRACT", f"{e['instrument_id']} {t} {e['provider_event_id']}: {extra}")
    values: Dict[str, object] = {}
    for k in APPLIES[t]:
        if k not in f:
            continue
        if k in NUMBER_FIELDS:
            values[k] = _number(e, k, f[k])
        elif not isinstance(f[k], str) or not f[k] or (k == "last_trade_session" and not DAY.match(f[k])):
            raise _event_refused(e, f"{k} is not a non-empty text of the contract's form")
        else:
            values[k] = f[k]
    if t in F.SHARE_TYPES and not values.get("ratio", 0) > 0:
        raise _event_refused(e, "a share event needs a ratio > 0")
    if t in F.CASH_TYPES and not values.get("cash_amount", 0) > 0:
        raise _event_refused(e, "a cash event needs a cash_amount > 0")
    if t == "SPIN_OFF" and ("child_instrument_id" not in values or not values.get("child_ratio", 0) > 0):
        raise _event_refused(e, "a SPIN_OFF needs its child_instrument_id and a child_ratio > 0")
    if t == "MERGER":
        if "stock_ratio" not in values and "cash_amount" not in values:
            raise _event_refused(e, "a MERGER needs stock_ratio or cash_amount")
        if "stock_ratio" in values and (values["stock_ratio"] <= 0 or "acquirer_instrument_id" not in values):
            raise _event_refused(e, "a MERGER paid in stock needs a stock_ratio > 0 and its acquirer_instrument_id")
        if values.get("cash_amount", 0) < 0:
            raise _event_refused(e, "a MERGER's cash_amount is >= 0")
    if t == "DELISTING" and ("last_trade_session" not in values or not values.get("last_raw_price", 0) > 0):
        raise _event_refused(e, "a DELISTING needs last_trade_session and a last_raw_price > 0")
    if values.get("delisting_return", 0) < -1.0 or values.get("cash_in_lieu_per_share", 0) < 0 or not 0 <= values.get("cost_basis_allocation", 0) <= 1:
        raise _event_refused(e, "a value outside the contract's range")
    out = {"event_id": f"{e['instrument_id']}|{t}|{e['effective_session']}|{e['provider_event_id']}", "instrument_id": e["instrument_id"],
           "type": t, "effective_session": e["effective_session"]}
    if "known_at" in f:
        try:
            known = datetime.fromisoformat(f["known_at"]) if isinstance(f["known_at"], str) else None
        except ValueError:
            known = None
        if known is None or known.tzinfo is None or known.utcoffset() is None:
            raise _event_refused(e, "known_at is not an ISO-8601 time with a zone")
        out["known_at"], out["known_at_status"] = iso_z(known), "KNOWN"
    else:
        out["known_at"], out["known_at_status"] = unknown("NOT_IN_SOURCE"), "UNKNOWN"
    for k in ("record_session", "pay_session"):
        if k in f and f[k] == BD.AFTER_BOUNDARY:                                   # HDR-4c-A (r6 R6-5): stored UNAVAILABLE at ingest
            out[k] = dict(BD.AFTER_BOUNDARY)
            continue
        if k in f and not (isinstance(f[k], str) and DAY.match(f[k])):
            raise _event_refused(e, f"{k} is not YYYY-MM-DD")
        out[k] = f[k] if k in f else unknown("NOT_IN_SOURCE")
    for k in TYPE_FIELDS:
        out[k] = values.get(k, unknown("NOT_PROVIDED"))
    return out


# ------------------------------------------------------------------------------------------------ the series document
@dataclass(frozen=True)
class SeriesDocument:
    document: dict                 # the canonical document (manifest without content_sha256)
    findings: list                 # actions.py's findings of the series
    provenance: dict               # (instrument_id, session) -> the provenance observation of each written bar
    instrument_ids: list           # the written instruments, sorted
    extras: dict = field(default_factory=dict)     # HDR-4c-A: files beside the shards (boundary.json, total_return_scope.json) -> bytes
    scope: list = field(default_factory=list)      # HDR-4c-A: route A's total-return scope (instrument ids)


def load_licence_record(path, sha256) -> dict:
    """HDR-4c-A (r3 R3-5.1, HDR-D-12): the owner's licence record, pinned by sha256 (LICENCE_RECORD_PIN_MISMATCH), with the evidence fields and
    the owner-typed YES / NO answers T-1, T-2, T-3, T-3b and T-10; personal_research_use is CONFIRMED if and only if every typed answer is YES,
    NOT_PERMITTED is taken as written, anything else is LICENCE_RECORD_INCONSISTENT. No free-text field is interpreted."""
    try:
        raw = Path(path).read_bytes()
    except (OSError, TypeError) as exc:
        raise OutputRefused("LICENCE_RECORD_PIN_MISMATCH", f"unreadable ({type(exc).__name__})") from exc
    if not isinstance(sha256, str) or hashlib.sha256(raw).hexdigest() != sha256:
        raise OutputRefused("LICENCE_RECORD_PIN_MISMATCH", "the licence record does not hash to its pin")
    try:
        rec = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise OutputRefused("LICENCE_RECORD_INCONSISTENT", "not UTF-8 JSON") from exc
    if not isinstance(rec, dict) or any(k not in rec for k in LICENCE_REQUIRED_FIELDS + LICENCE_TYPED + ("personal_research_use",)):
        raise OutputRefused("LICENCE_RECORD_INCONSISTENT", "a required field is missing")
    typed = [rec[k] for k in LICENCE_TYPED]
    pru = rec["personal_research_use"]
    if any(t not in ("YES", "NO") for t in typed) or pru not in PERSONAL_RESEARCH_USE:
        raise OutputRefused("LICENCE_RECORD_INCONSISTENT", "a typed answer is not YES / NO, or personal_research_use is not of the form")
    if pru != "NOT_PERMITTED" and (pru == "CONFIRMED") != all(t == "YES" for t in typed):
        raise OutputRefused("LICENCE_RECORD_INCONSISTENT", "CONFIRMED if and only if T-1, T-2, T-3, T-3b and T-10 are all YES")
    out = {"sha256": sha256, "personal_research_use": pru}
    if pru == "CONFIRMED":                                       # the contract's CONFIRMED licence: the owner's file by sha256, by whom, on which day
        if not (isinstance(rec.get("confirmed_by"), str) and rec["confirmed_by"].strip() and isinstance(rec.get("confirmed_on"), str)
                and DAY.match(rec["confirmed_on"])):
            raise OutputRefused("LICENCE_RECORD_INCONSISTENT", "a CONFIRMED record names confirmed_by and confirmed_on (YYYY-MM-DD)")
        out.update(confirmed_by=rec["confirmed_by"], confirmed_on=rec["confirmed_on"])
    return out


def check_arguments(*, feed, provider_series, kind, writer="APP_INDEX") -> None:
    if kind == HISTORICAL and writer != "BUNDLE":
        raise OutputRefused("APP_INDEX_HISTORICAL_REFUSED", "the app-index writer writes SYNTHETIC only in HDR-4c-A")
    if kind not in (KIND, HISTORICAL):
        raise ValueError(f"kind is {KIND} or {HISTORICAL}, not {kind!r}")
    if not isinstance(feed, str) or not FEED_RE.match(feed):
        raise OutputRefused("FEED_NOT_CONTRACT_FORM", f"the feed {feed!r} is not CONSOLIDATED or SINGLE_VENUE:<NAME>")
    if not A.provider_series_valid(provider_series):
        raise OutputRefused("PROVIDER_SERIES_INVALID", "provider_series is None or {split / all: {instrument_id: {session: ratio > 0}}}")


def _check_historical(store: Store, bnd, valid: list, selected: dict) -> None:
    """HDR-4c-A (r3 R3-1.2 L4): every written bar re-checked against the boundary, then its observation's ingest run against its sha256."""
    for b in valid:
        sym = BD.symbol_of(bnd, b["instrument_id"])
        if sym is None or sym != b["symbol"] or sym not in bnd.symbols:
            raise OutputRefused("BOUNDARY_SYMBOL", f"{b['instrument_id']} {b['symbol']}")
        if b["session"] < bnd.first_session:
            raise OutputRefused("BOUNDARY_BEFORE_START", f"{b['instrument_id']} {b['session']}")
        if b["session"] > bnd.last_session:
            raise OutputRefused("BOUNDARY_AFTER_END", f"{b['instrument_id']} {b['session']}")
    runs = store.run_boundaries()
    seen: Dict[tuple, set] = {}
    for o in store.rows("bar_observations"):
        seen.setdefault((o["provider"], o["feed"], o["instrument_id"], o["session"], o["fetch_id"], o["file_sha256"], o["row_index"]), set()).add(o["run_id"])
    for b in valid:
        p = selected[(b["instrument_id"], b["session"])]["provenance"]
        key = (b["provider"], b["feed"], b["instrument_id"], b["session"], p["fetch_id"], p["file_sha256"], p["row_index"])
        if not any(runs.get(r) == bnd.sha256 for r in seen.get(key, ())):
            raise OutputRefused("BOUNDARY_RUN_MISMATCH", f"{b['instrument_id']} {b['session']}: no observation from a run under the boundary")


def _step_mismatch(iid: str, factors: dict, member: list, closes: dict) -> bool:
    """r6 R6-2: between consecutive written sessions p < s the ratio total_return_factor(p) / total_return_factor(s) must equal the product of
    the instrument's factor events with p < effective_session <= s, each recomputed from the event (a share event's ratio; a cash event's
    close(p) / (close(p) - cash_amount)); 1 where there is none."""
    days = sorted(s for (i, s) in factors if i == iid)
    events = [e for e in member if e["instrument_id"] == iid and e["type"] in F.FACTOR_TYPES]
    for p, s in zip(days, days[1:]):
        tp, ts = factors[(iid, p)]["total_return"], factors[(iid, s)]["total_return"]
        if not (isinstance(tp, float) and isinstance(ts, float)) or ts == 0:
            return True
        expected = 1.0
        for e in events:
            if not p < e["effective_session"] <= s:
                continue
            f = e["fields"]
            if e["type"] in F.SHARE_TYPES:
                expected *= float(f["ratio"])
            elif e["type"] in F.CASH_TYPES and closes.get((iid, p)) is not None and closes[(iid, p)] > float(f["cash_amount"]):
                expected *= closes[(iid, p)] / (closes[(iid, p)] - float(f["cash_amount"]))
            else:
                return True
        if abs((tp / ts) / expected - 1.0) > FACTOR_STEP_TOLERANCE:
            return True
    return False


def _scope_stated(bnd, events_complete_for) -> bool:
    """Whether the caller states the benchmark's records to be complete (the module text's route A). An empty tuple or list is no statement;
    anything else is one: a ValueError without a boundary (another kind than HISTORICAL), TOTAL_RETURN_SCOPE_INVALID unless it fits the
    boundary. It checks the statement's form, never whether a response or a page is missing."""
    listed = isinstance(events_complete_for, (tuple, list))
    if listed and not events_complete_for:
        return False
    if bnd is None:
        raise ValueError(f"events_complete_for is a statement for kind {HISTORICAL} only")
    if not listed or not all(isinstance(s, str) for s in events_complete_for):
        why = "events_complete_for is not a tuple or list of texts"
    elif sorted(events_complete_for) != sorted(bnd.benchmark_symbols):
        why = "events_complete_for does not name exactly the boundary's benchmark_symbols, each once"
    elif bnd.records is None:
        why = "the boundary has no records object"
    elif not set(bnd.benchmark_symbols) <= set(bnd.records["symbols"]):
        why = "records.symbols does not hold every benchmark symbol"
    elif (bnd.records["first_session"], bnd.records["last_session"]) != (bnd.first_session, bnd.last_session):
        why = "the records window is not the boundary's"
    else:
        return True
    raise OutputRefused("TOTAL_RETURN_SCOPE_INVALID", why)


def series_document(sel, *, build_hash: str, provider: str, feed: str, contract: ContractIdentity, calendar, events_completeness: str,
                    provider_series=None, historical=None, store=None, events_complete_for=()) -> SeriesDocument:
    """The canonical document of the series (provider, feed) of the bound selection `sel` (builds.bound_selection); `historical`: None, or
    (the loaded boundary, the loaded licence record) for the HISTORICAL bundle writer, with the `store` (HDR-4c-A); `events_complete_for`:
    the caller's statement of route A (the module text), only with `historical`."""
    if not isinstance(contract, ContractIdentity):
        raise TypeError("contract is a ContractIdentity")
    if events_completeness not in EVENTS_COMPLETENESS:
        raise ValueError(f"events_completeness is one of {EVENTS_COMPLETENESS}, not {events_completeness!r}")
    stated = _scope_stated(historical[0] if historical is not None else None, events_complete_for)
    cal = guard(calendar)
    feeds: Dict[str, set] = {}
    for b in sel.bars:
        if b["provider"] == provider:
            feeds.setdefault(b["instrument_id"], set()).add(b["feed"])
    mixed = sorted(i for i, fs in feeds.items() if feed in fs and len(fs) > 1)
    if mixed:
        raise OutputRefused("MULTI_SOURCE_SERIES", f"{mixed[:5]} have bars under more than one feed of {provider}")
    selected = {(b["instrument_id"], b["session"]): b for b in sel.bars if b["provider"] == provider and b["feed"] == feed}
    valid = sorted((b for b in sel.record["bars"] if b["provider"] == provider and b["feed"] == feed), key=bar_order)
    ids = sorted({b["instrument_id"] for b in valid})
    present = {i for i, _s in selected} | {g["instrument_id"] for g in sel.record["gaps"] if g["provider"] == provider and g["feed"] == feed}
    no_valid = sorted(present - set(ids))
    if no_valid:                                                                   # HDR-4c-A, L-1 (OD-4C-1 (b)): fail closed, both writers
        raise OutputRefused(f"INSTRUMENT_NO_VALID_BAR: {','.join(no_valid)}")
    first, symbols = {}, {}
    for b in valid:
        first.setdefault(b["instrument_id"], b["session"])
        symbols.setdefault(b["instrument_id"], set()).add(b["symbol"])
    for iid in ids:
        if len(symbols[iid]) > 1:
            raise OutputRefused("SYMBOL_HISTORY_NOT_SUPPORTED", f"{iid} has the symbols {sorted(symbols[iid])}")
        if not SYMBOL_RE.match(next(iter(symbols[iid]))):
            raise OutputRefused("SYMBOL_NOT_CONTRACT_FORM", f"{iid}: {next(iter(symbols[iid]))!r}")
    bnd, lic = historical if historical is not None else (None, None)
    if bnd is not None:
        _check_historical(store, bnd, valid, selected)
    benchmark = {i for i in ids if bnd is not None and BD.symbol_of(bnd, i) in bnd.benchmark_symbols}
    scope = sorted(benchmark) if stated else []                                    # route C: without a statement there is no scope
    member =[e for e in sel.events if e["instrument_id"] in first and e["provider"] == provider]
    excluded = [e for e in sel.events if not (e["instrument_id"] in first and e["provider"] == provider)]
    events = sorted((contract_event(e) for e in member), key=event_order)
    as_of = max(b["session"] for b in valid) if valid else None
    engine = F.compute([{"instrument_id": b["instrument_id"], "session": b["session"], "close": b["close"]} for b in valid], member, cal, as_of) \
        if valid else {}
    factors = {k: {"split": s, "total_return": t} for k, (s, t) in engine.items()}
    for_findings = [dict(e, fields={k: v for k, v in e["fields"].items() if not (k == "pay_session" and v == BD.AFTER_BOUNDARY)}) for e in member]
    findings = A.findings(written=ids, member_events=for_findings, excluded_events=excluded, factors=factors, events_completeness=events_completeness,
                          provider_series=provider_series)
    late = [A._finding(RECORD_DATE_AFTER_BOUNDARY, e["instrument_id"], e["effective_session"], f"{e['type']} {e['provider_event_id']}")
            for e in member if e["fields"].get("record_session") == BD.AFTER_BOUNDARY]
    if late:
        findings = sorted(findings + late, key=lambda f: (f["code"], f["instrument_id"] or "", f["session"] or "", f["detail"]))
    complete = events_completeness == "COMPLETE"
    provenance, bars = {}, []
    for b in valid:
        key = (b["instrument_id"], b["session"])
        prov = selected[key]["provenance"]
        provenance[key] = prov
        if key[0] in scope:                                                        # route A: the scoped benchmark takes the engine's factors
            split, total = factors[key]["split"], factors[key]["total_return"]
        else:
            split = factors[key]["split"] if complete else unavailable("EVENTS_NOT_COMPLETE")
            if bnd is not None and (complete or bnd.records is not None):          # HISTORICAL outside the scope: never a number
                total = unavailable(DISTRIBUTIONS_NOT_IN_SCOPE)
            else:
                total = factors[key]["total_return"] if complete else unavailable("EVENTS_NOT_COMPLETE")
        bars.append({"instrument_id": key[0], "session": key[1], "raw_open": float(b["open"]), "raw_high": float(b["high"]),
                     "raw_low": float(b["low"]), "raw_close": float(b["close"]), "raw_volume": float(b["volume"]), "split_factor": split,
                     "total_return_factor": total, "volume_feed": feed, "price_source": feed, "known_at": iso_z(cal.close_utc(key[1])),
                     "source_ref": {"file_sha256": prov["file_sha256"], "body_sha256": prov["body_sha256"], "index": prov["row_index"]}})
    gaps = sorted(({"instrument_id": g["instrument_id"], "session": g["session"], "reason": g["reason"]} for g in sel.record["gaps"]
                   if g["provider"] == provider and g["feed"] == feed and g["instrument_id"] in first), key=gap_order)
    files: Dict[str, tuple] = {}
    for prov in list(provenance.values()) + [e["provenance"] for e in member]:
        path = f"{prov['retrieved_at'][:10]}/{prov['fetch_id']}.json.gz"
        entry = (prov["file_sha256"], prov["body_sha256"])
        if files.setdefault(path, entry) != entry:
            raise OutputRefused("SOURCE_PATH_COLLISION", f"two archive files share the path {path}")
    source_files = [{"path": p, "file_sha256": fs, "body_sha256": bs} for p, (fs, bs) in sorted(files.items(), key=lambda x: (x[0], x[1][0]))]
    views = ["RAW_CLOSE"]
    if all(isinstance(b["raw_open"], float) and isinstance(b["raw_high"], float) and isinstance(b["raw_low"], float) for b in bars):
        views.append("RAW_OHL")
    if complete and all(isinstance(f["split"], float) for f in factors.values()):
        views.append("SPLIT_ADJUSTED")
    if stated:
        ok = (scope == sorted(BD.instrument_id(bnd, s) for s in bnd.benchmark_symbols)                 # check 1: every benchmark, with a written bar
              and all(isinstance(x["total_return_factor"], float) for x in bars if x["instrument_id"] in scope)                         # check 2
              and all(x["total_return_factor"] == unavailable(DISTRIBUTIONS_NOT_IN_SCOPE) for x in bars if x["instrument_id"] not in scope)   # 3
              and "SPLIT_ADJUSTED" not in views)                                                                                         # check 5
        if not ok:
            raise OutputRefused("TOTAL_RETURN_SCOPE_INVALID", f"route A's checks 1-5 fail for the scope {scope}")
        closes = {(b["instrument_id"], b["session"]): float(b["close"]) for b in valid}
        bad = [i for i in scope if _step_mismatch(i, factors, member, closes)]
        if bad:
            raise OutputRefused("BENCHMARK_FACTOR_STEP_MISMATCH", f"{bad}")
        views.append("TOTAL_RETURN")                                                                                                     # check 4
    elif bnd is None and complete and all(isinstance(f["total_return"], float) for f in factors.values()):         # SYNTHETIC only
        views.append("TOTAL_RETURN")
    no_bars = unavailable("NO_BARS")
    sources = [p["retrieved_at"] for p in provenance.values()] + [e["provenance"]["retrieved_at"] for e in member]
    manifest = {"dataset_id": f"hs-build:{build_hash}:{provider}:{feed}", "contract_version": contract.version, "contract_sha256": contract.sha256,
                "contract_base_sha256": contract.base_sha256, "kind": HISTORICAL if bnd is not None else KIND, "provider": provider, "adapter": ADAPTER,
                "adapter_version": VERSION, "source_files": source_files,
                "start_session": min(b["session"] for b in valid) if valid else no_bars,                  # HDR-4c-A (r2 5.4): the least session
                "end_session": as_of if valid else no_bars, "instrument_count": len(ids), "price_views_available": views, "volume_feed": feed,
                "price_source": feed, "membership_basis": "FIXED_CURRENT_UNIVERSE", "events_completeness": events_completeness,
                "adjustment_as_of": as_of if valid else no_bars,
                "retrieved_at": iso_z(datetime.fromisoformat(max(sources))) if bnd is not None and sources else unavailable("SYNTHETIC"),
                "licence": ({"licence_ref": lic["sha256"], "personal_research_use": lic["personal_research_use"], "redistribution": "NONE",
                             **({"licence_file_sha256": lic["sha256"], "confirmed_by": lic["confirmed_by"], "confirmed_on": lic["confirmed_on"]}
                                if lic["personal_research_use"] == "CONFIRMED" else {})}
                            if bnd is not None else
                            {"licence_ref": unknown("NO_LICENCE_FILE"), "personal_research_use": "UNKNOWN", "redistribution": "NONE"}),
                "data_exposure": unknown("NO_EXPOSURE_RECORD")}
    instruments = [{"instrument_id": iid, "symbol_history": [{"symbol": next(iter(symbols[iid])), "valid_from_session": first[iid],
                                                              "valid_to_session": None}],
                    "symbol_history_status": "UNKNOWN", "asset_type": unknown("NOT_IN_SOURCE"), "listing": unknown("NOT_IN_SOURCE"),
                    "sector": unknown("NOT_IN_SOURCE"), "issuer_id": unknown("NOT_IN_SOURCE")} for iid in ids]
    membership = sorted(({"universe_id": UNIVERSE_ID, "instrument_id": iid, "session": first[iid], "action": "ADD",
                          "known_at": unknown("FIXED_CURRENT_UNIVERSE")} for iid in ids if iid not in benchmark), key=membership_order)
    document = {"manifest": manifest, "instruments": instruments, "bars": bars, "gaps": gaps, "events": events, "membership": membership,
                "scheduled_events": unavailable("EARNINGS_DATA_UNAVAILABLE")}
    extras = {}
    if bnd is not None:                                                            # HDR-4c-A: the boundary copy and route A's scope file
        extras["boundary.json"] = bnd.raw
        if scope:
            extras["total_return_scope.json"] = dumps({"boundary_sha256": bnd.sha256, "scope": scope})
    return SeriesDocument(document, findings, provenance, ids, extras, scope)


# ------------------------------------------------------------------------------------------------ shared by the two writers
def prepare(store: Store, build_hash: str, *, provider, feed, contract, calendar, events_completeness, provider_series, kind, writer="APP_INDEX",
            boundary=None, boundary_sha256=None, licence_record=None, licence_sha256=None, events_complete_for=()):
    """(the bound selection, the series document), or OutputRefused with the reason a writer records. HDR-4c-A: HISTORICAL only for the
    bundle writer (writer="BUNDLE"), with the pinned boundary of the store (BOUNDARY_REQUIRED, BOUNDARY_STORE_MISMATCH and the boundary's
    own codes) and a pinned licence record (LICENCE_RECORD_REQUIRED and load_licence_record's codes); events_complete_for is the caller's
    statement of route A (the module text), a ValueError with another kind."""
    check_arguments(feed=feed, provider_series=provider_series, kind=kind, writer=writer)
    historical = None
    if kind != HISTORICAL:
        _scope_stated(None, events_complete_for)
    if kind == HISTORICAL:
        if boundary is None:
            raise OutputRefused("BOUNDARY_REQUIRED", "a HISTORICAL bundle takes the pinned boundary")
        try:
            bnd = BD.load(boundary, boundary_sha256)
        except BD.BoundaryRefused as exc:
            raise OutputRefused(exc.code, exc.detail) from exc
        if store.bounded_sha256 != bnd.sha256:
            raise OutputRefused("BOUNDARY_STORE_MISMATCH", "the store is not bounded by this boundary")
        if licence_record is None:
            raise OutputRefused("LICENCE_RECORD_REQUIRED", "a HISTORICAL bundle takes the owner's pinned licence record")
        historical = (bnd, load_licence_record(licence_record, licence_sha256))
    try:
        sel = bound_selection(store, build_hash, calendar)
    except BuildNotPublished as exc:
        raise OutputRefused("BUILD_NOT_PUBLISHED", str(exc)) from exc
    except BuildNotReproducible as exc:
        raise OutputRefused(f"BUILD_NOT_REPRODUCIBLE: {exc.detail}") from exc
    return sel, series_document(sel, build_hash=build_hash, provider=provider, feed=feed, contract=contract, calendar=calendar,
                                events_completeness=events_completeness, provider_series=provider_series, historical=historical, store=store,
                                events_complete_for=events_complete_for)


def record_output(store: Store, *, kind: str, build_hash: str, build_seq: Optional[int], provider: str, feed: str, status: str,
                  reason: Optional[str], content_sha256: Optional[str], file_sha256: Optional[str], name: Optional[str], findings: List[dict],
                  recorded_at: str) -> dict:
    row = {"build_seq": build_seq, "build_hash": build_hash, "kind": kind, "provider": provider, "feed": feed, "status": status, "reason": reason,
           "content_sha256": content_sha256, "file_sha256": file_sha256, "name": name, "findings_json": dumps(findings).decode("utf-8"),
           "recorded_at": recorded_at}
    with store.transaction():
        store.insert("build_outputs", row)
    return {k: row[k] for k in ("status", "reason", "content_sha256", "file_sha256", "name")} | {"findings": findings}


def refused(store: Store, exc: OutputRefused, *, kind: str, build_hash: str, provider: str, feed: str, recorded_at: str) -> dict:
    rows = store.rows("builds", "WHERE build_hash = ?", (build_hash,))
    return record_output(store, kind=kind, build_hash=build_hash, build_seq=rows[-1]["build_seq"] if rows else None, provider=str(provider),
                         feed=str(feed), status="REFUSED", reason=exc.reason, content_sha256=None, file_sha256=None, name=None, findings=[],
                         recorded_at=recorded_at)
