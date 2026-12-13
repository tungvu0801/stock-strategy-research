"""
history_store/report.py - M-P (PAR1 parts 3, 4 and 5, PAR1_DATA_PACKAGE.md): the coverage report, the storage section and the canonical data-quality
report file hdr_quality_report_v1. Data facts only: no bar or performance value (HDR-D-27). The golden example is
tests/fixtures/hdr4c_a/par1/Q-GOLD.hdr_quality_report_v1.json.

  coverage(selection, calendar, boundary)
      selection: a builds.Selection (bound_selection). The expected window is the boundary's, up to the last session closed by the build's
      cut-off, for every boundary symbol: a missing head, a missing tail or an instrument with no bar at all is counted, never hidden. Per
      instrument: first_session and last_session (of that window), expected_sessions (the calendar's sessions in it), observed_bars (valid bars),
      coverage_ratio = observed / (expected - declared HALT and SUSPENDED gaps), gaps_by_reason (validate.py's rule), runs_2_or_more, status:
      COVERED, or INSUFFICIENT_DATA when the calendar does not cover a day of the window or no session of it has closed; its expected_sessions,
      coverage_ratio, gaps_by_reason and runs_2_or_more are then null, never assumed (observed_bars stays). Totals over the universe; the
      boundary's benchmark symbols in a separate "benchmarks" list (HDR-D-20); the build hash. A ratio with nothing expected is null. Bars outside
      the boundary (OUTSIDE_BOUNDARY) or under more than one (provider, feed) (SERIES_MISMATCH) are refused.
  storage_section(layer_bytes, *, free_bytes, min_free_bytes)
      {"bytes": {archive, store, bundles, app_index}, "free_bytes", "min_free_bytes", "state": OK or LOW}; min_free_bytes is required, no
      default (MIN_FREE_BYTES_REQUIRED), and so is free_bytes (FREE_BYTES_REQUIRED).
  measure_storage(storage_root, *, min_free_bytes, free_bytes=None)
      the same section with the bytes MEASURED from the files of each layer (archive/, store.sqlite and its -wal/-shm/-journal, bundles/,
      app_index/). The caller measures the disk and passes free_bytes: the package imports no module that can (the X01 import list).
  quality_report(store_path, build_hash, calendar, boundary, *, kind, provider, feed, storage, licence, events_completeness, as_of,
                 dataset_label, out_dir, licence_record=None, licence_sha256=None)
      writes <out_dir>/reports/hdr_quality_report_v1.<build_hash>.json, the canonical JSON (store.canonical, no trailing newline) of the
      report, and returns {"path", "sha256", "report"}. It opens the store read-only, in one read transaction, and re-selects the build (any
      status), which must reproduce its record. Findings: the record's BLOCK and WARN codes; the two output refusals of r6 R6-1.4 / R6-2 that
      stand for the series (BLOCK, the rule below); the corporate-action findings of contract_form.py, without its provider cross-checks.
      Result: BLOCK, else INSUFFICIENT_DATA (the coverage is, or the universe has no observed bar), else WARN (a WARN finding, a
      corporate-action finding, a run of 2 or more gap sessions in the window, or storage LOW), else PASS. as_of and dataset_label are the two
      keys Train 2's D-BE-7 asked of HDR.
      The caller's labels are checked; a refused one writes nothing: the provider is the boundary's (BOUNDARY_PROVIDER); HISTORICAL needs a
      store bounded by this boundary (BOUNDARY_STORE_MISMATCH); as_of is not before the build's cut-off (AS_OF_BEFORE_CUTOFF); licence
      CONFIRMED needs a licence record, given by path and sha256 (LICENCE_RECORD_REQUIRED), that contract_form.load_licence_record accepts (its
      own codes) as CONFIRMED (LICENCE_RECORD_NOT_CONFIRMED). With licence NOT_CONFIRMED a given record is not read and changes nothing.
      The rule of the output refusals: a refusal with one of OUTPUT_REFUSALS among the BUNDLE rows of the series (same build, provider and
      feed) stands, each code once; rows refused for another reason are ignored. A later WRITTEN row clears it only for a SYNTHETIC report. For
      a HISTORICAL report it stands for good, because the store does not record the written kind, and no argument clears it. The absence of a
      refusal proves nothing: a build without a bundle write is not evaluated.
"""
from __future__ import annotations

import hashlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from history_store import VERSION
from history_store import actions as AC
from history_store import boundary as BD
from history_store import builds as B
from history_store import contract_form as CF
from history_store import validate as V
from history_store.archive import utc_text
from history_store.calendar_port import CalendarNotCovered, guard
from history_store.increment import first_uncovered_day
from history_store.store import Store, canonical, sha256_of

FORMAT = "hdr_quality_report_v1"
LAYERS = ("archive", "store", "bundles", "app_index")
MIN_FREE_BYTES_REQUIRED = "MIN_FREE_BYTES_REQUIRED"
FREE_BYTES_REQUIRED, LAYER_BYTES_INVALID, STORAGE_ROOT_MISSING = "FREE_BYTES_REQUIRED", "LAYER_BYTES_INVALID", "STORAGE_ROOT_MISSING"
STORE_MISSING, BUILD_UNKNOWN, ARGUMENT_INVALID = "STORE_MISSING", "BUILD_UNKNOWN", "ARGUMENT_INVALID"
OUTSIDE_BOUNDARY, SERIES_MISMATCH, BOUNDARY_STORE_MISMATCH = "OUTSIDE_BOUNDARY", "SERIES_MISMATCH", "BOUNDARY_STORE_MISMATCH"
BOUNDARY_PROVIDER, AS_OF_BEFORE_CUTOFF = "BOUNDARY_PROVIDER", "AS_OF_BEFORE_CUTOFF"
LICENCE_RECORD_REQUIRED, LICENCE_RECORD_NOT_CONFIRMED = "LICENCE_RECORD_REQUIRED", "LICENCE_RECORD_NOT_CONFIRMED"
PASS, WARN, BLOCK, INSUFFICIENT = "PASS", "WARN", "BLOCK", "INSUFFICIENT_DATA"
COVERED, OK, LOW = "COVERED", "OK", "LOW"
DECLARED_GAPS = ("HALT", "SUSPENDED")                                      # declared by the provider: out of the ratio's denominator
OUTPUT_REFUSALS = ("TOTAL_RETURN_SCOPE_INVALID", "BENCHMARK_FACTOR_STEP_MISMATCH")
LICENCE_STATES = ("CONFIRMED", "NOT_CONFIRMED")
HOLDS = {"backfill": "NO-GO", "probe": "HOLD"}


class ReportRefused(ValueError):
    """A report input is refused (code); nothing is written."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


def _require(ok: bool, code: str, detail: str = "") -> None:
    if not ok:
        raise ReportRefused(code, detail)


class _ReadOnlyStore(Store):
    """The history store at an existing path behind a read-only connection, with the header checks of Store and one read transaction, so every
    read of a report sees one state of the file. Nothing is created and any write raises."""

    def __init__(self, path):
        _require(Path(path).is_file(), STORE_MISSING, f"{path} is not a file")
        super().__init__(path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        return conn


def _tally(codes: Iterable[str]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for c in codes:
        out[c] = out.get(c, 0) + 1
    return dict(sorted(out.items()))


# ---------------------------------------------------------------------------------------------------------------- part 4: coverage
def _window_end(cal, cutoff: str, boundary) -> Optional[str]:
    """The last day of the expected window: the boundary's last session, or the last session closed by the cut-off when that is earlier. None
    when no session of the window had closed by the cut-off. CalendarNotCovered when the calendar does not cover the cut-off's day."""
    if cutoff[:10] > boundary.last_session:
        return boundary.last_session
    closed = cal.last_session_closed_by(datetime.fromisoformat(cutoff.replace("Z", "+00:00")).astimezone(timezone.utc))
    return closed if closed is not None and closed >= boundary.first_session else None


