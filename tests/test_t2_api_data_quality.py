"""Train 2 (COORD_784/1, T2-BE-TEST2): GET /api/data-quality/latest, api/routes/data_quality.py.

Contract: T2_API_CONTRACT.md r1 (3c18fffd...) sections 1.3 and 4 (D-BE-9, D-BE-11); fixtures through the
byte copies in tests/fixtures/t2/contract, checked against T2_FIXTURES.sha256 (04cf32ed...) (AC-1).

Interface fixed by these tests (test first; the build supplies it):
- ``api.routes.data_quality.router``: prefix ``/api/data-quality``, one GET route ``/latest`` returning
  ``data_quality_feed.feed.latest(DQ_DIR, now, scanner_feed.feed.SCAN_DIR)``, called through the module
  attributes at request time; ``now`` from a module-level ``datetime`` name; any error gives HTTP 500 with
  ``{"detail": "Data quality feed unavailable."}`` and logs only the exception type.
- ``api/server.py`` includes the router (its two added lines are pinned by tests/test_t2_freeze.py at
  registration, not here).

Safety (AC-7): FastAPI's in-process TestClient only (no server process, no port, no browser, no network);
DQ_DIR and SCAN_DIR are monkeypatched to tmp_path; nothing is written outside tmp_path.
"""
from __future__ import annotations

import ast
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

ROOT = Path(__file__).resolve().parents[1]
CON = Path(__file__).resolve().parent / "fixtures" / "t2" / "contract"
PREFIX = "/api/data-quality"
ERROR_BODY = {"detail": "Data quality feed unavailable."}
FORBIDDEN_TOP = {"sqlite3", "history_store", "market_intel", "market_scan", "execution", "safety", "paper",
                 "proposals", "setups", "autorun", "broker", "socket", "requests", "urllib", "subprocess", "threading"}

PINS = {
    "golden/dq_empty.json": "50a1abe6ea9134e8f0c57a0a8e48a713eefa59a4f275661db4759a126ee71f54",
    "golden/dq_warn.json": "2691179bbe745dd9f5a4e67326a6b454946dda991810f0f10d10c0079556bcbf",
    "reports/hdr_quality_ok.json": "e6dbd7a8b92e29e28a5e0a4e50dc5f2488807a4abc1cfa8cfdfe93bfd52e310c",
    "reports/hdr_quality_warn.json": "8fa522cdf47dc382f073b0d55b4e5e036c3e08f1058edf63b5b8d41f64c44b7f",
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


def _load(rel: str):
    return json.loads((CON / rel).read_bytes())


def _route():
    return importlib.import_module("api.routes.data_quality")


class _Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat("2026-12-10T22:00:00+00:00").astimezone(tz)


@pytest.fixture()
def folders(tmp_path, monkeypatch):
    dq = importlib.import_module("data_quality_feed.feed")
    feed = importlib.import_module("scanner_feed.feed")
    route = _route()
    monkeypatch.chdir(tmp_path)
    dq_original, scan_original = dq.DQ_DIR, feed.SCAN_DIR
    modules = _loaded("data_quality_feed", "scanner_feed", "api.routes.data_quality")
    reports = _redirect_default(monkeypatch, modules, dq_original, tmp_path / "dq")
    scans = _redirect_default(monkeypatch, modules, scan_original, tmp_path / "scan")
    monkeypatch.setattr(dq, "DQ_DIR", reports)
    monkeypatch.setattr(feed, "SCAN_DIR", scans)
    for name, value in (("DQ_DIR", reports), ("SCAN_DIR", scans)):
        if hasattr(route, name):
            monkeypatch.setattr(route, name, value)
    monkeypatch.setattr(route, "datetime", _Clock)
    return reports, scans


@pytest.fixture()
def client(folders):
    from api.server import app
    return TestClient(app)


def test_A01_the_router_has_exactly_one_get_route():
    router = _route().router
    assert router.prefix == PREFIX
    found = set()
    for r in router.routes:
        path = getattr(r, "path", "")
        if not path.startswith(PREFIX + "/"):
            path = PREFIX + path
        found.add((path, frozenset(getattr(r, "methods", None) or ())))
    assert found == {(f"{PREFIX}/latest", frozenset({"GET"}))}


def test_A02_the_app_serves_the_route():
    from api.server import app
    assert f"{PREFIX}/latest" in {getattr(r, "path", "") for r in app.routes}


def test_A03_route_returns_the_golden_for_the_report_folder(client, folders):
    reports, _ = folders
    for rel in ("reports/hdr_quality_ok.json", "reports/hdr_quality_warn.json"):
        (reports / Path(rel).name).write_bytes((CON / rel).read_bytes())
    resp = client.get(f"{PREFIX}/latest")
    assert resp.status_code == 200 and resp.json() == _load("golden/dq_warn.json")
    assert str(reports) not in resp.text


def test_A04_empty_folder_and_query_parameters_give_the_empty_golden(client):
    plain = client.get(f"{PREFIX}/latest")
    queried = client.get(f"{PREFIX}/latest", params={"folder": "C:/", "now": "2030-01-01T00:00:00+00:00"})
    assert plain.status_code == queried.status_code == 200
    assert plain.json() == queried.json() == _load("golden/dq_empty.json")


def test_A05_other_methods_are_not_allowed(client):
    for method in ("post", "put", "patch", "delete"):
        assert getattr(client, method)(f"{PREFIX}/latest").status_code == 405, method


def test_A06_route_error_is_the_fixed_500_body_without_a_path(folders, monkeypatch):
    reports, _ = folders

    def boom(*a, **k):
        raise OSError(str(reports / "secret" / "path"))
    monkeypatch.setattr(importlib.import_module("data_quality_feed.feed"), "latest", boom)
    from api.server import app
    resp = TestClient(app, raise_server_exceptions=False).get(f"{PREFIX}/latest")
    assert resp.status_code == 500
    assert resp.json() == ERROR_BODY
    assert str(reports) not in resp.text


def test_A07_the_route_module_imports_no_store_order_or_network_module():
    path = ROOT / "api" / "routes" / "data_quality.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            tops = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            tops = [(node.module or "").split(".")[0]]
        else:
            continue
        for top in tops:
            assert top not in FORBIDDEN_TOP, f"import {top}"
