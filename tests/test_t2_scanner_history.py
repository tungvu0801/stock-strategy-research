"""Train 2 (COORD_784/1, T2-BE-TEST2): scan history, ``scanner_feed.history`` and GET /api/scanner-feed/history.

Contract: T2_API_CONTRACT.md r1 (3c18fffd...) sections 1, 2.2 and 2.4 (D-BE-4: a fixed 20, no query
parameter); fixtures through the byte copies in tests/fixtures/t2/contract, checked against
T2_FIXTURES.sha256 (04cf32ed...) before use (AC-1).

Interface fixed by these tests (test first; the build supplies it):
- ``scanner_feed.history.history(folder, now)`` -> the /history body of contract 2.4.
- ``scanner_feed.history.completed(folder, now)`` -> the valid completed scan documents (contract 2.2),
  parsed, newest ``as_of`` first (ties: greater file name first), at most 20. The watchlist route uses it.
- ``api.routes.scanner_feed`` gains one GET route ``/history`` with Train 1's fixed 500 body; the route
  module keeps a module-level ``datetime`` name (``from datetime import datetime, timezone``), which the
  route tests replace to fix the clock.
- scanner_feed/history.py falls under Train 1's isolation tests (tests/test_t1_scanner_feed.py:318-374).

Safety (AC-7): FastAPI's in-process TestClient only (no server process, no port, no browser, no network);
SCAN_DIR is monkeypatched to tmp_path; files are written only under tmp_path.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# BE-S2/BE-S3 (COORD_789/1): before any call or request, every module-level binding of a default folder is
# redirected. Values are compared as resolved paths (a relative value is taken from the worktree root, where
# pytest starts). A binding equal to the folder, or to a proper ancestor of it below the worktree root, is
# pointed at its counterpart under tmp_base; a container (dict, list, tuple, set, one level deep) holding
# either fails the test before any call. The worktree root itself is never redirected.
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
PREFIX = "/api/scanner-feed"
ROW_KEYS = {"as_of", "status", "run_codes", "intraday_count", "swing_count", "scan_sha256"}
ERROR_BODY = {"detail": "Scanner feed unavailable."}

PINS = {
    "cases.json": "0115a8b855b801289e79fa9fe5143b8f9bf6438219879fdd473a91efc6de642a",
    "golden/history_empty.json": "1fbf2ebea01816480fb43d8494f1939db3400edb115828d42a71de5010ae5e57",
    "golden/history_ok.json": "3a1b3d5d61ee52b09a872feebbb4c54ac27818ad67a4c5896342ee63b9370c6f",
    "scans/automation_status.json": "6dcec92b71f64c4f6faed7c9d1db9fde8903be1fb3eb121133766fa6c284925f",
    "scans/scan_2026-12-08.json": "1e96179cc5711c3675bb63ecaad7ed014fea5b9a5048cffe4be078e4699a0269",
    "scans/scan_2026-12-09.json": "b3b95cff39c60e5ce5909e9bed1ba57de0fe9cb515da63beab345ef884b1953a",
    "scans/scan_2026-12-10.json": "a13931d25d78d7fc223dfd49ae051a9d3448351aea6ba1bd6d52d0adb4aa0119",
}


@pytest.fixture(autouse=True, scope="module")
def _copies_match_pins():
    for rel, want in PINS.items():
        assert hashlib.sha256((CON / rel).read_bytes()).hexdigest() == want, rel


# D-T2-10 (COORD_788/1): the worktree's real data/market_scans/ is the same before and after every test.
REAL_SCANS = Path(__file__).resolve().parents[1] / "data" / "market_scans"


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


def _history():
    return importlib.import_module("scanner_feed.history")


def _load(rel: str):
    return json.loads((CON / rel).read_bytes())


def _now() -> datetime:
    return datetime.fromisoformat(_load("cases.json")["now"])


def _all_scans(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for rel in ("scans/scan_2026-12-08.json", "scans/scan_2026-12-09.json", "scans/scan_2026-12-10.json",
                "scans/automation_status.json"):
        (folder / Path(rel).name).write_bytes((CON / rel).read_bytes())
    return folder


def _put(folder: Path, name: str, doc) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")


# --- the pure function ----------------------------------------------------------------------

def test_H01_history_equals_the_contract_golden(tmp_path):
    assert _history().history(_all_scans(tmp_path / "scans"), _now()) == _load("golden/history_ok.json")


def test_H02_empty_and_missing_folders_give_the_empty_golden(tmp_path):
    (tmp_path / "empty").mkdir()
    assert _history().history(tmp_path / "empty", _now()) == _load("golden/history_empty.json")
    assert _history().history(tmp_path / "missing", _now()) == _load("golden/history_empty.json")


def test_H03_rows_carry_exactly_the_contract_keys_and_no_file_name(tmp_path):
    folder = _all_scans(tmp_path / "scans")
    body = _history().history(folder, _now())
    assert all(set(row) == ROW_KEYS for row in body["scans"])
    text = json.dumps(body)
    assert "scan_2026-12-" not in text and str(tmp_path) not in text


def test_H04_invalid_future_and_duplicate_documents_are_left_out(tmp_path):
    folder = _all_scans(tmp_path / "scans")
    base = _load("scans/scan_2026-12-10.json")
    future = dict(base, as_of="2026-12-11T21:30:00+00:00")
    dup = json.loads(json.dumps(base))
    dup["sequence"]["INTRADAY"].append("AAA")
    _put(folder, "scan_future.json", future)
    _put(folder, "scan_dup.json", dup)
    _put(folder, "scan_bad.json", '{"scan": ')
    assert _history().history(folder, _now()) == _load("golden/history_ok.json")


def test_H05_at_most_twenty_rows_newest_first(tmp_path):
    base = _load("scans/scan_2026-12-10.json")
    first = datetime.fromisoformat(base["as_of"])
    folder = tmp_path / "scans"
    for i in range(21):
        _put(folder, f"scan_n{i:02d}.json", dict(base, as_of=(first - timedelta(hours=i)).isoformat()))
    rows = _history().history(folder, _now())["scans"]
    assert len(rows) == 20
    assert [r["as_of"] for r in rows] == [(first - timedelta(hours=i)).isoformat() for i in range(20)]


def test_H06_equal_as_of_breaks_ties_by_the_greater_file_name(tmp_path):
    base = _load("scans/scan_2026-12-10.json")
    folder = tmp_path / "scans"
    _put(folder, "scan_2026-12-10.json", base)
    _put(folder, "scan_2026-12-10b.json", dict(base, scan_sha256="d" * 64))
    rows = _history().history(folder, _now())["scans"]
    assert [r["scan_sha256"] for r in rows] == ["d" * 64, "c" * 64]


def test_H07_a_not_completed_document_is_listed_with_its_status(tmp_path):
    base = _load("scans/scan_2026-12-10.json")
    _put(tmp_path / "scans", "scan_x.json", dict(base, run={"status": "BLOCKED", "codes": ["X"]}))
    rows = _history().history(tmp_path / "scans", _now())["scans"]
    assert rows == [{"as_of": base["as_of"], "status": "NOT_COMPLETED", "run_codes": ["X"], "intraday_count": 2,
                     "swing_count": 2, "scan_sha256": base["scan_sha256"]}]


def test_H08_completed_documents_newest_first_and_only_completed(tmp_path):
    folder = _all_scans(tmp_path / "scans")
    base = _load("scans/scan_2026-12-10.json")
    _put(folder, "scan_blocked.json", dict(base, as_of="2026-12-10T21:45:00+00:00", run={"status": "BLOCKED", "codes": []}))
    docs = _history().completed(folder, _now())
    assert [d["session"]["session_date"] for d in docs] == ["2026-12-10", "2026-12-09", "2026-12-08"]
    assert all(d["run"]["status"] == "COMPLETED" for d in docs)


def _snapshot(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_H09_history_writes_nothing(tmp_path):
    folder = _all_scans(tmp_path / "scans")
    before = _snapshot(tmp_path)
    assert _history().history(folder, _now()) == _history().history(folder, _now())
    assert _snapshot(tmp_path) == before


# --- the route ----------------------------------------------------------------------------

class _Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat("2026-12-10T22:00:00+00:00").astimezone(tz)


@pytest.fixture()
def scan_dir(tmp_path, monkeypatch):
    feed = importlib.import_module("scanner_feed.feed")
    route = importlib.import_module("api.routes.scanner_feed")
    monkeypatch.chdir(tmp_path)
    folder = _redirect_default(monkeypatch, _loaded("scanner_feed", "api.routes.scanner_feed"), feed.SCAN_DIR,
                               tmp_path / "default")
    monkeypatch.setattr(feed, "SCAN_DIR", folder)
    if hasattr(route, "SCAN_DIR"):
        monkeypatch.setattr(route, "SCAN_DIR", folder)
    monkeypatch.setattr(route, "datetime", _Clock)
    monkeypatch.setattr(route, "load_watchlist", lambda *a, **k: ["MMM", "AAA"])
    return folder


@pytest.fixture()
def client(scan_dir):
    from api.server import app
    return TestClient(app)


def test_H10_the_router_has_exactly_three_get_routes():
    router = importlib.import_module("api.routes.scanner_feed").router
    found = set()
    for r in router.routes:
        path = getattr(r, "path", "")
        if not path.startswith(PREFIX + "/"):
            path = PREFIX + path
        found.add((path, frozenset(getattr(r, "methods", None) or ())))
    assert found == {(f"{PREFIX}/latest", frozenset({"GET"})), (f"{PREFIX}/watchlist", frozenset({"GET"})),
                     (f"{PREFIX}/history", frozenset({"GET"}))}


def test_H11_route_returns_the_golden_and_ignores_query_parameters(client, scan_dir):
    _all_scans(scan_dir)
    plain = client.get(f"{PREFIX}/history")
    assert plain.status_code == 200 and plain.json() == _load("golden/history_ok.json")
    queried = client.get(f"{PREFIX}/history", params={"limit": "1", "folder": "x", "now": "2030-01-01T00:00:00+00:00"})
    assert queried.status_code == 200 and queried.json() == plain.json()
    assert str(scan_dir) not in plain.text


def test_H12_route_on_an_empty_folder_gives_the_empty_golden(client):
    resp = client.get(f"{PREFIX}/history")
    assert resp.status_code == 200 and resp.json() == _load("golden/history_empty.json")


def test_H13_other_methods_are_not_allowed(client):
    for method in ("post", "put", "patch", "delete"):
        assert getattr(client, method)(f"{PREFIX}/history").status_code == 405, method


def test_H14_route_error_is_the_fixed_500_body_without_a_path(scan_dir, monkeypatch):
    def boom(*a, **k):
        raise OSError(str(scan_dir / "secret" / "path"))
    monkeypatch.setattr(importlib.import_module("scanner_feed.history"), "history", boom)
    from api.server import app
    resp = TestClient(app, raise_server_exceptions=False).get(f"{PREFIX}/history")
    assert resp.status_code == 500
    assert resp.json() == ERROR_BODY
    assert str(scan_dir) not in resp.text
