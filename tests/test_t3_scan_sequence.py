"""Train 3, PROD-01 (TRAIN3_TASK.md section 3): every element of each scan ``sequence[h]`` must be text.

Defect: ``scanner_feed.feed._is_scan`` checks that ``sequence[h]`` is a list, not what it holds. A list or
object element then raises in ``_candidate_results`` (HTTP 500), and a number, boolean or null element is
accepted. The fix makes such a file ``NOT_A_SCAN``, so it is listed in ``skipped`` and never served.

Construction of a bad file: the Train 2 contract fixture ``scan_2026-12-10.json`` gets one extra text
symbol ``QZQZ`` (named by no result) in ``sequence[h]``; that document is a valid scan (SQ-5). Then that one
extra element is replaced by the bad value. Replacing a symbol that a result names would already make the
file ``NOT_A_SCAN`` today (``_valid_result``), so it would not test the element rule.

Cases (section 3): SQ-1 the 12 element kinds on ``/latest``; SQ-2 a bad newest file over a valid older one;
SQ-3 a bad older file under newer valid ones on History and Watchlist; SQ-4 the Data Quality route with a
bad newest file; SQ-5 an unknown text symbol (unchanged, passes before and after the fix); SQ-6 an element
nested 200 levels deep. Expected red before the fix: SQ-1 to SQ-4 and SQ-6.

Safety: FastAPI's in-process TestClient only (no server process, no port, no network). Every default
folder binding is redirected to tmp_path before any request (as in the Train 2 route tests); files are
written only under tmp_path; the worktree's real data/market_scans/ must be unchanged after every test.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_WT_ROOT = Path(__file__).resolve().parents[1]


def _resolved(value):
    try:
        p = Path(value)
        return (p if p.is_absolute() else _WT_ROOT / p).resolve()
    except (TypeError, ValueError, OSError):
        return None


def _loaded(*prefixes) -> list:
    return [m for n, m in sorted(list(sys.modules.items()), key=lambda kv: kv[0])
            if m is not None and any(n == p or n.startswith(p + ".") for p in prefixes)]


def _redirect_default(monkeypatch, modules, original, tmp_base: Path) -> Path:
    root = _WT_ROOT.resolve()
    original = _resolved(original)
    assert original is not None and original != root, original
    inside = root in original.parents
    target = tmp_base / (original.relative_to(root) if inside else original.name)
    swaps = {original: target}
    if inside:
        for anc in original.parents:
            if anc == root:
                break
            swaps[anc] = tmp_base / anc.relative_to(root)
    for mod in modules:
        for name, value in list(vars(mod).items()):
            if name.startswith("__"):
                continue
            if isinstance(value, (str, os.PathLike)):
                hit = _resolved(value)
                if hit in swaps:
                    monkeypatch.setattr(mod, name, swaps[hit])
            elif isinstance(value, (dict, list, tuple, set, frozenset)):
                items = [x for kv in value.items() for x in kv] if isinstance(value, dict) else list(value)
                for item in items:
                    if isinstance(item, (str, os.PathLike)):
                        assert _resolved(item) not in swaps, (
                            f"{mod.__name__}.{name} holds the default folder or an ancestor of it in a container")
    target.mkdir(parents=True, exist_ok=True)
    return target


TESTS = Path(__file__).resolve().parent
CON = TESTS / "fixtures" / "t2" / "contract"
SCAN_PREFIX = "/api/scanner-feed"
DQ_PREFIX = "/api/data-quality"
HORIZONS = ("INTRADAY", "SWING")
EXTRA = "QZQZ"
NEWEST = "scan_2026-12-10.json"
OLDER = "scan_2026-12-09.json"

PINS = {
    "scans/automation_status.json": "6dcec92b71f64c4f6faed7c9d1db9fde8903be1fb3eb121133766fa6c284925f",
    "scans/scan_2026-12-08.json": "1e96179cc5711c3675bb63ecaad7ed014fea5b9a5048cffe4be078e4699a0269",
    "scans/scan_2026-12-09.json": "b3b95cff39c60e5ce5909e9bed1ba57de0fe9cb515da63beab345ef884b1953a",
    "scans/scan_2026-12-10.json": "a13931d25d78d7fc223dfd49ae051a9d3448351aea6ba1bd6d52d0adb4aa0119",
}

BAD_KINDS = {
    "list": [EXTRA],
    "object": {"symbol": EXTRA},
    "integer": 7,
    "float": 1.5,
    "boolean": True,
    "null": None,
}


@pytest.fixture(autouse=True, scope="module")
def _copies_match_pins():
    for rel, want in PINS.items():
        assert hashlib.sha256((CON / rel).read_bytes()).hexdigest() == want, rel


REAL_SCANS = _WT_ROOT / "data" / "market_scans"


def _real_scans_state():
    if not REAL_SCANS.exists():
        return None
    if not REAL_SCANS.is_dir():
        return [("", hashlib.sha256(REAL_SCANS.read_bytes()).hexdigest())]
    return sorted((p.relative_to(REAL_SCANS).as_posix(),
                   hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "<dir>")
                  for p in REAL_SCANS.rglob("*"))


@pytest.fixture(autouse=True)
def _real_market_scans_unchanged():
    before = _real_scans_state()
    yield
    assert _real_scans_state() == before, "the real data/market_scans/ changed"


def _load(rel: str):
    return json.loads((CON / rel).read_bytes())


def _copy(folder: Path, rel: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / Path(rel).name).write_bytes((CON / rel).read_bytes())


def _put(folder: Path, name: str, doc) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(doc), encoding="utf-8")


def _with_extra(h: str) -> dict:
    """The newest contract scan with one extra text symbol, named by no result, in ``sequence[h]``."""
    doc = _load(f"scans/{NEWEST}")
    doc["sequence"][h].append(EXTRA)
    return doc


def _bad(h: str, value) -> dict:
    """``_with_extra(h)`` with that one extra element replaced by ``value``."""
    doc = _with_extra(h)
    doc["sequence"][h][doc["sequence"][h].index(EXTRA)] = value
    return doc


def _nested(depth: int):
    value = EXTRA
    for _ in range(depth):
        value = [value]
    return value


class _Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat("2026-12-10T22:00:00+00:00").astimezone(tz)


@pytest.fixture()
def folders(tmp_path, monkeypatch):
    """(scan folder, report folder): both default folders redirected under tmp_path; a fixed clock."""
    feed = importlib.import_module("scanner_feed.feed")
    dq = importlib.import_module("data_quality_feed.feed")
    scan_route = importlib.import_module("api.routes.scanner_feed")
    dq_route = importlib.import_module("api.routes.data_quality")
    monkeypatch.chdir(tmp_path)
    dq_original, scan_original = dq.DQ_DIR, feed.SCAN_DIR
    modules = _loaded("data_quality_feed", "scanner_feed", "api.routes.data_quality", "api.routes.scanner_feed")
    reports = _redirect_default(monkeypatch, modules, dq_original, tmp_path / "dq")
    scans = _redirect_default(monkeypatch, modules, scan_original, tmp_path / "scan")
    monkeypatch.setattr(dq, "DQ_DIR", reports)
    monkeypatch.setattr(feed, "SCAN_DIR", scans)
    for route in (scan_route, dq_route):
        for name, value in (("DQ_DIR", reports), ("SCAN_DIR", scans)):
            if hasattr(route, name):
                monkeypatch.setattr(route, name, value)
        monkeypatch.setattr(route, "datetime", _Clock)
    monkeypatch.setattr(scan_route, "load_watchlist", lambda *a, **k: ["MMM", "AAA"])
    return scans, reports


@pytest.fixture()
def client(folders):
    from api.server import app
    return TestClient(app, raise_server_exceptions=False)


def _ok_json(resp) -> dict:
    assert resp.status_code == 200, (resp.status_code, resp.text)
    return resp.json()


# --- SQ-1: each element kind in each horizon, the bad file alone ---------------------------------

@pytest.mark.parametrize("h", HORIZONS)
@pytest.mark.parametrize("kind", sorted(BAD_KINDS))
def test_SQ1_a_non_text_sequence_element_makes_the_file_not_a_scan(client, folders, kind, h):
    scans, _ = folders
    _put(scans, NEWEST, _bad(h, BAD_KINDS[kind]))
    body = _ok_json(client.get(f"{SCAN_PREFIX}/latest"))
    assert body["status"] == "NO_SCAN"
    assert body["scan"] is None
    assert body["skipped"] == [{"file": NEWEST, "code": "NOT_A_SCAN"}]


# --- SQ-2: a bad newest file over a valid older one -----------------------------------------------

def test_SQ2_a_bad_newest_file_serves_the_older_valid_scan(client, folders):
    scans, _ = folders
    _copy(scans, f"scans/{OLDER}")
    _put(scans, NEWEST, _bad("INTRADAY", [EXTRA]))
    body = _ok_json(client.get(f"{SCAN_PREFIX}/latest"))
    assert body["scan"]["file"] == OLDER
    assert body["skipped"] == [{"file": NEWEST, "code": "NOT_A_SCAN"}]
    (scans / NEWEST).unlink()
    alone = _ok_json(client.get(f"{SCAN_PREFIX}/latest"))
    assert alone["skipped"] == []
    assert {k: v for k, v in body.items() if k != "skipped"} == {k: v for k, v in alone.items() if k != "skipped"}


# --- SQ-3: a bad older file under newer valid ones ------------------------------------------------

@pytest.mark.parametrize("route", ["history", "watchlist"])
def test_SQ3_a_bad_older_file_is_left_out_of_history_and_watchlist(client, folders, route):
    scans, _ = folders
    for rel in ("scans/scan_2026-12-08.json", "scans/scan_2026-12-09.json", "scans/scan_2026-12-10.json",
                "scans/automation_status.json"):
        _copy(scans, rel)
    bad = _bad("SWING", [EXTRA])
    bad["as_of"] = "2026-12-07T21:30:00+00:00"
    bad["session"] = {"session": "REGULAR", "session_date": "2026-12-07"}
    _put(scans, "scan_2026-12-07.json", bad)
    with_bad = _ok_json(client.get(f"{SCAN_PREFIX}/{route}"))
    (scans / "scan_2026-12-07.json").unlink()
    only_valid = _ok_json(client.get(f"{SCAN_PREFIX}/{route}"))
    assert with_bad == only_valid


# --- SQ-4: the Data Quality route with a bad newest scan file -------------------------------------

def test_SQ4_the_data_quality_route_answers_200_with_a_bad_newest_scan(client, folders):
    scans, _ = folders
    _copy(scans, f"scans/{OLDER}")
    _put(scans, NEWEST, _bad("INTRADAY", {"symbol": EXTRA}))
    with_bad = _ok_json(client.get(f"{DQ_PREFIX}/latest"))
    (scans / NEWEST).unlink()
    only_valid = _ok_json(client.get(f"{DQ_PREFIX}/latest"))
    assert with_bad == only_valid


# --- SQ-5: an unknown text symbol is ignored, as today (declared: passes before and after) -------

@pytest.mark.parametrize("h", HORIZONS)
def test_SQ5_an_unknown_text_symbol_is_ignored_unchanged(client, folders, h):
    scans, _ = folders
    _copy(scans, f"scans/{NEWEST}")
    plain = _ok_json(client.get(f"{SCAN_PREFIX}/latest"))
    _put(scans, NEWEST, _with_extra(h))
    extra = _ok_json(client.get(f"{SCAN_PREFIX}/latest"))
    assert plain["status"] == "OK" and plain["skipped"] == []
    assert extra == plain


# --- SQ-6: an element nested 200 levels deep -------------------------------------------------------

def test_SQ6_an_element_nested_200_levels_deep_is_not_a_scan(client, folders):
    scans, _ = folders
    _put(scans, NEWEST, _bad("INTRADAY", _nested(200)))
    body = _ok_json(client.get(f"{SCAN_PREFIX}/latest"))
    assert body["status"] == "NO_SCAN"
    assert body["skipped"] == [{"file": NEWEST, "code": "NOT_A_SCAN"}]


# --- E-1 (T3-TESTREVIEW, COORD_814/4): the element rule runs before the duplicate check ---------

def test_SQ7_two_equal_bad_elements_are_not_a_scan_not_a_duplicate(client, folders):
    """Two null elements, the first one not last: ``NOT_A_SCAN`` (section 3), never ``DUPLICATE_SYMBOL``."""
    scans, _ = folders
    doc = _bad("INTRADAY", None)
    doc["sequence"]["INTRADAY"].insert(0, None)
    _put(scans, NEWEST, doc)
    body = _ok_json(client.get(f"{SCAN_PREFIX}/latest"))
    assert body["status"] == "NO_SCAN"
    assert body["skipped"] == [{"file": NEWEST, "code": "NOT_A_SCAN"}]
