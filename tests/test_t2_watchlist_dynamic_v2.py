"""Train 2 (COORD_784/1, T2-BE-TEST2): Dynamic Watchlist V2 and the V2 bodies of the scanner-feed routes.

Contract: T2_API_CONTRACT.md r1 (3c18fffd...) sections 1, 2.1 and 3.1 (D-BE-8: null for MANUAL-only
entries; D-UI-3: no add or remove control); fixtures through the byte copies in tests/fixtures/t2/contract,
checked against T2_FIXTURES.sha256 (04cf32ed...) before use (AC-1).

Interface fixed by these tests (test first; the build supplies it):
- ``scanner_feed.watchlist_dynamic.build(manual, feed)`` stays the V1 function, unchanged.
- ``scanner_feed.watchlist_dynamic.build_v2(manual, feed, documents)`` -> the V2 /watchlist body; ``feed`` is
  a /latest body (V1 or V2) and ``documents`` the list of ``scanner_feed.history.completed(folder, now)``.
  It is pure: it changes no input and persists nothing.
- GET /api/scanner-feed/latest returns ``feed.latest_v2(SCAN_DIR, now)`` and GET /api/scanner-feed/watchlist
  returns ``build_v2(load_watchlist(), <that feed>, completed(SCAN_DIR, now))``; the route module keeps a
  module-level ``datetime`` name, which these tests replace to fix the clock.

Safety (AC-7): FastAPI's in-process TestClient only; SCAN_DIR and load_watchlist are monkeypatched, so the
real data/market_scans folder and watchlist file are never read; files are written only under tmp_path.
"""
from __future__ import annotations

import copy
import hashlib
import importlib
import json
import os
import sys
from datetime import datetime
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
T1 = TESTS / "fixtures" / "t1"
PREFIX = "/api/scanner-feed"
V2_ENTRY = {"first_seen", "days_listed"}
NOW_F1 = datetime.fromisoformat("2026-12-08T16:30:00+00:00")  # Train 1's F1 time (test_t1_scanner_feed.py:31)
T1_MANUAL = ["ZZZ", "aaa"]                                      # Train 1's route MANUAL (test_t1_api_scanner_feed.py:31)

PINS = {
    "cases.json": "0115a8b855b801289e79fa9fe5143b8f9bf6438219879fdd473a91efc6de642a",
    "golden/feed_v2_ok.json": "c46793543ffad0c1d8a6addc9cae9510b5af42d03675b4f2309b6ae49cbf7fe2",
    "golden/watchlist_v2_changes.json": "d5f5e5c1ca7d5ad84ff3b67825d596c6acbc9f444ef51c2ec3d78f1cc3a32387",
    "golden/watchlist_v2_ok.json": "23b02137ad2ad64a86eb0fda9320eaa3161c8af501544ded6e0635998b91afe7",
    "scans/automation_status.json": "6dcec92b71f64c4f6faed7c9d1db9fde8903be1fb3eb121133766fa6c284925f",
    "scans/scan_2026-12-08.json": "1e96179cc5711c3675bb63ecaad7ed014fea5b9a5048cffe4be078e4699a0269",
    "scans/scan_2026-12-09.json": "b3b95cff39c60e5ce5909e9bed1ba57de0fe9cb515da63beab345ef884b1953a",
    "scans/scan_2026-12-10.json": "a13931d25d78d7fc223dfd49ae051a9d3448351aea6ba1bd6d52d0adb4aa0119",
}
T1_PINS = {
    "ok/scan_2026-12-07.json": "c5b0630c5f7d8bc8e5f825d63eef33eb47a3980268e0dfe5fdf3465c97c6e2c6",
    "ok/scan_2026-12-08.json": "b495c0c16179bad3a427659d98f009429b8b97cf4565d83572c1f61c5ef2a6c4",
    "ok/scan_broken.json": "2377b7064997176b8da770962f9e739a50ffaf5c2d040d95d59c5dc005e3e68c",
    "golden/watchlist_ok.json": "36c9a76e46fc4cefe9f2bec1c8fd8b06c2371b85c0208b272a1fbbf3da686edf",
}


