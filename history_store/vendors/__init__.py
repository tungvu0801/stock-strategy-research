"""
history_store/vendors - HDR-4c-A: the L2 vendor interface (HDR-4c specification chain r2 sections 2 and 3.3, r3 R3-2). One pure module per
(provider, endpoint family) turns one archived response into one history_store_body_v1 body, checked against the pinned boundary; it never
fetches, reads no clock and fails closed. Every other body must already be history_store_body_v1 (the ingest's own format).
"""
from __future__ import annotations

from typing import Optional

from history_store.vendors import alpaca_basic_daily_v1

ADAPTERS = {("ALPACA", "stocks_bars"): alpaca_basic_daily_v1}
FAMILIES = {"/v2/stocks/bars": "stocks_bars"}


def family_of(endpoint) -> Optional[str]:
    return FAMILIES.get(endpoint.partition("?")[0]) if isinstance(endpoint, str) else None


def registered(provider, endpoint) -> bool:
    return (provider, family_of(endpoint)) in ADAPTERS


def normalize(fetch, boundary, calendar) -> bytes:
    """The history_store_body_v1 bytes of one archived response of a registered (provider, endpoint family)."""
    return ADAPTERS[(fetch.provider, family_of(fetch.endpoint))].normalize(fetch, boundary, calendar)
