"""Scan history: the folder's valid scan documents as rows, newest first (T2_API_CONTRACT r1, section 2.4).

``history(folder, now)`` is the ``/api/scanner-feed/history`` body and ``completed(folder, now)`` the list of
completed documents that the Dynamic Watchlist V2 uses (section 3.1). Both are pure: the files are classified
by the feed's rules (section 2.2), nothing is written and no file name or path is returned.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from scanner_feed import feed as _feed

CONTRACT = "t2_scanner_history_v1"
MAX_DOCUMENTS = 20


def _newest_first(folder, now: datetime) -> list:
    """The valid documents as (as_of, file name, document), newest as_of first, ties by the greater name."""
    valid, _ = _feed._classify(Path(folder), now)
    return sorted(valid, key=lambda v: (v[0], v[1]), reverse=True)


def completed(folder, now: datetime) -> list:
    """At most 20 completed documents (valid, run.status COMPLETED), newest first."""
    docs = [doc for _, _, doc in _newest_first(folder, now) if doc["run"]["status"] == "COMPLETED"]
    return docs[:MAX_DOCUMENTS]


def _row(as_of: datetime, doc, now: datetime) -> dict:
    status, _ = _feed._status(as_of, doc, now)
    return {
        "as_of": doc["as_of"],
        "status": status,
        "run_codes": list(doc["run"]["codes"]),
        "intraday_count": len(_feed._candidate_results(doc, "INTRADAY")),
        "swing_count": len(_feed._candidate_results(doc, "SWING")),
        "scan_sha256": doc["scan_sha256"],
    }


def history(folder, now: datetime) -> dict:
    """The history body: one row per valid document, newest first, at most 20."""
    rows = [_row(as_of, doc, now) for as_of, _, doc in _newest_first(folder, now)[:MAX_DOCUMENTS]]
    return {
        "contract": CONTRACT,
        "scans": rows,
        "disclaimer": _feed.DISCLAIMER,
        "observational": True,
    }
