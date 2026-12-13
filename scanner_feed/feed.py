"""Market Scanner feed: the latest saved scan document as a display-ready dict.

Contract TRAIN1_API_CONTRACT r1, sections 2, 3 and 6, and T2_API_CONTRACT r1, sections 2.1 to 2.3.
``latest(folder, now)`` is the V1 body; ``latest_v2(folder, now)`` adds ``automation``, per horizon
``ineligible`` and per candidate ``state`` and ``reasons``. Both are pure and deterministic: their only
inputs are the folder's ``scan_*.json`` files (non-recursive) and, for V2, its ``automation_status.json``.
Read and parse errors are reported in ``skipped`` (or give a null ``automation``), never raised.
Nothing is written.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta, timezone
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
DUPLICATE_SYMBOL = "DUPLICATE_SYMBOL"
FUTURE_AS_OF = "FUTURE_AS_OF"

# T2 contract 2.3: the producer's status file in the scan folder (never matched by scan_*.json).
STATUS_FILE = "automation_status.json"
AUTOMATION_FORMAT = "t2_scan_automation_status_v1"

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
    """The parsed document, or None when the file is unreadable or not strict JSON.

    One optional leading UTF-8 BOM is accepted (T2-BL-3, D-BE-6); any other encoding fails.
    """
    try:
        text = path.read_bytes().decode("utf-8-sig")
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
    if not all(isinstance(element, str) for h in HORIZONS for element in sequence[h]):  # PROD-01: text only
        return False
    if not _has(doc, "results", list) or not _has(doc, "disclaimer", str):
        return False
    sha = doc.get("scan_sha256")
    if not isinstance(sha, str) or _SHA256.fullmatch(sha) is None:
        return False
    return all(_valid_result(r, sequence) for r in doc["results"])


def _ranks_valid(doc) -> bool:
    """T2-BL-2: every rank is an int (bool excluded) or null."""
    for result in doc["results"]:
        for h in HORIZONS:
            rank = result["horizons"][h]["rank"]
            if rank is not None and (not isinstance(rank, int) or isinstance(rank, bool)):
                return False
    return True


def _has_duplicate(doc) -> bool:
    """T2-BL-1: a symbol twice in ``results`` or twice in any ``sequence[h]``."""
    symbols = [r["symbol"] for r in doc["results"]]
    if len(set(symbols)) != len(symbols):
        return True
    for h in HORIZONS:
        listed = doc["sequence"][h]
        if len(set(map(json.dumps, listed))) != len(listed):
            return True
    return False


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


def _candidate_results(doc, h: str) -> list:
    """The eligible results of horizon ``h`` in ``sequence[h]`` order (V1's candidates)."""
    by_symbol = {r["symbol"]: r for r in doc["results"]}
    out = []
    for symbol in doc["sequence"][h]:
        result = by_symbol.get(symbol)
        if result is not None and result["horizons"][h]["eligible"] is True:
            out.append(result)
    return out


def _horizons(doc) -> dict:
    out = {}
    for h in HORIZONS:
        if doc is None:
            out[h] = {"candidates": [], "ineligible_count": 0}
            continue
        candidates = [_candidate(result, h) for result in _candidate_results(doc, h)]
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


def _classify(folder, now: datetime):
    """T2 contract 2.2: (valid, skipped); valid holds (as_of, file name, document) per valid file."""
    skipped = []
    valid = []
    for path in _scan_files(Path(folder)):
        doc = _parse(path)
        if doc is None:
            skipped.append({"file": path.name, "code": INVALID_JSON})
        elif not _is_scan(doc) or not _ranks_valid(doc):
            skipped.append({"file": path.name, "code": NOT_A_SCAN})
        elif _has_duplicate(doc):
            skipped.append({"file": path.name, "code": DUPLICATE_SYMBOL})
        elif _as_of(doc["as_of"]) > now:
            skipped.append({"file": path.name, "code": FUTURE_AS_OF})
        else:
            valid.append((_as_of(doc["as_of"]), path.name, doc))
    skipped.sort(key=lambda s: s["file"])
    return valid, skipped


def _status(as_of: datetime, doc, now: datetime):
    """V1's status rule and age for one valid document: (status, age_minutes)."""
    age = (now - as_of) // timedelta(minutes=1)
    if doc["run"]["status"] != "COMPLETED":
        return "NOT_COMPLETED", age
    if age > STALE_AFTER_MINUTES:
        return "STALE", age
    return "OK", age


def latest(folder: Path, now: datetime) -> dict:
    """The feed of contract section 3 for the latest valid scan document in ``folder``."""
    valid, skipped = _classify(folder, now)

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
    status, age = _status(as_of, doc, now)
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


def _automation(folder, now: datetime):
    """T2 contract 2.3: the producer's status as display facts, or None for any unusable file."""
    status = _parse(Path(folder) / STATUS_FILE)
    if not isinstance(status, dict) or status.get("format") != AUTOMATION_FORMAT:
        return None
    interval = status.get("interval_minutes")
    if not isinstance(interval, int) or isinstance(interval, bool) or interval <= 0:
        return None
    last = _as_of(status.get("last_run_at"))
    if last is None:
        return None
    try:  # BE-3: time arithmetic that overflows gives None, never a 500 (contract 2.3)
        return {
            "enabled": now - last <= timedelta(minutes=2 * interval),
            "last_run_at": last.astimezone(timezone.utc).isoformat(),
            "next_run_at": (last + timedelta(minutes=interval)).astimezone(timezone.utc).isoformat(),
            "last_run_status": status.get("last_run_status"),
        }
    except OverflowError:
        return None


def latest_v2(folder: Path, now: datetime) -> dict:
    """The V2 ``/latest`` body: ``latest`` plus the keys of T2 contract 2.1."""
    body = latest(folder, now)
    doc = None
    scan = body.get("scan")
    if isinstance(scan, dict):
        valid, _ = _classify(folder, now)
        for _, name, candidate_doc in valid:
            if name == scan.get("file"):
                doc = candidate_doc
    for h in HORIZONS:
        entry = body["horizons"][h]
        if doc is None:
            entry["ineligible"] = []
            continue
        by_symbol = {r["symbol"]: r for r in doc["results"]}
        for candidate in entry["candidates"]:
            result_h = by_symbol[candidate["symbol"]]["horizons"][h]
            candidate["state"] = result_h["state"]
            candidate["reasons"] = list(result_h["reasons"])
        entry["ineligible"] = sorted(
            ({"symbol": r["symbol"], "reasons": list(r["horizons"][h]["reasons"])}
             for r in doc["results"] if r["horizons"][h]["eligible"] is False),
            key=lambda item: item["symbol"])
    body["automation"] = _automation(folder, now)
    return body
