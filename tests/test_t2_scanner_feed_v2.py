"""Train 2 (COORD_784/1, T2-BE-TEST2): Market Scanner V2 feed and the backlog rules T2-BL-1 to T2-BL-3.

Contract: T2_API_CONTRACT.md r1 (3c18fffd...) sections 1, 2.1 to 2.3 and 3.2; fixtures through the byte
copies in tests/fixtures/t2/contract, each checked against T2_FIXTURES.sha256 (04cf32ed...) before use (AC-1).

Interface fixed by these tests (test first; the build supplies it):
- ``scanner_feed.feed.latest(folder, now)`` stays the V1 function: V1 keys only, so Train 1's tests keep
  passing unchanged. It applies the skip order of contract 2.2, including T2-BL-1 to T2-BL-3.
- ``scanner_feed.feed.latest_v2(folder, now)`` is the V2 ``/latest`` body: the V1 body plus ``automation``,
  ``horizons[h].ineligible`` and per candidate ``state`` and ``reasons`` (contract 2.1, 2.3).
- Every scanner_feed module stays under Train 1's isolation tests (tests/test_t1_scanner_feed.py:318-374):
  standard library only, no importlib, shutil or tempfile, and no attribute named in its WRITE_ATTRS,
  ``replace`` included (so no ``str.replace`` either).

Goldens are compared as parsed JSON (contract 1.2). Derived inputs are built only under pytest's
tmp_path from the fixtures by the operation cases.json names (contract 3.2).

Safety (AC-7): no process launch, no browser, no network, no port, no real data; files are written only
under tmp_path; the fixture folders are only read.
"""
from __future__ import annotations

import copy
import hashlib
import importlib
import json
from datetime import datetime
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
CON = TESTS / "fixtures" / "t2" / "contract"
T1 = TESTS / "fixtures" / "t1"
V2_TOP = {"automation"}
V2_HORIZON = {"ineligible"}
V2_CANDIDATE = {"state", "reasons"}
AUTOMATION_KEYS = {"enabled", "last_run_at", "next_run_at", "last_run_status"}

# T2_FIXTURES.sha256 (04cf32ed...), the entries this file reads.
PINS = {
    "cases.json": "0115a8b855b801289e79fa9fe5143b8f9bf6438219879fdd473a91efc6de642a",
    "golden/feed_v2_legacy_v1.json": "7975dd4fee1389fe869419fffe0625d7c7f0b584fd68c6e6522cccd307741b80",
    "golden/feed_v2_ok.json": "c46793543ffad0c1d8a6addc9cae9510b5af42d03675b4f2309b6ae49cbf7fe2",
    "scans/automation_status.json": "6dcec92b71f64c4f6faed7c9d1db9fde8903be1fb3eb121133766fa6c284925f",
    "scans/scan_2026-12-08.json": "1e96179cc5711c3675bb63ecaad7ed014fea5b9a5048cffe4be078e4699a0269",
    "scans/scan_2026-12-09.json": "b3b95cff39c60e5ce5909e9bed1ba57de0fe9cb515da63beab345ef884b1953a",
    "scans/scan_2026-12-10.json": "a13931d25d78d7fc223dfd49ae051a9d3448351aea6ba1bd6d52d0adb4aa0119",
}
# Train 1's T1_FIXTURES.sha256 entries used for the V1 oracle (as tests/test_t1_scanner_feed.py pins them).
T1_PINS = {
    "ok/scan_2026-12-07.json": "c5b0630c5f7d8bc8e5f825d63eef33eb47a3980268e0dfe5fdf3465c97c6e2c6",
    "ok/scan_2026-12-08.json": "b495c0c16179bad3a427659d98f009429b8b97cf4565d83572c1f61c5ef2a6c4",
    "ok/scan_broken.json": "2377b7064997176b8da770962f9e739a50ffaf5c2d040d95d59c5dc005e3e68c",
    "golden/feed_ok.json": "7975dd4fee1389fe869419fffe0625d7c7f0b584fd68c6e6522cccd307741b80",
}
NOW_F1 = datetime.fromisoformat("2026-12-08T16:30:00+00:00")  # Train 1's F1 time (test_t1_scanner_feed.py:31)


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


def _feed():
    return importlib.import_module("scanner_feed.feed")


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


def _all_scans(folder: Path) -> Path:
    return _copy_in(folder, ["scans/scan_2026-12-08.json", "scans/scan_2026-12-09.json",
                             "scans/scan_2026-12-10.json", "scans/automation_status.json"])


def _at(doc, path):
    for key in path:
        doc = doc[key]
    return doc


def _apply(doc, case):
    doc = copy.deepcopy(doc)
    op = case["op"]
    if op == "append_copy":
        _at(doc, case["path"]).append(copy.deepcopy(_at(doc, case["from"])))
    elif op == "append_value":
        _at(doc, case["path"]).append(case["value"])
    elif op == "set":
        _at(doc, case["path"][:-1])[case["path"][-1]] = case["value"]
    else:
        raise AssertionError(f"not a document operation: {op}")
    return doc


