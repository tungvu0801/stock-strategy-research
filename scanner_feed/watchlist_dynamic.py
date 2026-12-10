"""Dynamic Watchlist: the manual watchlist united with the latest OK scan's candidates.

Contract TRAIN1_API_CONTRACT r1, section 4. ``build(manual, feed)`` is pure: the inputs
are not changed and nothing is persisted. Only a feed with status OK contributes scanner
symbols; the result is observational and creates no order, setup or proposal.
"""
from __future__ import annotations

CONTRACT = "t1_dynamic_watchlist_v1"
HORIZONS = ("INTRADAY", "SWING")


def _manual_symbols(manual) -> list:
    out = []
    seen = set()
    for item in manual or ():
        if not isinstance(item, str):
            continue
        symbol = item.strip().upper()
        if symbol and symbol not in seen:
            seen.add(symbol)
            out.append(symbol)
    return out


def _entry(symbol: str) -> dict:
    return {"symbol": symbol, "sources": [], "horizons": [], "intraday_rank": None}


def build(manual, feed: dict) -> dict:
    """The dynamic watchlist of contract section 4."""
    entries = {}
    for symbol in _manual_symbols(manual):
        entries[symbol] = _entry(symbol)
        entries[symbol]["sources"].append("MANUAL")

    if feed.get("status") == "OK":
        for h in HORIZONS:
            for candidate in feed["horizons"][h]["candidates"]:
                symbol = candidate["symbol"]
                entry = entries.get(symbol)
                if entry is None:
                    entry = entries[symbol] = _entry(symbol)
                if "SCANNER" not in entry["sources"]:
                    entry["sources"].append("SCANNER")
                if h not in entry["horizons"]:
                    entry["horizons"].append(h)
                if h == "INTRADAY" and entry["intraday_rank"] is None:
                    entry["intraday_rank"] = candidate.get("rank")

    ranked = sorted((e for e in entries.values() if e["intraday_rank"] is not None),
                    key=lambda e: (e["intraday_rank"], e["symbol"]))
    others = sorted((e for e in entries.values() if e["intraday_rank"] is None),
                    key=lambda e: e["symbol"])
    scan = feed.get("scan")
    return {
        "contract": CONTRACT,
        "status": feed.get("status"),
        "as_of": scan.get("as_of") if isinstance(scan, dict) else None,
        "entries": ranked + others,
        "disclaimer": feed.get("disclaimer"),
        "observational": True,
    }