@pytest.fixture(autouse=True, scope="module")
def _copies_match_pins():
    for rel, want in PINS.items():
        assert hashlib.sha256((CON / rel).read_bytes()).hexdigest() == want, rel
    for rel, want in T1_PINS.items():
        assert hashlib.sha256((T1 / rel).read_bytes()).hexdigest() == want, rel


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


def _mod(name: str):
    return importlib.import_module(name)


def _load(rel: str):
    return json.loads((CON / rel).read_bytes())


def _cases() -> dict:
    return _load("cases.json")


def _now(key: str = "now") -> datetime:
    return datetime.fromisoformat(_cases()[key])


def _copy_in(folder: Path, rels) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for rel in rels:
        (folder / Path(rel).name).write_bytes((CON / rel).read_bytes())
    return folder


ALL = ["scans/scan_2026-12-08.json", "scans/scan_2026-12-09.json", "scans/scan_2026-12-10.json",
       "scans/automation_status.json"]


def _v2(folder: Path, now: datetime, manual) -> dict:
    feed = _mod("scanner_feed.feed")
    docs = _mod("scanner_feed.history").completed(folder, now)
    return _mod("scanner_feed.watchlist_dynamic").build_v2(manual, feed.latest(folder, now), docs)


def _strip_v2(body: dict) -> dict:
    out = {k: v for k, v in body.items() if k != "changes"}
    out["entries"] = [{k: v for k, v in e.items() if k not in V2_ENTRY} for e in body["entries"]]
    return out


# --- goldens ------------------------------------------------------------------------------

def test_W01_one_document_gives_the_ok_golden(tmp_path):
    folder = _copy_in(tmp_path / "scans", ["scans/scan_2026-12-10.json", "scans/automation_status.json"])
    assert _v2(folder, _now(), _cases()["manual_watchlist"]) == _load("golden/watchlist_v2_ok.json")


def test_W02_three_documents_give_the_changes_golden(tmp_path):
    folder = _copy_in(tmp_path / "scans", ALL)
    assert _v2(folder, _now(), _cases()["manual_watchlist"]) == _load("golden/watchlist_v2_changes.json")


def test_W03_v1_oracle_train1_inputs_minus_the_v2_keys_equal_the_train1_golden():
    body = _v2(T1 / "ok", NOW_F1, T1_MANUAL)
    assert _strip_v2(body) == json.loads((T1 / "golden" / "watchlist_ok.json").read_bytes())


def test_W04_v1_build_is_unchanged_and_has_no_v2_key(tmp_path):
    folder = _copy_in(tmp_path / "scans", ALL)
    feed = _mod("scanner_feed.feed").latest(folder, _now())
    v1 = _mod("scanner_feed.watchlist_dynamic").build(_cases()["manual_watchlist"], feed)
    assert v1 == _strip_v2(_load("golden/watchlist_v2_changes.json"))


def test_W05_a_feed_that_is_not_ok_gives_no_scanner_entry_and_no_changes(tmp_path):
    folder = _copy_in(tmp_path / "scans", ALL)
    body = _v2(folder, _now("now_automation_stale"), _cases()["manual_watchlist"])
    assert body["status"] == "STALE" and body["changes"] is None
    assert body["entries"] == [
        {"symbol": "AAA", "sources": ["MANUAL"], "horizons": [], "intraday_rank": None, "first_seen": None, "days_listed": None},
        {"symbol": "MMM", "sources": ["MANUAL"], "horizons": [], "intraday_rank": None, "first_seen": None, "days_listed": None},
    ]


