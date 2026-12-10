"""Market Scanner V1 feed: the latest saved scan document as a display-ready dict.

Contract TRAIN1_API_CONTRACT r1, sections 2, 3 and 6. ``latest(folder, now)`` is pure
and deterministic: its only input is the folder's ``scan_*.json`` files (non-recursive);
read and parse errors are reported in ``skipped``, never raised. Nothing is written.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta
from pathlib import Path

SCAN_DIR = Path(__file__).resolve().parents[1] / "data" / "market_scans"

CONTRACT = "t1_scanner_feed_v1"
SCAN_VERSION = "market_scan_v1"
DISCLAIMER = ("Research candidates only: not buy or sell recommendations, "
              "not strategy signals and not orders.")
HORIZONS = ("INTRADAY", "SWING")
STALE_AFTER_MINUTES = 1440
FEATURES = ("gap_pct", "price_intraday", "price_swing", "day_change",
            "relative_volume_tod", "dollar_volume_20d")
FLAGS = ("halt", "catalyst", "earnings_proximity")
PRICE_FEATURE = {"INTRADAY": "price_intraday", "SWING": "price_swing"}

INVALID_JSON = "INVALID_JSON"
NOT_A_SCAN = "NOT_A_SCAN"
FUTURE_AS_OF = "FUTURE_AS_OF"

_SHA256 = re.compile(r"[0-9a-f]{64}")


class _NonFinite(ValueError):
    pass


def _reject_constant(name):
    raise _NonFinite(name)


def _finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise _NonFinite(text)
    return value


def _parse(path: Path):
    """The parsed document, or None when the file is unreadable or not strict JSON."""
    try:
        text = path.read_bytes().decode("utf-8")
        return json.loads(text, parse_constant=_reject_constant, parse_float=_finite_float)
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None


def _as_of(value):
    """The timezone-aware datetime of an ISO 8601 string with an offset, else None."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def _has(obj, key, kind) -> bool:
    return isinstance(obj, dict) and key in obj and isinstance(obj[key], kind)


def _valid_result(result, sequence) -> bool:
    if not isinstance(result, dict):
        return False
    if not _has(result, "symbol", str) or not _has(result, "roles", list):
        return False
    if "sector" not in result or not (result["sector"] is None or isinstance(result["sector"], str)):
        return False
    features = result.get("features")
    if not isinstance(features, dict):
        return False
    for name in FEATURES:
        feature = features.get(name)
        if not isinstance(feature, dict) or "value" not in feature or not _has(feature, "usable", bool):
            return False
    flags = result.get("flags")
    if not isinstance(flags, dict):
        return False
    for name in FLAGS:
        flag = flags.get(name)
        if not isinstance(flag, dict) or "value" not in flag:
            return False
    horizons = result.get("horizons")
    if not isinstance(horizons, dict):
        return False
    for h in HORIZONS:
        entry = horizons.get(h)
        if not isinstance(entry, dict) or "state" not in entry or "rank" not in entry:
            return False
        if not _has(entry, "eligible", bool) or not _has(entry, "reasons", list):
            return False
        if result["symbol"] not in sequence[h]:
            return False
    return True


def _is_scan(doc) -> bool:
    if not isinstance(doc, dict) or doc.get("scan") != SCAN_VERSION:
        return False
    if _as_of(doc.get("as_of")) is None or not _has(doc, "feed", str):
        return False
    session = doc.get("session")
    if not _has(session, "session", str) or not _has(session, "session_date", str):
        return False
    run = doc.get("run")
    if not _has(run, "status", str) or not _has(run, "codes", list):
        return False
    sequence = doc.get("sequence")
    if not isinstance(sequence, dict) or not all(_has(sequence, h, list) for h in HORIZONS):
        return False
    if not _has(doc, "results", list) or not _has(doc, "disclaimer", str):
        return False
    sha = doc.get("scan_sha256")
    if not isinstance(sha, str) or _SHA256.fullmatch(sha) is None:
        return False
    return all(_valid_result(r, sequence) for r in doc["results"])


def _usable(feature):
    return feature["value"] if feature["usable"] is True else None


def _candidate(result: dict, h: str) -> dict:
    features = result["features"]
    flags = result["flags"]
    return {
        "symbol": result["symbol"],
        "sector": result["sector"],
        "roles": list(result["roles"]),
        "rank": result["horizons"][h]["rank"],
        "price": _usable(features[PRICE_FEATURE[h]]),
        "gap_pct": _usable(features["gap_pct"]),
        "day_change": _usable(features["day_change"]),
        "relative_volume_tod": _usable(features["relative_volume_tod"]),
        "dollar_volume_20d": _usable(features["dollar_volume_20d"]),
        "halt": flags["halt"]["value"],
        "catalyst": flags["catalyst"]["value"],
        "earnings_proximity": flags["earnings_proximity"]["value"],
    }


def _horizons(doc) -> dict:
    out = {}
    for h in HORIZONS:
        if doc is None:
            out[h] = {"candidates": [], "ineligible_count": 0}
            continue
        by_symbol = {r["symbol"]: r for r in doc["results"]}
        candidates = []
        for symbol in doc["sequence"][h]:
            result = by_symbol.get(symbol)
            if result is not None and result["horizons"][h]["eligible"] is True:
                candidates.append(_candidate(result, h))
        ineligible = sum(1 for r in doc["results"] if r["horizons"][h]["eligible"] is False)
        out[h] = {"candidates": candidates, "ineligible_count": ineligible}
    return out


def _scan_files(folder: Path) -> list:
    try:
        if not folder.is_dir():
            return []
        return sorted((p for p in folder.glob("scan_*.json") if p.is_file()), key=lambda p: p.name)
    except OSError:
        return []


def latest(folder: Path, now: datetime) -> dict:
    """The feed of contract section 3 for the latest valid scan document in ``folder``."""
    skipped = []
    valid = []
    for path in _scan_files(Path(folder)):
        doc = _parse(path)
        if doc is None:
            skipped.append({"file": path.name, "code": INVALID_JSON})
        elif not _is_scan(doc):
            skipped.append({"file": path.name, "code": NOT_A_SCAN})
        elif _as_of(doc["as_of"]) > now:
            skipped.append({"file": path.name, "code": FUTURE_AS_OF})
        else:
            valid.append((_as_of(doc["as_of"]), path.name, doc))
    skipped.sort(key=lambda s: s["file"])

    if not valid:
        return {
            "contract": CONTRACT,
            "status": "NO_SCAN",
            "scan": None,
            "age_minutes": None,
            "horizons": _horizons(None),
            "skipped": skipped,
            "disclaimer": DISCLAIMER,
            "observational": True,
        }

    as_of, name, doc = max(valid, key=lambda v: (v[0], v[1]))
    age = (now - as_of) // timedelta(minutes=1)
    if doc["run"]["status"] != "COMPLETED":
        status = "NOT_COMPLETED"
    elif age > STALE_AFTER_MINUTES:
        status = "STALE"
    else:
        status = "OK"
    return {
        "contract": CONTRACT,
        "status": status,
        "scan": {
            "version": doc["scan"],
            "as_of": doc["as_of"],
            "feed": doc["feed"],
            "session": doc["session"]["session"],
            "session_date": doc["session"]["session_date"],
            "run_status": doc["run"]["status"],
            "run_codes": list(doc["run"]["codes"]),
            "scan_sha256": doc["scan_sha256"],
            "file": name,
        },
        "age_minutes": age,
        "horizons": _horizons(doc),
        "skipped": skipped,
        "disclaimer": doc["disclaimer"],
        "observational": True,
    }