def _case_bytes(case) -> bytes:
    base = (CON / case["base"]).read_bytes()
    op = case["op"]
    if op == "prefix_bytes_hex":
        return bytes.fromhex(case["value"]) + base
    if op == "reencode":
        return base.decode("utf-8").encode(case["value"])
    if op == "replace_bytes_hex":
        return bytes.fromhex(case["value"])
    return json.dumps(_apply(json.loads(base), case)).encode("utf-8")


def _strip_v2(body: dict) -> dict:
    out = {k: v for k, v in body.items() if k not in V2_TOP}
    horizons = {}
    for h, entry in body["horizons"].items():
        e = {k: v for k, v in entry.items() if k not in V2_HORIZON}
        e["candidates"] = [{k: v for k, v in c.items() if k not in V2_CANDIDATE} for c in entry["candidates"]]
        horizons[h] = e
    out["horizons"] = horizons
    return out


# --- goldens ------------------------------------------------------------------------------

def test_V2A01_latest_v2_equals_the_contract_golden(tmp_path):
    folder = _all_scans(tmp_path / "scans")
    assert _feed().latest_v2(folder, _now()) == _load("golden/feed_v2_ok.json")


def test_V2A02_v1_oracle_train1_inputs_minus_the_v2_keys_equal_the_train1_golden():
    body = _feed().latest_v2(T1 / "ok", NOW_F1)
    assert body["automation"] is None  # Train 1's folder holds no automation_status.json
    assert _strip_v2(body) == _load("golden/feed_v2_legacy_v1.json")


def test_V2A03_latest_stays_the_v1_body_on_the_v2_folder(tmp_path):
    folder = _all_scans(tmp_path / "scans")
    feed = _feed()
    assert feed.latest(folder, _now()) == _strip_v2(_load("golden/feed_v2_ok.json"))
    assert feed.latest(T1 / "ok", NOW_F1) == _load("golden/feed_v2_legacy_v1.json")


def test_V2A04_v2_keys_are_exactly_the_declared_ones(tmp_path):
    body = _feed().latest_v2(_all_scans(tmp_path / "scans"), _now())
    v1 = _feed().latest(tmp_path / "scans", _now())
    assert set(body) - set(v1) == V2_TOP
    for h in ("INTRADAY", "SWING"):
        assert set(body["horizons"][h]) - set(v1["horizons"][h]) == V2_HORIZON
        for cand, old in zip(body["horizons"][h]["candidates"], v1["horizons"][h]["candidates"]):
            assert set(cand) - set(old) == V2_CANDIDATE
    assert set(body["automation"]) == AUTOMATION_KEYS


def test_V2A05_ineligible_list_sorted_by_symbol_and_count_equals_length(tmp_path):
    body = _feed().latest_v2(_all_scans(tmp_path / "scans"), _now())
    for h in ("INTRADAY", "SWING"):
        entry = body["horizons"][h]
        symbols = [i["symbol"] for i in entry["ineligible"]]
        assert symbols == sorted(symbols)
        assert entry["ineligible_count"] == len(entry["ineligible"])
        assert all(set(i) == {"symbol", "reasons"} for i in entry["ineligible"])


def test_V2A06_xss_literals_pass_through_unchanged_as_data(tmp_path):
    body = _feed().latest_v2(_all_scans(tmp_path / "scans"), _now())
    xss = body["horizons"]["INTRADAY"]["ineligible"][0]
    assert xss == {"symbol": "<img src=x onerror=alert(1)>", "reasons": ["<script>alert(1)</script>"]}
    assert "&lt;" not in json.dumps(body)


def test_V2A07_no_scan_gives_empty_ineligible_and_null_automation(tmp_path):
    body = _feed().latest_v2(tmp_path / "missing", _now())
    assert body["status"] == "NO_SCAN" and body["automation"] is None
    for h in ("INTRADAY", "SWING"):
        assert body["horizons"][h] == {"candidates": [], "ineligible_count": 0, "ineligible": []}


def test_V2A08_no_path_in_the_body(tmp_path):
    folder = _all_scans(tmp_path / "scans")
    text = json.dumps(_feed().latest_v2(folder, _now()))
    assert str(tmp_path) not in text and str(folder) not in text


# --- automation (contract 2.3) --------------------------------------------------------------

def test_V2B01_automation_stale_after_twice_the_interval(tmp_path):
    folder = _all_scans(tmp_path / "scans")
    body = _feed().latest_v2(folder, _now("now_automation_stale"))
    want = dict(_load("golden/feed_v2_ok.json")["automation"], enabled=False)
    assert body["automation"] == want
    assert body["status"] == "STALE"


def test_V2B02_automation_absent_gives_null(tmp_path):
    folder = _copy_in(tmp_path / "scans", ["scans/scan_2026-12-10.json"])
    assert _feed().latest_v2(folder, _now())["automation"] is None


