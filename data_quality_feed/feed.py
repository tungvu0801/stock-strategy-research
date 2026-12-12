"""Data quality feed: the folder's HDR quality reports as the ``/api/data-quality/latest`` body.

T2_API_CONTRACT r1, section 4 (PD-6, D-BE-7, D-BE-9). ``latest(folder, now, scan_folder)`` is pure and
deterministic: it reads only the folder's ``hdr_quality_*.json`` files (non-recursive) under the scanner
feed's strict parse, and the scanner feed of ``scan_folder``. It opens no store, archive or database file,
writes nothing and returns no file name or path. Invalid reports are left out silently.
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from pathlib import Path

from scanner_feed import feed as _scan_feed

# The folder HDR's quality report CLI writes to; a module constant, not a configuration key.
DQ_DIR = Path(__file__).resolve().parents[1] / "data" / "hdr_quality"

CONTRACT = "t2_data_quality_v1"
REPORT_FORMAT = "hdr_quality_report_v1"
RESULTS = ("PASS", "WARN", "BLOCK", "INSUFFICIENT_DATA")
DISCLAIMER = ("Data facts only: coverage and check counts of research data builds; "
              "no prices, no performance and no advice.")

_BUILD_HASH = re.compile(r"[0-9a-f]{64}")


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _counts(value) -> bool:
    return isinstance(value, dict) and all(isinstance(k, str) and _is_int(v) for k, v in value.items())


def _valid(report) -> bool:
    """Section 4.1: the conditions under which a report is used."""
    if not isinstance(report, dict) or report.get("format") != REPORT_FORMAT:
        return False
    build_hash = report.get("build_hash")
    if not isinstance(build_hash, str) or _BUILD_HASH.fullmatch(build_hash) is None:
        return False
    if report.get("result") not in RESULTS:
        return False
    if not isinstance(report.get("provider"), str) or not isinstance(report.get("feed"), str):
        return False
    coverage = report.get("coverage")
    if not isinstance(coverage, dict):
        return False
    expected, observed = coverage.get("expected_sessions"), coverage.get("observed_bars")
    if not _is_int(expected) or not _is_int(observed) or observed > expected:
        return False
    if "ratio" not in coverage:  # BE-2: a report without the key is left out, never a KeyError in _dataset
        return False
    ratio = coverage["ratio"]
    if ratio is not None:
        if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
            return False
        try:  # BE-2: the coverage_pct _dataset computes must be finite; a very large int raises OverflowError
            if not math.isfinite(round(ratio * 100, 1)):
                return False
        except OverflowError:
            return False
    if not isinstance(coverage.get("per_instrument"), list):
        return False
    findings = report.get("findings")
    if not isinstance(findings, dict):
        return False
    return all(_counts(findings.get(key)) for key in ("BLOCK", "WARN", "corporate_actions"))


def _report_files(folder: Path) -> list:
    try:
        if not folder.is_dir():
            return []
        return sorted((p for p in folder.glob("hdr_quality_*.json") if p.is_file()), key=lambda p: p.name)
    except OSError:
        return []


def _sessions(report, key: str) -> list:
    return [item[key] for item in report["coverage"]["per_instrument"]
            if isinstance(item, dict) and isinstance(item.get(key), str)]


def _dataset(report) -> dict:
    coverage = report["coverage"]
    findings = report["findings"]
    source = f"{report['provider']} {report['feed']}"
    name = report.get("dataset")
    if not isinstance(name, str):
        name = f"{source} {report['build_hash'][:8]}"
    checks = ([{"id": k, "status": "FAIL", "count": v} for k, v in findings["BLOCK"].items()]
              + [{"id": k, "status": "WARN", "count": v} for k, v in findings["WARN"].items()]
              + [{"id": k, "status": "WARN", "count": v} for k, v in findings["corporate_actions"].items()])
    checks.sort(key=lambda c: (c["id"], c["status"]))
    firsts, lasts = _sessions(report, "first_session"), _sessions(report, "last_session")
    ratio = coverage["ratio"]
    return {
        "name": name,
        "source": source,
        "result": report["result"],
        "coverage_pct": None if ratio is None else round(ratio * 100, 1),
        "first_date": min(firsts) if firsts else None,
        "last_date": max(lasts) if lasts else None,
        "expected_days": coverage["expected_sessions"],
        "missing_days": coverage["expected_sessions"] - coverage["observed_bars"],
        "stale_days": None,
        "checks": checks,
    }


def _report_time(report):
    value = report.get("as_of")
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    try:  # BE-2: an as_of that cannot be converted to UTC counts as absent
        parsed.astimezone(timezone.utc)
    except OverflowError:
        return None
    return parsed


def latest(folder, now: datetime, scan_folder) -> dict:
    """The data quality body of section 4 for the reports in ``folder``."""
    selected = {}
    for path in _report_files(Path(folder)):
        report = _scan_feed._parse(path)
        if _valid(report):
            selected[report["build_hash"]] = report  # the last valid file by name wins
    reports = list(selected.values())
    datasets = sorted((_dataset(r) for r in reports), key=lambda d: d["name"])
    times = [t for t in (_report_time(r) for r in reports) if t is not None]
    scan = _scan_feed.latest(scan_folder, now)
    return {
        "contract": CONTRACT,
        "status": "OK" if datasets else "NO_REPORT",
        "as_of": max(times).astimezone(timezone.utc).isoformat() if times else None,
        "datasets": datasets,
        "summary": {
            "pass": sum(1 for d in datasets if d["result"] == "PASS"),
            "warn": sum(1 for d in datasets if d["result"] == "WARN"),
            "fail": sum(1 for d in datasets if d["result"] == "BLOCK"),
        },
        "scanner_feed": {"status": scan["status"], "age_minutes": scan["age_minutes"]},
        "disclaimer": DISCLAIMER,
        "observational": True,
    }
