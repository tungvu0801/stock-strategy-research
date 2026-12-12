"""Train 2: data quality feed route (GET only), T2_API_CONTRACT r1, sections 1.3 and 4.

Read-only and observational: GET /api/data-quality/latest returns the data facts of the HDR quality
reports in ``data_quality_feed.feed.DQ_DIR`` and the scanner feed's freshness. It opens no store or
database, persists nothing and reaches no order, proposal, setup or execution path. No query parameter
is read. A route error returns HTTP 500 with a fixed body and logs only the exception type.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from data_quality_feed import feed as dq_feed
from scanner_feed import feed as scan_feed

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/data-quality", tags=["data-quality"])

_ERROR_BODY = {"detail": "Data quality feed unavailable."}


@router.get("/latest")
def get_data_quality():
    """The data quality body of the latest HDR quality reports (T2 contract section 4)."""
    try:
        return dq_feed.latest(dq_feed.DQ_DIR, datetime.now(timezone.utc), scan_feed.SCAN_DIR)
    except Exception as exc:  # the message may contain a path: log the type only
        logger.error("data quality feed latest failed: %s", type(exc).__name__)
        return JSONResponse(status_code=500, content=dict(_ERROR_BODY))
