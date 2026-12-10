"""Train 1: Market Scanner V1 feed and Dynamic Watchlist routes (GET only).

Contract TRAIN1_API_CONTRACT r1, section 5. Read-only and observational: the routes
return the latest saved scan document's candidates and the dynamic watchlist; they run
no scan, persist nothing and reach no order, proposal, setup or execution path. No query
parameter is read. A route error returns HTTP 500 with a fixed body (no file path).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from scanner.watchlist import load_watchlist
from scanner_feed import feed as scan_feed
from scanner_feed import watchlist_dynamic

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/scanner-feed", tags=["scanner-feed"])

_ERROR_BODY = {"detail": "Scanner feed unavailable."}


def _current_feed() -> dict:
    return scan_feed.latest(scan_feed.SCAN_DIR, datetime.now(timezone.utc))


def _error() -> JSONResponse:
    return JSONResponse(status_code=500, content=dict(_ERROR_BODY))


@router.get("/latest")
def get_latest_feed():
    """The latest saved scan document's candidates (contract section 3)."""
    try:
        return _current_feed()
    except Exception as exc:  # the message may contain a path: log the type only
        logger.error("scanner feed latest failed: %s", type(exc).__name__)
        return _error()


@router.get("/watchlist")
def get_dynamic_watchlist():
    """The manual watchlist united with the latest OK scan's candidates (contract section 4)."""
    try:
        return watchlist_dynamic.build(load_watchlist(), _current_feed())
    except Exception as exc:  # the message may contain a path: log the type only
        logger.error("scanner feed watchlist failed: %s", type(exc).__name__)
        return _error()
