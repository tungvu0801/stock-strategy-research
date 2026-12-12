"""Train 2 (COORD_784/1, T2-BE-TEST2): the read-only data-quality feed ``data_quality_feed.feed``.

Contract: T2_API_CONTRACT.md r1 (3c18fffd...) sections 1 and 4 (PD-6, D-BE-7, D-BE-9, D-T2-1); fixtures
through the byte copies in tests/fixtures/t2/contract, checked against T2_FIXTURES.sha256 (04cf32ed...)
before use (AC-1).

Interface fixed by these tests (test first; the build supplies it):
- ``data_quality_feed.feed.latest(folder, now, scan_folder)`` -> the body of contract section 4; ``folder``
  holds ``hdr_quality_*.json`` report files, ``scan_folder`` is passed to ``scanner_feed.feed.latest``.
- ``data_quality_feed.feed.DQ_DIR`` is a ``pathlib.Path`` constant (the folder of D-BE-7).
- The package imports only the standard library and ``scanner_feed``; it opens no SQLite file, writes
  nothing and uses no network (AC-2).

Safety (AC-7): no process launch, no browser, no network, no port, no real data (the reports are synthetic
fixtures); files are written only under tmp_path; the fixture folders are only read.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CON = Path(__file__).resolve().parent / "fixtures" / "t2" / "contract"
FORBIDDEN_KEYS = {"open", "high", "low", "close", "volume", "return", "pnl"}
NOT_PASSED = {"storage", "licence", "holds", "kind", "build_hash", "gaps_by_reason", "runs_2_or_more", "per_instrument"}
FORBIDDEN_TOP = {
    "sqlite3", "dbm", "shelve", "socket", "ssl", "http", "urllib", "requests", "ftplib", "smtplib", "subprocess",
    "threading", "_thread", "multiprocessing", "concurrent", "asyncio", "sched", "shutil", "tempfile",
    "importlib", "pkgutil", "runpy", "history_store", "market_intel", "market_scan", "config", "api",
    "execution", "paper", "broker",
}
WRITE_ATTRS = {"write_text", "write_bytes", "mkdir", "makedirs", "touch", "unlink", "remove",
               "rename", "replace", "rmdir", "rmtree", "symlink_to", "chmod"}
REPORTS = {
    "ok": "reports/hdr_quality_ok.json",
    "warn": "reports/hdr_quality_warn.json",
    "block": "reports/hdr_quality_block.json",
    "insufficient": "reports/hdr_quality_insufficient.json",
}

PINS = {
    "cases.json": "0115a8b855b801289e79fa9fe5143b8f9bf6438219879fdd473a91efc6de642a",
    "golden/dq_empty.json": "50a1abe6ea9134e8f0c57a0a8e48a713eefa59a4f275661db4759a126ee71f54",
    "golden/dq_fail.json": "e7cf391633f7c964bc9f719173eb974783d520db49f9d6ca1a7c49298d6a768c",
    "golden/dq_ok.json": "cb82569bd516819a68306af6ccebc9ac066d4687b3d3aa23c918c41a8294c1de",
    "golden/dq_warn.json": "2691179bbe745dd9f5a4e67326a6b454946dda991810f0f10d10c0079556bcbf",
    "reports/hdr_quality_block.json": "3cc2c520cd079de99df096fb9bd2255d9d5e219f3c8991666dd3b3c88ba973c2",
    "reports/hdr_quality_insufficient.json": "18d6e5398ff4bdf2f02c95edbb756632524f321bc9ab2d3a902d6a6090767fec",
    "reports/hdr_quality_ok.json": "e6dbd7a8b92e29e28a5e0a4e50dc5f2488807a4abc1cfa8cfdfe93bfd52e310c",
    "reports/hdr_quality_warn.json": "8fa522cdf47dc382f073b0d55b4e5e036c3e08f1058edf63b5b8d41f64c44b7f",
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


def _dq():
    return importlib.import_module("data_quality_feed.feed")


def _load(rel: str):
    return json.loads((CON / rel).read_bytes())


def _cases() -> dict:
    return _load("cases.json")


def _now() -> datetime:
    return datetime.fromisoformat(_cases()["now"])


def _reports(folder: Path, keys) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for key in keys:
        rel = REPORTS[key]
        (folder / Path(rel).name).write_bytes((CON / rel).read_bytes())
    return folder


def _empty(tmp_path: Path) -> Path:
    scans = tmp_path / "scans"
    scans.mkdir(exist_ok=True)
    return scans


def _at(doc, path):
    for key in path:
        doc = doc[key]
    return doc


def _case_bytes(case) -> bytes:
    base = (CON / case["base"]).read_bytes()
    if case["op"] == "replace_bytes_hex":
        return bytes.fromhex(case["value"])
    assert case["op"] == "set", case["op"]
    doc = copy.deepcopy(json.loads(base))
    _at(doc, case["path"][:-1])[case["path"][-1]] = case["value"]
    return json.dumps(doc).encode("utf-8")


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


# --- goldens ------------------------------------------------------------------------------

@pytest.mark.parametrize("keys, golden", [
    (["ok"], "golden/dq_ok.json"),
    (["ok", "warn"], "golden/dq_warn.json"),
    (["ok", "warn", "block", "insufficient"], "golden/dq_fail.json"),
])
def test_D01_report_sets_give_the_contract_goldens(tmp_path, keys, golden):
    folder = _reports(tmp_path / "reports", keys)
    assert _dq().latest(folder, _now(), _empty(tmp_path)) == _load(golden)


def test_D02_empty_and_missing_folders_give_no_report(tmp_path):
    (tmp_path / "reports").mkdir()
    assert _dq().latest(tmp_path / "reports", _now(), _empty(tmp_path)) == _load("golden/dq_empty.json")
    assert _dq().latest(tmp_path / "missing", _now(), _empty(tmp_path)) == _load("golden/dq_empty.json")


@pytest.mark.parametrize("case_id", ["wrong_format", "not_json", "negative_missing"])
def test_D03_an_invalid_report_is_left_out_silently(tmp_path, case_id):
    case = next(c for c in _cases()["report_cases"] if c["id"] == case_id)
    folder = _reports(tmp_path / "reports", ["ok"])
    (folder / "hdr_quality_zcase.json").write_bytes(_case_bytes(case))
    body = _dq().latest(folder, _now(), _empty(tmp_path))
    assert body == _load("golden/dq_ok.json"), case_id
    assert "hdr_quality_zcase" not in json.dumps(body)


def test_D04_a_forbidden_key_in_a_report_never_reaches_the_response(tmp_path):
    case = next(c for c in _cases()["report_cases"] if c["id"] == "forbidden_key")
    folder = tmp_path / "reports"
    folder.mkdir()
    (folder / "hdr_quality_ok.json").write_bytes(_case_bytes(case))
    body = _dq().latest(folder, _now(), _empty(tmp_path))
    assert not FORBIDDEN_KEYS & set(_keys(body))
    assert body == _load("golden/dq_ok.json")


def test_D05_one_dataset_per_build_hash_the_last_valid_file_by_name(tmp_path):
    folder = _reports(tmp_path / "reports", ["ok"])
    second = dict(_load(REPORTS["ok"]), dataset="Second build file")
    (folder / "hdr_quality_ok2.json").write_text(json.dumps(second), encoding="utf-8")
    body = _dq().latest(folder, _now(), _empty(tmp_path))
    assert [d["name"] for d in body["datasets"]] == ["Second build file"]
    assert body["summary"] == {"pass": 1, "warn": 0, "fail": 0}


def test_D06_as_of_is_null_when_no_selected_report_has_one(tmp_path):
    folder = _reports(tmp_path / "reports", ["warn"])
    body = _dq().latest(folder, _now(), _empty(tmp_path))
    assert body["status"] == "OK" and body["as_of"] is None


def test_D07_the_fallback_name_and_the_xss_literal(tmp_path):
    folder = _reports(tmp_path / "reports", ["warn", "block"])
    names = [d["name"] for d in _dq().latest(folder, _now(), _empty(tmp_path))["datasets"]]
    assert names == ["<svg onload=alert(1)>", "ALPACA SINGLE_VENUE:IEX 33333333"]


def test_D08_scanner_feed_freshness_comes_from_the_scanner_feed(tmp_path):
    folder = _reports(tmp_path / "reports", ["ok"])
    scans = _empty(tmp_path)
    (scans / "scan_2026-12-10.json").write_bytes((CON / "scans/scan_2026-12-10.json").read_bytes())
    assert _dq().latest(folder, _now(), scans)["scanner_feed"] == {"status": "OK", "age_minutes": 30}


# --- disclosure, purity and isolation --------------------------------------------------------

def test_D09_no_forbidden_key_no_withheld_field_and_no_path_in_any_golden_case(tmp_path):
    folder = _reports(tmp_path / "reports", ["ok", "warn", "block", "insufficient"])
    body = _dq().latest(folder, _now(), _empty(tmp_path))
    keys = set(_keys(body))
    assert not FORBIDDEN_KEYS & keys and not NOT_PASSED & keys
    text = json.dumps(body)
    assert str(tmp_path) not in text and "hdr_quality_" not in text
    assert "1111111111111111111111111111111111111111111111111111111111111111" not in text


def _snapshot(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


def test_D10_inputs_are_unchanged_and_the_result_is_stable(tmp_path):
    folder = _reports(tmp_path / "reports", ["ok", "warn", "block", "insufficient"])
    before = _snapshot(tmp_path)
    first = _dq().latest(folder, _now(), _empty(tmp_path))
    second = _dq().latest(folder, _now(), _empty(tmp_path))
    assert first == second
    assert _snapshot(tmp_path) == before


def test_D11_dq_dir_is_a_path_constant():
    assert isinstance(_dq().DQ_DIR, Path)


def _package_files():
    files = sorted((ROOT / "data_quality_feed").glob("*.py"))
    assert {f.name for f in files} >= {"__init__.py", "feed.py"}
    return files


def test_D12_imports_are_stdlib_and_scanner_feed_only():
    stdlib = set(sys.stdlib_module_names)
    for path in _package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                tops = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    continue
                tops = [(node.module or "").split(".")[0]]
            else:
                continue
            for top in tops:
                ok = top in {"data_quality_feed", "scanner_feed"} or (top in stdlib and top not in FORBIDDEN_TOP)
                assert ok, f"{path.name}: import {top}"


def test_D13_no_write_sql_or_dynamic_code():
    for path in _package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                assert node.attr not in WRITE_ATTRS, f"{path.name}: .{node.attr}"
            if isinstance(node, ast.Name):
                assert node.id not in {"eval", "exec", "__import__", "compile"}, f"{path.name}: {node.id}"
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                modes = [a for a in node.args[1:2]] + [k.value for k in node.keywords if k.arg == "mode"]
                for m in modes:
                    assert isinstance(m, ast.Constant) and set(str(m.value)) <= {"r", "b", "t"}, path.name
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "open":
                # BE-3: os.open is refused outright; any other .open (Path.open, io.open, codecs.open, ...) must
                # have a constant read-only mode. The mode is the 2nd positional argument for the module-level
                # functions io/codecs/builtins/gzip/bz2/lzma.open and the 1st for a method such as Path.open.
                owner = node.func.value.id if isinstance(node.func.value, ast.Name) else None
                assert owner != "os", f"{path.name}: os.open"
                positional = node.args[1:2] if owner in {"io", "codecs", "builtins", "gzip", "bz2", "lzma"} else node.args[:1]
                modes = list(positional) + [k.value for k in node.keywords if k.arg == "mode"]
                for m in modes:
                    assert isinstance(m, ast.Constant) and set(str(m.value)) <= {"r", "b", "t"}, f"{path.name}: .open mode"
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert "mode=ro" not in node.value and ".db" not in node.value, f"{path.name}: {node.value!r}"


# --- BE-2 (T2_AMEND6_NOTE, AUTH COORD_805): one malformed report never breaks the route ---------

@pytest.mark.parametrize("label, ratio", [
    ("ratio_missing", None),          # the key is removed
    ("ratio_huge_int", 10 ** 400),    # math.isfinite would raise OverflowError
    ("ratio_pct_infinite", 1.7e308),  # finite, but ratio * 100 is infinite
])
def test_D14_a_report_without_a_finite_coverage_pct_is_left_out_silently(tmp_path, label, ratio):
    folder = _reports(tmp_path / "reports", ["ok"])
    bad = copy.deepcopy(_load(REPORTS["ok"]))
    if label == "ratio_missing":
        del bad["coverage"]["ratio"]
    else:
        bad["coverage"]["ratio"] = ratio
    (folder / "hdr_quality_zcase.json").write_text(json.dumps(bad), encoding="utf-8")
    body = _dq().latest(folder, _now(), _empty(tmp_path))
    assert body == _load("golden/dq_ok.json"), label   # the valid report is still shown, unchanged


def test_D15_an_as_of_that_cannot_be_converted_to_utc_counts_as_absent(tmp_path):
    folder = _reports(tmp_path / "reports", ["ok"])
    edge = dict(_load(REPORTS["ok"]), build_hash="5" * 64, dataset="Edge as_of build", as_of="9999-12-31T23:00:00-05:00")
    (folder / "hdr_quality_zedge.json").write_text(json.dumps(edge), encoding="utf-8")
    body = _dq().latest(folder, _now(), _empty(tmp_path))
    ok = _load("golden/dq_ok.json")
    assert body["as_of"] == ok["as_of"]                # the edge report's as_of is absent; the valid report's is used
    assert sorted(d["name"] for d in body["datasets"]) == sorted([ok["datasets"][0]["name"], "Edge as_of build"])
