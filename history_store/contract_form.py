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
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

from history_store import VERSION
from history_store import actions as A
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
            "PROVIDER_SERIES_INVALID", "HISTORICAL_NOT_IN_HDR4B")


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


def check_arguments(*, feed, provider_series, kind) -> None:
    if kind == "HISTORICAL":
        raise OutputRefused("HISTORICAL_NOT_IN_HDR4B", "HDR-4b writes synthetic bundles only")
    if kind != KIND:
        raise ValueError(f"kind is {KIND} (or HISTORICAL, which HDR-4b refuses), not {kind!r}")
    if not isinstance(feed, str) or not FEED_RE.match(feed):
        raise OutputRefused("FEED_NOT_CONTRACT_FORM", f"the feed {feed!r} is not CONSOLIDATED or SINGLE_VENUE:<NAME>")
    if not A.provider_series_valid(provider_series):
        raise OutputRefused("PROVIDER_SERIES_INVALID", "provider_series is None or {split / all: {instrument_id: {session: ratio > 0}}}")


def series_document(sel, *, build_hash: str, provider: str, feed: str, contract: ContractIdentity, calendar, events_completeness: str,
                    provider_series=None) -> SeriesDocument:
    """The canonical document of the series (provider, feed) of the bound selection `sel` (builds.bound_selection)."""
    if not isinstance(contract, ContractIdentity):
        raise TypeError("contract is a ContractIdentity")
    if events_completeness not in EVENTS_COMPLETENESS:
        raise ValueError(f"events_completeness is one of {EVENTS_COMPLETENESS}, not {events_completeness!r}")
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
    first, symbols = {}, {}
    for b in valid:
        first.setdefault(b["instrument_id"], b["session"])
        symbols.setdefault(b["instrument_id"], set()).add(b["symbol"])
    for iid in ids:
        if len(symbols[iid]) > 1:
            raise OutputRefused("SYMBOL_HISTORY_NOT_SUPPORTED", f"{iid} has the symbols {sorted(symbols[iid])}")
        if not SYMBOL_RE.match(next(iter(symbols[iid]))):
            raise OutputRefused("SYMBOL_NOT_CONTRACT_FORM", f"{iid}: {next(iter(symbols[iid]))!r}")
    member = [e for e in sel.events if e["instrument_id"] in first and e["provider"] == provider]
    excluded = [e for e in sel.events if not (e["instrument_id"] in first and e["provider"] == provider)]
    events = sorted((contract_event(e) for e in member), key=event_order)
    as_of = max(b["session"] for b in valid) if valid else None
    engine = F.compute([{"instrument_id": b["instrument_id"], "session": b["session"], "close": b["close"]} for b in valid], member, cal, as_of) \
        if valid else {}
    factors = {k: {"split": s, "total_return": t} for k, (s, t) in engine.items()}
    findings = A.findings(written=ids, member_events=member, excluded_events=excluded, factors=factors, events_completeness=events_completeness,
                          provider_series=provider_series)
    complete = events_completeness == "COMPLETE"
    provenance, bars = {}, []
    for b in valid:
        key = (b["instrument_id"], b["session"])
        prov = selected[key]["provenance"]
        provenance[key] = prov
        if complete:
            split, total = factors[key]["split"], factors[key]["total_return"]
        else:
            split = total = unavailable("EVENTS_NOT_COMPLETE")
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
    if complete and all(isinstance(f["total_return"], float) for f in factors.values()):
        views.append("TOTAL_RETURN")
    no_bars = unavailable("NO_BARS")
    manifest = {"dataset_id": f"hs-build:{build_hash}:{provider}:{feed}", "contract_version": contract.version, "contract_sha256": contract.sha256,
                "contract_base_sha256": contract.base_sha256, "kind": KIND, "provider": provider, "adapter": ADAPTER, "adapter_version": VERSION,
                "source_files": source_files, "start_session": valid[0]["session"] if valid else no_bars,
                "end_session": as_of if valid else no_bars, "instrument_count": len(ids), "price_views_available": views, "volume_feed": feed,
                "price_source": feed, "membership_basis": "FIXED_CURRENT_UNIVERSE", "events_completeness": events_completeness,
                "adjustment_as_of": as_of if valid else no_bars, "retrieved_at": unavailable("SYNTHETIC"),
                "licence": {"licence_ref": unknown("NO_LICENCE_FILE"), "personal_research_use": "UNKNOWN", "redistribution": "NONE"},
                "data_exposure": unknown("NO_EXPOSURE_RECORD")}
    instruments = [{"instrument_id": iid, "symbol_history": [{"symbol": next(iter(symbols[iid])), "valid_from_session": first[iid],
                                                              "valid_to_session": None}],
                    "symbol_history_status": "UNKNOWN", "asset_type": unknown("NOT_IN_SOURCE"), "listing": unknown("NOT_IN_SOURCE"),
                    "sector": unknown("NOT_IN_SOURCE"), "issuer_id": unknown("NOT_IN_SOURCE")} for iid in ids]
    membership = sorted(({"universe_id": UNIVERSE_ID, "instrument_id": iid, "session": first[iid], "action": "ADD",
                          "known_at": unknown("FIXED_CURRENT_UNIVERSE")} for iid in ids), key=membership_order)
    document = {"manifest": manifest, "instruments": instruments, "bars": bars, "gaps": gaps, "events": events, "membership": membership,
                "scheduled_events": unavailable("EARNINGS_DATA_UNAVAILABLE")}
    return SeriesDocument(document, findings, provenance, ids)


# ------------------------------------------------------------------------------------------------ shared by the two writers
def prepare(store: Store, build_hash: str, *, provider, feed, contract, calendar, events_completeness, provider_series, kind):
    """(the bound selection, the series document), or OutputRefused with the reason a writer records."""
    check_arguments(feed=feed, provider_series=provider_series, kind=kind)
    try:
        sel = bound_selection(store, build_hash, calendar)
    except BuildNotPublished as exc:
        raise OutputRefused("BUILD_NOT_PUBLISHED", str(exc)) from exc
    except BuildNotReproducible as exc:
        raise OutputRefused(f"BUILD_NOT_REPRODUCIBLE: {exc.detail}") from exc
    return sel, series_document(sel, build_hash=build_hash, provider=provider, feed=feed, contract=contract, calendar=calendar,
                                events_completeness=events_completeness, provider_series=provider_series)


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