def test_W06_manual_only_entries_have_null_listing_fields(tmp_path):
    folder = _copy_in(tmp_path / "scans", ALL)
    body = _v2(folder, _now(), ["MMM"])
    mmm = [e for e in body["entries"] if e["symbol"] == "MMM"]
    assert mmm == [{"symbol": "MMM", "sources": ["MANUAL"], "horizons": [], "intraday_rank": None,
                    "first_seen": None, "days_listed": None}]


def test_W07_build_v2_changes_no_input(tmp_path):
    folder = _copy_in(tmp_path / "scans", ALL)
    feed = _mod("scanner_feed.feed").latest(folder, _now())
    docs = _mod("scanner_feed.history").completed(folder, _now())
    manual = list(_cases()["manual_watchlist"])
    keep = (copy.deepcopy(manual), copy.deepcopy(feed), copy.deepcopy(docs))
    first = _mod("scanner_feed.watchlist_dynamic").build_v2(manual, feed, docs)
    second = _mod("scanner_feed.watchlist_dynamic").build_v2(manual, feed, docs)
    assert first == second
    assert (manual, feed, docs) == keep


# --- routes (V2 bodies) -------------------------------------------------------------------

class _Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat("2026-12-10T22:00:00+00:00").astimezone(tz)


@pytest.fixture()
def scan_dir(tmp_path, monkeypatch):
    feed = _mod("scanner_feed.feed")
    route = _mod("api.routes.scanner_feed")
    monkeypatch.chdir(tmp_path)
    folder = _redirect_default(monkeypatch, _loaded("scanner_feed", "api.routes.scanner_feed"), feed.SCAN_DIR,
                               tmp_path / "default")
    monkeypatch.setattr(feed, "SCAN_DIR", folder)
    if hasattr(route, "SCAN_DIR"):
        monkeypatch.setattr(route, "SCAN_DIR", folder)
    monkeypatch.setattr(route, "datetime", _Clock)
    monkeypatch.setattr(route, "load_watchlist", lambda *a, **k: list(_cases()["manual_watchlist"]))
    return folder


@pytest.fixture()
def client(scan_dir):
    from api.server import app
    return TestClient(app)


def test_W08_latest_route_returns_the_v2_golden(client, scan_dir):
    _copy_in(scan_dir, ALL)
    resp = client.get(f"{PREFIX}/latest")
    assert resp.status_code == 200 and resp.json() == _load("golden/feed_v2_ok.json")
    assert str(scan_dir) not in resp.text


def test_W09_watchlist_route_returns_the_v2_changes_golden(client, scan_dir):
    _copy_in(scan_dir, ALL)
    resp = client.get(f"{PREFIX}/watchlist", params={"add": "XYZ", "remove": "AAA"})
    assert resp.status_code == 200 and resp.json() == _load("golden/watchlist_v2_changes.json")


def test_W10_watchlist_route_has_no_write_method(client):
    for method in ("post", "put", "patch", "delete"):
        assert getattr(client, method)(f"{PREFIX}/watchlist").status_code == 405, method


T1_ERROR_BODY = {"detail": "Scanner feed unavailable."}  # Train 1's _ERROR_BODY (adl\t1\T1_DIFF.r2.patch:48)


@pytest.mark.parametrize("path", ["latest", "watchlist"])
def test_W11_route_error_on_latest_and_watchlist_is_train1_fixed_500_body(scan_dir, monkeypatch, path):
    def boom(*a, **k):
        raise OSError(str(scan_dir / "secret" / "path"))
    feed = _mod("scanner_feed.feed")
    route = _mod("api.routes.scanner_feed")
    if path == "latest":
        monkeypatch.setattr(feed, "latest_v2", boom)
        if hasattr(route, "latest_v2"):
            monkeypatch.setattr(route, "latest_v2", boom)
    else:
        monkeypatch.setattr(route, "load_watchlist", boom)
    from api.server import app
    resp = TestClient(app, raise_server_exceptions=False).get(f"{PREFIX}/{path}")
    assert resp.status_code == 500
    assert resp.json() == T1_ERROR_BODY
    assert str(scan_dir) not in resp.text and "secret" not in resp.text