def _entry(iid: str, symbol: str, window: tuple, sessions: Optional[List[str]], status_of: dict, valid: set) -> dict:
    """The coverage of one instrument over `sessions` (None: not computable)."""
    out = {"instrument_id": iid, "symbol": symbol, "first_session": window[0], "last_session": window[1]}
    if sessions is None:
        return {**out, "expected_sessions": None, "observed_bars": sum(1 for i, _s in valid if i == iid), "coverage_ratio": None,
                "gaps_by_reason": None, "runs_2_or_more": None, "status": INSUFFICIENT}
    reasons, runs, run = [], 0, 0
    for s in sessions:
        if (iid, s) in valid:
            run = 0
            continue
        status = status_of.get((iid, s))                                   # validate.py's typed gaps: no row, an insane bar, or the row's status
        reasons.append("NO_BAR" if status is None else ("REMOVED_INVALID" if status == "BAR" else status))
        run += 1
        runs += run == V.GAP_WARN_SESSIONS                                 # counted once, when the run reaches the length
    gaps, observed = _tally(reasons), len(sessions) - len(reasons)
    return {**out, "expected_sessions": len(sessions), "observed_bars": observed, "coverage_ratio": _ratio(observed, len(sessions), gaps),
            "gaps_by_reason": gaps, "runs_2_or_more": runs, "status": COVERED}


def _ratio(observed: int, expected: int, gaps: Dict[str, int]) -> Optional[float]:
    due = expected - sum(gaps.get(r, 0) for r in DECLARED_GAPS)
    return observed / due if due > 0 else None


def coverage(selection, calendar, boundary) -> dict:
    """The coverage section of one build (see the module text)."""
    cal = guard(calendar)
    _require(len({(b["provider"], b["feed"]) for b in selection.bars}) <= 1, SERIES_MISMATCH, "the build holds more than one (provider, feed)")
    for b in selection.bars:
        _require(BD.symbol_of(boundary, b["instrument_id"]) in boundary.symbols and boundary.first_session <= b["session"] <= boundary.last_session,
                 OUTSIDE_BOUNDARY, f"{b['instrument_id']} {b['session']}")
    first, sessions = boundary.first_session, None
    try:
        last = _window_end(cal, selection.build["cutoff"], boundary)
    except CalendarNotCovered:
        last = None
    if last is not None and first_uncovered_day(cal, first, last) is None:
        sessions = cal.sessions(first, last)
    window = (sessions[0], sessions[-1]) if sessions else (first, last)
    status_of = {(b["instrument_id"], b["session"]): b["status"] for b in selection.bars}
    valid = {(b["instrument_id"], b["session"]) for b in selection.record["bars"]}

    def entries(symbols) -> List[dict]:
        return [_entry(BD.instrument_id(boundary, s), s, window, sessions or None, status_of, valid) for s in symbols]

    universe, benchmarks = entries(boundary.doc["universe_symbols"]), entries(boundary.benchmark_symbols)
    out = {"build_hash": selection.build["build_hash"], "instruments": len(universe), "observed_bars": sum(e["observed_bars"] for e in universe),
           "per_instrument": universe, "benchmarks": benchmarks}
    if not sessions:
        return {**out, "expected_sessions": None, "ratio": None, "gaps_by_reason": None, "runs_2_or_more": None, "status": INSUFFICIENT}
    expected = sum(e["expected_sessions"] for e in universe)
    gaps = _tally(r for e in universe for r, n in e["gaps_by_reason"].items() for _ in range(n))
    return {**out, "expected_sessions": expected, "ratio": _ratio(out["observed_bars"], expected, gaps), "gaps_by_reason": gaps,
            "runs_2_or_more": sum(e["runs_2_or_more"] for e in universe), "status": COVERED}


