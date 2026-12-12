"""Train 1 (COORD_715): HTTP routes of the scanner feed, api/routes/scanner_feed.py.

Contract: TRAIN1_API_CONTRACT.md r1, sections 2, 3, 4, 5 and 7 (AC-1, AC-2, AC-9).

- GET /api/scanner-feed/latest returns section 3 for SCAN_DIR; GET
  /api/scanner-feed/watchlist returns section 4 with load_watchlist() as manual.
- Only these two paths, GET only; a route error is HTTP 500 without a file path.
- The route module's imports are checked by AST (section 2).

Safety (AC-7): FastAPI's in-process TestClient only: no server process, no port, no
browser, no network. SCAN_DIR and load_watchlist are monkeypatched to pytest's tmp_path
and to a fixed list, so the real data/market_scans folder and watchlist file are never
read; nothing is written outside tmp_path.
"""
from __future__ import annotations

import ast
import hashlib
import importlib
import json
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures" / "t1"
PREFIX = "/api/scanner-feed"
MANUAL = ["ZZZ", "aaa"]
DISCLAIMER = ("Research candidates only: not buy or sell recommendations, "
              "not strategy signals and not orders.")
# The pins of T1_FIXTURES.sha256 (COA PIN 47cf009f...); every copy is checked before use.
PINS = {
    "ok/scan_2026-12-07.json": "c5b0630c5f7d8bc8e5f825d63eef33eb47a3980268e0dfe5fdf3465c97c6e2c6",
    "ok/scan_2026-12-08.json": "b495c0c16179bad3a427659d98f009429b8b97cf4565d83572c1f61c5ef2a6c4",
    "ok/scan_broken.json": "2377b7064997176b8da770962f9e739a50ffaf5c2d040d95d59c5dc005e3e68c",
    "blocked/scan_2026-12-08.json": "237d9bea7c7ed258fdca8a24f18b3eaa063b78275582d41a3f37362840634cfb",
    "golden/feed_ok.json": "7975dd4fee1389fe869419fffe0625d7c7f0b584fd68c6e6522cccd307741b80",
    "golden/feed_stale.json": "2d0f888a8eae8be0cbad5ab16b51a4b2d9aa25203f5aa23608c89444b308c4fd",
    "golden/feed_noscan.json": "001bbae9cb0b38665a68168a74c7013bc2fb246662c98780b075836e3f5af45e",
    "golden/feed_notcompleted.json": "b504b2c8a1d150b16690072e0d939d900154342624cd587bc3250d08a452f178",
    "golden/watchlist_ok.json": "36c9a76e46fc4cefe9f2bec1c8fd8b06c2371b85c0208b272a1fbbf3da686edf",
    "golden/watchlist_stale.json": "553b0385bb53c0b7d7e8e9e800596dc0a23f1d42e89accd069d8ad34d1a9cb84",
}


@pytest.fixture(autouse=True, scope="module")
def _fixture_copies_match_pins():
    for rel, want in PINS.items():
        assert hashlib.sha256((FIX / rel).read_bytes()).hexdigest() == want, rel


def _golden(name: str):
    return json.loads((FIX / "golden" / name).read_bytes())


def _v1(body: dict) -> dict:
    """D-T2-4 (TRAIN2_TASK.r2 section 1): removes exactly the declared V2 keys where present.

    /latest: top-level ``automation``, per horizon ``ineligible``, per candidate ``state`` and ``reasons``;
    /watchlist: top-level ``changes``, per entry ``first_seen`` and ``days_listed``. Nothing else changes.
    """
    out = {k: v for k, v in body.items() if k not in {"automation", "changes"}}
    if isinstance(out.get("horizons"), dict):
        horizons = {}
        for h, entry in out["horizons"].items():
            e = {k: v for k, v in entry.items() if k != "ineligible"}
            if isinstance(e.get("candidates"), list):
                e["candidates"] = [{k: v for k, v in c.items() if k not in {"state", "reasons"}}
                                   for c in e["candidates"]]
            horizons[h] = e
        out["horizons"] = horizons
    if isinstance(out.get("entries"), list):
        out["entries"] = [{k: v for k, v in e.items() if k not in {"first_seen", "days_listed"}}
                          for e in out["entries"]]
    return out


def _route_module():
    return importlib.import_module("api.routes.scanner_feed")


def _set(monkeypatch, name: str, value) -> None:
    """Patch a name in scanner_feed.feed and, where the route module holds its own
    reference (from-import), there too."""
    feed = importlib.import_module("scanner_feed.feed")
    route = _route_module()
    if hasattr(feed, name):
        monkeypatch.setattr(feed, name, value)
    if hasattr(route, name):
        monkeypatch.setattr(route, name, value)


@pytest.fixture()
def scan_dir(tmp_path, monkeypatch):
    folder = tmp_path / "market_scans"
    folder.mkdir()
    _set(monkeypatch, "SCAN_DIR", folder)
    route = _route_module()
    assert hasattr(route, "load_watchlist")  # contract section 2: the route imports load_watchlist
    monkeypatch.setattr(route, "load_watchlist", lambda *a, **k: list(MANUAL))
    return folder


@pytest.fixture()
def client(scan_dir):
    from api.server import app
    return TestClient(app)


# --- routes ------------------------------------------------------------------------------

def test_only_two_get_routes_under_prefix():
    # Routes come from the router object (COORD_718 F-2); every route of the router counts.
    router = importlib.import_module("api.routes.scanner_feed").router
    assert router.prefix == PREFIX
    found = set()
    for r in router.routes:
        path = getattr(r, "path", "")
        if not path.startswith(PREFIX + "/"):
            path = PREFIX + path  # route stored relative to the router prefix
        found.add((path, frozenset(getattr(r, "methods", None) or ())))
    assert found == {(f"{PREFIX}/latest", frozenset({"GET"})),
                     (f"{PREFIX}/watchlist", frozenset({"GET"})),
                     (f"{PREFIX}/history", frozenset({"GET"}))}


