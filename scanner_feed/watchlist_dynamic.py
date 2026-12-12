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


# --- V2 (T2_API_CONTRACT r1, section 3.1) ------------------------------------------------------

MAX_DOCUMENTS = 20


def _listed(doc) -> set:
    """The symbols that are eligible candidates of either horizon in one scan document."""
    by_symbol = {r["symbol"]: r for r in doc["results"]}
    out = set()
    for h in HORIZONS:
        for symbol in doc["sequence"][h]:
            result = by_symbol.get(symbol)
            if result is not None and result["horizons"][h]["eligible"] is True:
                out.add(symbol)
    return out


def build_v2(manual, feed: dict, documents) -> dict:
    """The V2 watchlist: ``build`` plus ``first_seen``, ``days_listed`` and ``changes``.

    ``documents`` are the completed scan documents, newest first (``scanner_feed.history.completed``).
    Pure: no input is changed and nothing is persisted.
    """
    body = build(manual, feed)
    docs = list(documents or ())[:MAX_DOCUMENTS]
    listed = [_listed(doc) for doc in docs]
    for entry in body["entries"]:
        dates = []
        if "SCANNER" in entry["sources"]:
            for doc, symbols in zip(docs, listed):
                if entry["symbol"] not in symbols:
                    break
                dates.append(doc["session"]["session_date"])
        entry["first_seen"] = min(dates) if dates else None
        entry["days_listed"] = len(set(dates)) if dates else None
    changes = None
    if feed.get("status") == "OK" and len(docs) >= 2:
        changes = {
            "added": sorted(listed[0] - listed[1]),
            "removed": sorted(listed[1] - listed[0]),
            "previous_as_of": docs[1]["as_of"],
        }
    body["changes"] = changes
    return body