@pytest.mark.parametrize("label, change", [
    ("not_json", b"{"),
    ("wrong_format", {"format": "t2_scan_automation_status_v0"}),
    ("interval_zero", {"interval_minutes": 0}),
    ("interval_negative", {"interval_minutes": -5}),
    ("interval_text", {"interval_minutes": "1440"}),
    ("interval_bool", {"interval_minutes": True}),
    ("interval_float", {"interval_minutes": 1440.0}),
    ("naive_time", {"last_run_at": "2026-12-10T21:30:05"}),
    ("not_a_time", {"last_run_at": "yesterday"}),
    ("interval_overflow", {"interval_minutes": 10 ** 13}),                  # BE-3 (T2_AMEND6_NOTE, AUTH COORD_805)
    ("last_run_near_9999", {"last_run_at": "9999-12-31T23:00:00+00:00"}),  # BE-3: next_run_at would overflow
])
def test_V2B03_a_bad_automation_file_gives_null_never_an_error(tmp_path, label, change):
    folder = _copy_in(tmp_path / "scans", ["scans/scan_2026-12-10.json"])
    if isinstance(change, bytes):
        (folder / "automation_status.json").write_bytes(change)
    else:
        status = dict(_load("scans/automation_status.json"), **change)
        (folder / "automation_status.json").write_text(json.dumps(status), encoding="utf-8")
    body = _feed().latest_v2(folder, _now())
    assert body["automation"] is None, label
    assert body["status"] == "OK", label


def test_V2B04_the_status_file_is_never_read_as_a_scan(tmp_path):
    folder = _all_scans(tmp_path / "scans")
    assert _feed().latest_v2(folder, _now())["skipped"] == []


# --- backlog and skip order (contract 2.2, 3.2) ---------------------------------------------

@pytest.mark.parametrize("case_id", ["dup_results", "dup_sequence", "rank_str", "rank_bool", "rank_float", "utf16le"])
def test_V2C01_backlog_cases_skip_with_the_contract_code(tmp_path, case_id):
    case = next(c for c in _cases()["scan_cases"] if c["id"] == case_id)
    folder = tmp_path / "scans"
    folder.mkdir()
    name = Path(case["base"]).name
    (folder / name).write_bytes(_case_bytes(case))
    for fn in (_feed().latest, _feed().latest_v2):
        out = fn(folder, _now())
        assert out["status"] == "NO_SCAN", case_id
        assert out["skipped"] == [{"file": name, "code": case["expect_skipped_code"]}], case_id


def test_V2C02_a_leading_utf8_bom_is_accepted(tmp_path):
    case = next(c for c in _cases()["scan_cases"] if c["id"] == "bom")
    folder = _copy_in(tmp_path / "scans", ["scans/automation_status.json"])
    (folder / Path(case["base"]).name).write_bytes(_case_bytes(case))
    assert (folder / Path(case["base"]).name).read_bytes()[:3] == b"\xef\xbb\xbf"
    assert _feed().latest_v2(folder, _now()) == _load(case["expect_golden"])


def test_V2C03_skip_order_not_a_scan_before_duplicate_before_future(tmp_path):
    cases = {c["id"]: c for c in _cases()["scan_cases"]}
    base = _load("scans/scan_2026-12-10.json")
    folder = tmp_path / "scans"
    folder.mkdir()
    both = _apply(_apply(base, cases["dup_results"]), cases["rank_str"])        # duplicate and a text rank
    (folder / "scan_a.json").write_text(json.dumps(both), encoding="utf-8")
    future_dup = _apply(base, cases["dup_results"])
    future_dup["as_of"] = "2026-12-11T21:30:00+00:00"                            # duplicate and in the future
    (folder / "scan_b.json").write_text(json.dumps(future_dup), encoding="utf-8")
    out = _feed().latest(folder, _now())
    assert out["skipped"] == [{"file": "scan_a.json", "code": "NOT_A_SCAN"},
                              {"file": "scan_b.json", "code": "DUPLICATE_SYMBOL"}]


def test_V2C04_an_int_or_null_rank_is_still_accepted(tmp_path):
    folder = _copy_in(tmp_path / "scans", ["scans/scan_2026-12-10.json"])
    out = _feed().latest(folder, _now())
    assert out["status"] == "OK" and out["skipped"] == []
    ranks = [c["rank"] for h in ("INTRADAY", "SWING") for c in out["horizons"][h]["candidates"]]
    assert ranks and all(type(r) is int for r in ranks)


# --- purity ---------------------------------------------------------------------------------

def _snapshot(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_V2D01_latest_v2_is_pure_and_writes_nothing(tmp_path):
    folder = _all_scans(tmp_path / "scans")
    before = _snapshot(tmp_path)
    first = _feed().latest_v2(folder, _now())
    second = _feed().latest_v2(folder, _now())
    assert first == second
    assert _snapshot(tmp_path) == before


def test_V2D02_contract_fixture_folder_unchanged_by_reads():
    before = _snapshot(CON)
    _feed().latest_v2(CON / "scans", _now())
    assert _snapshot(CON) == before
