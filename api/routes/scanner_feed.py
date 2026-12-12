"""Train 1 and Train 2: Market Scanner feed, Dynamic Watchlist and scan history routes (GET only).

Contracts TRAIN1_API_CONTRACT r1, section 5, and T2_API_CONTRACT r1, sections 1.3, 2.1, 2.4 and 3.1.
Read-only and observational: the routes return the latest saved scan document's candidates (V2 body),
the dynamic watchlist (V2 body) and the history of saved scan documents; they run no scan, persist
nothing and reach no order, proposal, setup or execution path. No query parameter is read. A route
error returns HTTP 500 with a fixed body (no file path) and logs only the exception type.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from scanner.watchlist import load_watchlist
from scanner_feed import feed as scan_feed
from scanner_feed import history as scan_history
from scanner_feed import watchlist_dynamic

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/scanner-feed", tags=["scanner-feed"])

_ERROR_BODY = {"detail": "Scanner feed unavailable."}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _error() -> JSONResponse:
    return JSONResponse(status_code=500, content=dict(_ERROR_BODY))


@router.get("/latest")
def get_latest_feed():
    """The latest saved scan document's candidates, V2 body (T2 contract section 2.1)."""
    try:
        return scan_feed.latest_v2(scan_feed.SCAN_DIR, _now())
    except Exception as exc:  # the message may contain a path: log the type only
        logger.error("scanner feed latest failed: %s", type(exc).__name__)
        return _error()


@router.get("/watchlist")
def get_dynamic_watchlist():
    """The manual watchlist united with the latest OK scan's candidates, V2 body (T2 contract section 3.1)."""
    try:
        now = _now()
        folder = scan_feed.SCAN_DIR
        current = scan_feed.latest_v2(folder, now)
        return watchlist_dynamic.build_v2(load_watchlist(), current, scan_history.completed(folder, now))
    except Exception as exc:  # the message may contain a path: log the type only
        logger.error("scanner feed watchlist failed: %s", type(exc).__name__)
        return _error()


@router.get("/history")
def get_scan_history():
    """The valid saved scan documents, newest first, at most 20 (T2 contract section 2.4)."""
    try:
        return scan_history.history(scan_feed.SCAN_DIR, _now())
    except Exception as exc:  # the message may contain a path: log the type only
        logger.error("scanner feed history failed: %s", type(exc).__name__)
        return _error()
