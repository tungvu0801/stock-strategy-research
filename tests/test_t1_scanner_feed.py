"""Train 1 (COORD_715): Market Scanner V1 feed, scanner_feed.feed.latest(folder, now).

Contract: TRAIN1_API_CONTRACT.md r1, sections 2, 3, 6 and 7 (AC-1, AC-2).

- Golden tests F1-F4 compare parsed JSON (json.loads(golden) == result) with the
  pinned golden files, read through the byte copies in tests/fixtures/t1.
- Extra cases (NOT_A_SCAN, INVALID_JSON, FUTURE_AS_OF, ordering, ties, the STALE
  boundary) are built only in pytest's tmp_path from the pinned fixture documents.
- Isolation (section 2) is checked by AST over scanner_feed/*.py: standard library
  only, no market_scan / market_intel / config import, no network, SQL, thread,
  process or file-write facility.

Safety (AC-7): no process launch, no browser, no network, no port; files are written
only under tmp_path; the fixture folder is only read.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import importlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures" / "t1"
NOW_F1 = datetime(2026, 12, 8, 16, 30, tzinfo=timezone.utc)
NOW_F2 = datetime(2026, 12, 10, 16, 30, tzinfo=timezone.utc)
DISCLAIMER = ("Research candidates only: not buy or sell recommendations, "
              "not strategy signals and not orders.")
OUTPUT_KEYS = {"contract", "status", "scan", "age_minutes", "horizons", "skipped",
               "disclaimer", "observational"}
SCAN_KEYS = {"version", "as_of", "feed", "session", "session_date", "run_status",
             "run_codes", "scan_sha256", "file"}
CANDIDATE_KEYS = {"symbol", "sector", "roles", "rank", "price", "gap_pct", "day_change",
                  "relative_volume_tod", "dollar_volume_20d", "halt", "catalyst",
                  "earnings_proximity"}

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


def _feed():
    return importlib.import_module("scanner_feed.feed")


def _golden(name: str):
    return json.loads((FIX / "golden" / name).read_bytes())


def _doc(rel: str) -> dict:
    return json.loads((FIX / rel).read_bytes())


def _put(folder: Path, name: str, doc) -> None:
    text = doc if isinstance(doc, str) else json.dumps(doc)
    (folder / name).write_text(text, encoding="utf-8")


def _as_of(doc: dict) -> datetime:
    return datetime.fromisoformat(doc["as_of"])


def _only_skip(result: dict, name: str, code: str) -> None:
    assert result["status"] == "NO_SCAN"
    assert result["scan"] is None
    assert result["skipped"] == [{"file": name, "code": code}]


# --- golden scenarios (contract section 7) -------------------------------------------

def test_f1_ok_golden():
    assert _feed().latest(FIX / "ok", NOW_F1) == _golden("feed_ok.json")


def test_f2_stale_golden():
    assert _feed().latest(FIX / "ok", NOW_F2) == _golden("feed_stale.json")


def test_f3_noscan_golden_empty_folder(tmp_path):
    assert _feed().latest(tmp_path, NOW_F1) == _golden("feed_noscan.json")


def test_f3_noscan_missing_folder(tmp_path):
    assert _feed().latest(tmp_path / "missing", NOW_F1) == _golden("feed_noscan.json")


def test_f4_not_completed_golden():
    assert _feed().latest(FIX / "blocked", NOW_F1) == _golden("feed_notcompleted.json")


# --- output shape (section 3) ---------------------------------------------------------

def test_output_keys_scan_keys_and_candidate_fields_exact():
    out = _feed().latest(FIX / "ok", NOW_F1)
    assert set(out) == OUTPUT_KEYS
    assert out["contract"] == "t1_scanner_feed_v1"
    assert out["observational"] is True
    assert set(out["scan"]) == SCAN_KEYS
    assert out["scan"]["file"] == "scan_2026-12-08.json"
    assert set(out["horizons"]) == {"INTRADAY", "SWING"}
    seen = 0
    for h in ("INTRADAY", "SWING"):
        assert set(out["horizons"][h]) == {"candidates", "ineligible_count"}
        for cand in out["horizons"][h]["candidates"]:
            assert set(cand) == CANDIDATE_KEYS
            seen += 1
    assert seen > 0


def test_noscan_uses_fixed_disclaimer(tmp_path):
    out = _feed().latest(tmp_path, NOW_F1)
    assert out["disclaimer"] == DISCLAIMER
    assert out["age_minutes"] is None and out["scan"] is None


def test_scan_file_is_name_only_never_a_path(tmp_path):
    _put(tmp_path, "scan_x.json", _doc("ok/scan_2026-12-08.json"))
    out = _feed().latest(tmp_path, NOW_F1)
    assert out["scan"]["file"] == "scan_x.json"
    assert str(tmp_path) not in json.dumps(out)


# --- invalid documents (section 3, codes) ---------------------------------------------

def test_invalid_json_non_finite_number(tmp_path):
    _put(tmp_path, "scan_nan.json", '{"scan": "market_scan_v1", "x": NaN}')
    _only_skip(_feed().latest(tmp_path, NOW_F1), "scan_nan.json", "INVALID_JSON")


def test_invalid_json_unparsable(tmp_path):
    _put(tmp_path, "scan_bad.json", '{"scan": ')
    _only_skip(_feed().latest(tmp_path, NOW_F1), "scan_bad.json", "INVALID_JSON")


def _mutated(fn) -> dict:
    doc = _doc("ok/scan_2026-12-08.json")
    fn(doc)
    return doc


def _drop_from_sequence(doc: dict) -> None:
    target = doc["results"][0]["symbol"]
    seq = doc["sequence"]["INTRADAY"]
    kept = [x for x in seq if x != target and not (isinstance(x, dict) and x.get("symbol") == target)]
    assert len(kept) == len(seq) - 1  # precondition: the symbol was in the sequence
    doc["sequence"]["INTRADAY"] = kept


NOT_A_SCAN_CASES = {
    "wrong_scan_name": lambda d: d.__setitem__("scan", "market_scan_v2"),
    "sha_uppercase": lambda d: d.__setitem__("scan_sha256", "A" * 64),
    "sha_short": lambda d: d.__setitem__("scan_sha256", "ab" * 31),
    "results_not_list": lambda d: d.__setitem__("results", {}),
    "missing_disclaimer": lambda d: d.pop("disclaimer"),
    "missing_run_status": lambda d: d["run"].pop("status"),
    "as_of_without_offset": lambda d: d.__setitem__("as_of", d["as_of"][:19]),
    "missing_feature": lambda d: d["results"][0]["features"].pop("gap_pct"),
    "feature_without_usable": lambda d: d["results"][0]["features"]["price_swing"].pop("usable"),
    "missing_flag": lambda d: d["results"][0]["flags"].pop("catalyst"),
    "missing_horizon_rank": lambda d: d["results"][0]["horizons"]["SWING"].pop("rank"),
    "symbol_missing_from_sequence": _drop_from_sequence,
}


def test_not_a_scan_cases(tmp_path):
    feed = _feed()
    for label, fn in NOT_A_SCAN_CASES.items():
        folder = tmp_path / label
        folder.mkdir()
        _put(folder, "scan_case.json", _mutated(fn))
        out = feed.latest(folder, NOW_F1)
        assert out["skipped"] == [{"file": "scan_case.json", "code": "NOT_A_SCAN"}], label
        assert out["status"] == "NO_SCAN", label


def test_future_as_of(tmp_path):
    doc = _doc("ok/scan_2026-12-08.json")
    _put(tmp_path, "scan_future.json", doc)
    now = _as_of(doc) - timedelta(minutes=1)
    _only_skip(_feed().latest(tmp_path, now), "scan_future.json", "FUTURE_AS_OF")


def test_as_of_equal_to_now_is_valid(tmp_path):
    doc = _doc("ok/scan_2026-12-08.json")
    _put(tmp_path, "scan_now.json", doc)
    out = _feed().latest(tmp_path, _as_of(doc))
    assert out["skipped"] == [] and out["age_minutes"] == 0 and out["status"] == "OK"


def test_skipped_sorted_by_file_name(tmp_path):
    _put(tmp_path, "scan_b.json", '{"x": ')
    _put(tmp_path, "scan_a.json", {"scan": "nope"})
    out = _feed().latest(tmp_path, NOW_F1)
    assert out["skipped"] == [{"file": "scan_a.json", "code": "NOT_A_SCAN"},
                              {"file": "scan_b.json", "code": "INVALID_JSON"}]


# --- selection, status and age ---------------------------------------------------------

def test_latest_is_greatest_as_of_not_file_name(tmp_path):
    _put(tmp_path, "scan_a.json", _doc("ok/scan_2026-12-08.json"))
    _put(tmp_path, "scan_z.json", _doc("ok/scan_2026-12-07.json"))
    assert _feed().latest(tmp_path, NOW_F1)["scan"]["file"] == "scan_a.json"


def test_tie_goes_to_greatest_file_name(tmp_path):
    doc = _doc("ok/scan_2026-12-08.json")
    _put(tmp_path, "scan_a.json", doc)
    _put(tmp_path, "scan_b.json", doc)
    assert _feed().latest(tmp_path, NOW_F1)["scan"]["file"] == "scan_b.json"


def test_only_scan_json_files_non_recursive(tmp_path):
    doc = _doc("ok/scan_2026-12-08.json")
    (tmp_path / "sub").mkdir()
    _put(tmp_path / "sub", "scan_deep.json", doc)
    _put(tmp_path, "other.json", doc)
    _put(tmp_path, "scan_x.txt", doc)
    out = _feed().latest(tmp_path, NOW_F1)
    assert out["status"] == "NO_SCAN" and out["skipped"] == []


def test_stale_boundary_1440_ok_1441_stale(tmp_path):
    doc = _doc("ok/scan_2026-12-08.json")
    _put(tmp_path, "scan_x.json", doc)
    feed = _feed()
    at = feed.latest(tmp_path, _as_of(doc) + timedelta(minutes=1440))
    assert (at["status"], at["age_minutes"]) == ("OK", 1440)
    past = feed.latest(tmp_path, _as_of(doc) + timedelta(minutes=1441))
    assert (past["status"], past["age_minutes"]) == ("STALE", 1441)


def test_age_minutes_is_floored(tmp_path):
    doc = _doc("ok/scan_2026-12-08.json")
    _put(tmp_path, "scan_x.json", doc)
    out = _feed().latest(tmp_path, _as_of(doc) + timedelta(minutes=5, seconds=59))
    assert out["age_minutes"] == 5


def test_not_completed_wins_over_stale():
    out = _feed().latest(FIX / "blocked", NOW_F2)
    assert out["status"] == "NOT_COMPLETED"


def test_candidates_follow_sequence_order(tmp_path):
    doc = _doc("ok/scan_2026-12-08.json")
    seq = list(reversed(doc["sequence"]["INTRADAY"]))
    doc["sequence"]["INTRADAY"] = seq
    _put(tmp_path, "scan_x.json", doc)
    got = [c["symbol"] for c in _feed().latest(tmp_path, NOW_F1)["horizons"]["INTRADAY"]["candidates"]]
    want = [x if isinstance(x, str) else x["symbol"] for x in seq]
    assert got == [s for s in want if s in got]
    assert len(got) >= 2  # the F1 document has two INTRADAY candidates


def test_unusable_feature_gives_null(tmp_path):
    doc = _doc("ok/scan_2026-12-08.json")
    for r in doc["results"]:
        r["features"]["gap_pct"]["usable"] = False
        r["features"]["price_intraday"]["usable"] = False
    _put(tmp_path, "scan_x.json", doc)
    cands = _feed().latest(tmp_path, NOW_F1)["horizons"]["INTRADAY"]["candidates"]
    assert cands and all(c["gap_pct"] is None and c["price"] is None for c in cands)


# --- purity --------------------------------------------------------------------------

def _snapshot(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_deterministic_and_writes_nothing(tmp_path):
    for rel in ("ok/scan_2026-12-07.json", "ok/scan_2026-12-08.json", "ok/scan_broken.json"):
        (tmp_path / Path(rel).name).write_bytes((FIX / rel).read_bytes())
    before = _snapshot(tmp_path)
    feed = _feed()
    first = feed.latest(tmp_path, NOW_F1)
    second = feed.latest(tmp_path, NOW_F1)
    assert first == second == _golden("feed_ok.json")
    assert _snapshot(tmp_path) == before


def test_fixture_folder_unchanged_by_reads():
    before = _snapshot(FIX)
    _feed().latest(FIX / "ok", NOW_F1)
    _feed().latest(FIX / "blocked", NOW_F1)
    assert _snapshot(FIX) == before


def test_scan_dir_constant():
    assert _feed().SCAN_DIR == ROOT / "data" / "market_scans"


# --- isolation, by AST (contract section 2) --------------------------------------------

FORBIDDEN_TOP = {
    "market_scan", "market_intel", "config", "api", "scanner", "broker", "execution", "paper",
    "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "telnetlib", "xmlrpc", "requests",
    "sqlite3", "dbm", "shelve", "threading", "_thread", "multiprocessing", "concurrent",
    "asyncio", "subprocess", "sched", "shutil", "tempfile",
    "importlib", "pkgutil", "runpy",  # dynamic import facilities (BE-3)
}
WRITE_ATTRS = {"write_text", "write_bytes", "mkdir", "makedirs", "touch", "unlink", "remove",
               "rename", "replace", "rmdir", "rmtree", "symlink_to", "chmod"}


def _package_files():
    files = sorted((ROOT / "scanner_feed").glob("*.py"))
    assert {f.name for f in files} >= {"__init__.py", "feed.py", "watchlist_dynamic.py"}
    return files


def test_scanner_feed_imports_stdlib_only():
    stdlib = set(sys.stdlib_module_names)
    for path in _package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                tops = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # relative import inside scanner_feed
                    continue
                tops = [(node.module or "").split(".")[0]]
            else:
                continue
            for top in tops:
                ok = top == "scanner_feed" or (top in stdlib and top not in FORBIDDEN_TOP)
                assert ok, f"{path.name}: import {top}"


def test_scanner_feed_has_no_write_sql_or_dynamic_code():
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


def test_scanner_feed_names_no_forbidden_module_in_strings():
    """A string naming a forbidden module (e.g. for a dynamic import) is rejected (BE-3)."""
    for path in _package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                head = node.value.strip().split(".")[0]
                assert head not in {"market_scan", "market_intel", "config"}, f"{path.name}: {node.value!r}"


def _is_market_scan(name: str) -> bool:
    return name == "market_scan" or name.startswith("market_scan.")


def test_scanner_feed_does_not_load_market_scan(monkeypatch):
    """Independent of earlier tests: market_scan and scanner_feed are removed from
    sys.modules for this test (monkeypatch restores them), the package is imported
    afresh and exercised, and market_scan must not have been loaded (BE-3)."""
    for name in list(sys.modules):
        if _is_market_scan(name) or name == "scanner_feed" or name.startswith("scanner_feed."):
            monkeypatch.delitem(sys.modules, name)
    feed = importlib.import_module("scanner_feed.feed")
    wl = importlib.import_module("scanner_feed.watchlist_dynamic")
    importlib.import_module("scanner_feed")
    wl.build(["AAA"], feed.latest(FIX / "ok", NOW_F1))
    feed.latest(FIX / "blocked", NOW_F1)
    assert not [n for n in sys.modules if _is_market_scan(n)]


def test_input_documents_not_mutated(tmp_path):
    doc = _doc("ok/scan_2026-12-08.json")
    keep = copy.deepcopy(doc)
    _put(tmp_path, "scan_x.json", doc)
    _feed().latest(tmp_path, NOW_F1)
    assert doc == keep