def test_other_methods_not_allowed(client):
    for path in ("latest", "watchlist"):
        for method in ("post", "put", "patch", "delete"):
            resp = getattr(client, method)(f"{PREFIX}/{path}")
            assert resp.status_code == 405, (method, path)


def test_unknown_path_is_404(client):
    assert client.get(f"{PREFIX}/run").status_code == 404


# --- latest ------------------------------------------------------------------------------

def test_latest_no_scan_equals_golden(client):
    resp = client.get(f"{PREFIX}/latest")
    assert resp.status_code == 200
    assert _v1(resp.json()) == _golden("feed_noscan.json")


def test_latest_missing_scan_dir_is_no_scan(client, scan_dir, monkeypatch):
    _set(monkeypatch, "SCAN_DIR", scan_dir / "missing")
    resp = client.get(f"{PREFIX}/latest")
    assert resp.status_code == 200
    assert _v1(resp.json()) == _golden("feed_noscan.json")


def test_latest_reads_scan_dir_with_current_time(client, scan_dir):
    for rel in ("ok/scan_2026-12-07.json", "ok/scan_2026-12-08.json", "ok/scan_broken.json"):
        shutil.copyfile(FIX / rel, scan_dir / Path(rel).name)
    resp = client.get(f"{PREFIX}/latest")
    assert resp.status_code == 200
    body = resp.json()
    ok = _golden("feed_ok.json")
    assert set(_v1(body)) == set(ok)
    assert body["contract"] == "t1_scanner_feed_v1" and body["observational"] is True
    assert body["scan"] == ok["scan"]
    assert body["skipped"] == ok["skipped"]
    assert _v1(body)["horizons"] == ok["horizons"]
    # the current UTC time is used: the 2026-12-08 document is at least as old as at F1
    assert body["age_minutes"] >= ok["age_minutes"]
    assert body["status"] in ("OK", "STALE")
    assert str(scan_dir) not in resp.text


def test_latest_ignores_query_parameters(client):
    resp = client.get(f"{PREFIX}/latest", params={"folder": str(FIX / "ok"), "now": "2026-12-08T16:30:00+00:00"})
    assert resp.status_code == 200
    assert _v1(resp.json()) == _golden("feed_noscan.json")


# --- watchlist ----------------------------------------------------------------------------

def test_watchlist_uses_load_watchlist_and_feed(client):
    resp = client.get(f"{PREFIX}/watchlist")
    assert resp.status_code == 200
    # literal expected body, fixed by contract sections 4 and 6 (BE-2)
    assert _v1(resp.json()) == {
        "contract": "t1_dynamic_watchlist_v1",
        "status": "NO_SCAN",
        "as_of": None,
        "entries": [
            {"symbol": "AAA", "sources": ["MANUAL"], "horizons": [], "intraday_rank": None},
            {"symbol": "ZZZ", "sources": ["MANUAL"], "horizons": [], "intraday_rank": None},
        ],
        "disclaimer": DISCLAIMER,
        "observational": True,
    }


def test_watchlist_with_scan_documents(client, scan_dir):
    for rel in ("ok/scan_2026-12-07.json", "ok/scan_2026-12-08.json", "ok/scan_broken.json"):
        shutil.copyfile(FIX / rel, scan_dir / Path(rel).name)
    body = client.get(f"{PREFIX}/watchlist").json()
    if body["status"] == "OK":
        assert _v1(body) == _golden("watchlist_ok.json")
    else:
        assert body["status"] == "STALE"
        assert _v1(body) == _golden("watchlist_stale.json")


# --- errors -------------------------------------------------------------------------------

def test_route_error_is_500_without_path(scan_dir, monkeypatch):
    secret_path = str(scan_dir / "scan_secret_location.json")

    def boom(*a, **k):
        raise OSError(f"cannot read {secret_path}")

    _set(monkeypatch, "latest", boom)
    from api.server import app
    c = TestClient(app, raise_server_exceptions=False)
    for path in ("latest", "watchlist"):
        resp = c.get(f"{PREFIX}/{path}")
        assert resp.status_code == 500, path
        assert secret_path not in resp.text and str(scan_dir) not in resp.text, path
        assert "scan_secret_location" not in resp.text, path


# --- isolation of the route module, by AST (contract section 2) -------------------------

def test_route_module_imports():
    path = ROOT / "api" / "routes" / "scanner_feed.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    stdlib = set(sys.stdlib_module_names)
    banned_std = {"socket", "ssl", "http", "urllib", "sqlite3", "threading", "multiprocessing",
                  "subprocess", "asyncio", "concurrent", "shutil", "tempfile", "os"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                top = a.name.split(".")[0]
                assert a.name in ("scanner_feed", "scanner_feed.feed", "scanner_feed.watchlist_dynamic", "fastapi") \
                    or (top in stdlib and top not in banned_std), a.name
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            top = mod.split(".")[0]
            if mod == "scanner.watchlist":
                assert [a.name for a in node.names] == ["load_watchlist"]
            elif top in ("scanner_feed", "fastapi"):
                pass
            else:
                assert node.level == 0 and top in stdlib and top not in banned_std, mod


def test_route_module_declares_get_only():
    tree = ast.parse((ROOT / "api" / "routes" / "scanner_feed.py").read_text(encoding="utf-8"))
    verbs = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in {"get", "post", "put", "patch", "delete",
                                                             "api_route", "websocket", "add_api_route"}:
            if isinstance(node.value, ast.Name) and node.value.id == "router":
                verbs.add(node.attr)
    assert verbs == {"get"}