# ---------------------------------------------------------------------------------------------------------------- part 3: storage
def _is_count(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def storage_section(layer_bytes, *, free_bytes, min_free_bytes) -> dict:
    """The storage section of given byte counts (the pattern of the Stage 7.1 store's disk_status, copied, not imported)."""
    _require(_is_count(min_free_bytes), MIN_FREE_BYTES_REQUIRED, "an explicit owner threshold in bytes: no default")
    _require(_is_count(free_bytes), FREE_BYTES_REQUIRED, "the free bytes of the disk, measured by the caller")
    _require(set(layer_bytes) == set(LAYERS) and all(_is_count(v) for v in layer_bytes.values()), LAYER_BYTES_INVALID, f"one byte count for each of {LAYERS}")
    return {"bytes": {k: layer_bytes[k] for k in LAYERS}, "free_bytes": free_bytes, "min_free_bytes": min_free_bytes,
            "state": OK if free_bytes >= min_free_bytes else LOW}


def measure_storage(storage_root, *, min_free_bytes, free_bytes=None) -> dict:
    """The storage section with each layer's bytes measured from its files (a layer not written yet has 0)."""
    root = Path(storage_root)
    _require(root.is_dir(), STORAGE_ROOT_MISSING, str(root))
    measured = {k: sum(p.stat().st_size for p in (root / k).rglob("*") if p.is_file()) for k in LAYERS if k != "store"}
    measured["store"] = sum(p.stat().st_size for p in (root / f"store.sqlite{end}" for end in ("", "-wal", "-shm", "-journal")) if p.is_file())
    return storage_section(measured, free_bytes=free_bytes, min_free_bytes=min_free_bytes)


# ---------------------------------------------------------------------------------------------------------------- part 5: the quality report
def _selection(store: Store, row: dict, calendar) -> B.Selection:
    """The build of `row`, re-selected and bound to its record. bound_selection serves PUBLISHED builds only; a REFUSED build (the one whose
    BLOCK the report must show) gets the same checks of builder version, calendar and record here."""
    if row["status"] == B.PUBLISHED:
        return B.bound_selection(store, row["build_hash"], calendar)
    cal = guard(calendar)
    if row["builder_version"] != VERSION:
        raise B.BuildNotReproducible("BUILDER_VERSION")
    if (cal.version, cal.sha256) != (row["calendar_version"], row["calendar_sha256"]):
        raise B.BuildNotReproducible("CALENDAR")
    _anchors, bars, events, record, digest = B._assemble(store, row["cutoff"], cal, store.bounded_sha256)
    if sha256_of(record) != row["content_sha256"]:
        raise B.BuildNotReproducible("RECORD")
    return B.Selection(row, bars, events, record, digest)


def _corporate_actions(sel: B.Selection, provider: str, events_completeness: str) -> List[dict]:
    """The findings contract_form.series_document records for the series, without the provider cross-checks (no provider series is given)."""
    written = {b["instrument_id"] for b in sel.record["bars"]}
    member = [e for e in sel.events if e["instrument_id"] in written and e["provider"] == provider]
    excluded = [e for e in sel.events if not (e["instrument_id"] in written and e["provider"] == provider)]
    dated = [dict(e, fields={k: v for k, v in e["fields"].items() if not (k == "pay_session" and v == BD.AFTER_BOUNDARY)}) for e in member]
    late = [{"code": CF.RECORD_DATE_AFTER_BOUNDARY} for e in member if e["fields"].get("record_session") == BD.AFTER_BOUNDARY]
    return AC.findings(written=written, member_events=dated, excluded_events=excluded, factors={}, events_completeness=events_completeness) + late


def _output_refusals(store: Store, build_hash: str, provider: str, feed: str, kind: str) -> List[str]:
    """The r6 refusals that stand for the series in a report of `kind` (the rule of the module text), each code once."""
    standing: List[str] = []
    for r in store.rows("build_outputs", "WHERE build_hash = ? AND kind = 'BUNDLE' AND provider = ? AND feed = ?", (build_hash, provider, feed)):
        if r["reason"] in OUTPUT_REFUSALS:
            standing += [r["reason"]] if r["reason"] not in standing else []
        elif r["status"] == "WRITTEN" and kind == CF.KIND:                 # only SYNTHETIC: a WRITTEN row does not say which kind was written
            standing = []
    return standing


def _require_licence(licence: str, record, sha256) -> None:
    """licence CONFIRMED only with a pinned record that contract_form.load_licence_record accepts as CONFIRMED."""
    if licence != "CONFIRMED":
        return
    _require(record is not None, LICENCE_RECORD_REQUIRED, "licence CONFIRMED takes the owner's pinned licence record")
    try:
        state = CF.load_licence_record(record, sha256)["personal_research_use"]
    except CF.OutputRefused as exc:
        raise ReportRefused(exc.reason, exc.detail) from exc
    _require(state == "CONFIRMED", LICENCE_RECORD_NOT_CONFIRMED, f"the licence record states {state}")


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.partial")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)                                                  # a reader sees the old file or the complete new one


def quality_report(store_path, build_hash, calendar, boundary, *, kind, provider, feed, storage, licence, events_completeness, as_of,
                   dataset_label, out_dir, licence_record=None, licence_sha256=None) -> dict:
    """Write the quality report of one build and return {"path", "sha256", "report"} (see the module text)."""
    _require(kind in (CF.KIND, CF.HISTORICAL), ARGUMENT_INVALID, f"kind {kind!r}")
    _require(licence in LICENCE_STATES, ARGUMENT_INVALID, f"licence is one of {LICENCE_STATES}, not {licence!r}")
    _require(events_completeness in CF.EVENTS_COMPLETENESS, ARGUMENT_INVALID, f"events_completeness {events_completeness!r}")
    _require(isinstance(dataset_label, str) and bool(dataset_label), ARGUMENT_INVALID, "dataset_label is a non-empty text")
    section = storage_section(storage["bytes"], free_bytes=storage["free_bytes"], min_free_bytes=storage["min_free_bytes"])
    at = utc_text(as_of)
    _require(provider == boundary.provider, BOUNDARY_PROVIDER, f"the boundary's provider is {boundary.provider!r}, not {provider!r}")
    _require_licence(licence, licence_record, licence_sha256)
    with _ReadOnlyStore(store_path) as store:
        _require(store.bounded_sha256 in (None, boundary.sha256), BOUNDARY_STORE_MISMATCH, "the store is bounded by another boundary")
        _require(kind != CF.HISTORICAL or store.bounded_sha256 == boundary.sha256, BOUNDARY_STORE_MISMATCH, "HISTORICAL needs a store bounded by this boundary")
        rows = store.rows("builds", "WHERE build_hash = ?", (build_hash,))
        _require(bool(rows), BUILD_UNKNOWN, f"no build {build_hash}")
        _require(at >= rows[-1]["cutoff"], AS_OF_BEFORE_CUTOFF, f"as_of {at} is before the build's cut-off {rows[-1]['cutoff']}")
        sel = _selection(store, rows[-1], calendar)
        refusals = _output_refusals(store, build_hash, provider, feed, kind)
    _require({(b["provider"], b["feed"]) for b in sel.bars} <= {(provider, feed)}, SERIES_MISMATCH, f"the build's bars are not {provider} {feed}")
    cov = coverage(sel, calendar, boundary)
    findings = {"BLOCK": _tally([r["code"] for r in sel.record["reasons"] if r["level"] == V.BLOCK] + refusals),
                "WARN": _tally(r["code"] for r in sel.record["reasons"] if r["level"] == V.WARN),
                "corporate_actions": _tally(f["code"] for f in _corporate_actions(sel, provider, events_completeness))}
    runs = any(e["runs_2_or_more"] for e in cov["per_instrument"] + cov["benchmarks"])
    if findings["BLOCK"]:
        result = BLOCK
    elif cov["status"] == INSUFFICIENT or cov["observed_bars"] == 0:       # a universe with no observed bar is no data, never a PASS or WARN
        result = INSUFFICIENT
    else:
        result = WARN if findings["WARN"] or findings["corporate_actions"] or runs or section["state"] == LOW else PASS
    report = {"format": FORMAT, "build_hash": build_hash, "as_of": at, "dataset_label": dataset_label, "kind": kind, "provider": provider, "feed": feed,
              "result": result, "coverage": cov, "findings": findings, "storage": section, "licence": {"personal_research_use": licence},
              "holds": dict(HOLDS)}
    data = canonical(report).encode("utf-8")
    path = Path(out_dir) / "reports" / f"{FORMAT}.{build_hash}.json"
    _write(path, data)
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest(), "report": report}
