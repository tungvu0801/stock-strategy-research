"""Train 1 (COORD_715): Dynamic Watchlist, scanner_feed.watchlist_dynamic.build(manual, feed).

Contract: TRAIN1_API_CONTRACT.md r1, sections 3, 4 and 7 (AC-1, AC-2, AC-9).

- Golden tests compare parsed JSON with the pinned golden files (byte copies in
  tests/fixtures/t1): F1 and F2 from the golden feeds, and the same chained through
  scanner_feed.feed.latest on the fixture folder.
- build() is pure: inputs are not mutated, nothing is persisted, and only an OK feed
  contributes scanner symbols.

Safety (AC-7): no process, browser, network, port or file write; fixtures are only read.
"""
from __future__ import annotations

import copy
import hashlib
import importlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

FIX = Path(__file__).resolve().parent / "fixtures" / "t1"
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
MANUAL = ["ZZZ", "aaa"]
NOW_F1 = datetime(2026, 12, 8, 16, 30, tzinfo=timezone.utc)
NOW_F2 = datetime(2026, 12, 10, 16, 30, tzinfo=timezone.utc)
OUTPUT_KEYS = {"contract", "status", "as_of", "entries", "disclaimer", "observational"}
ENTRY_KEYS = {"symbol", "sources", "horizons", "intraday_rank"}


def _wl():
    return importlib.import_module("scanner_feed.watchlist_dynamic")


def _golden(name: str):
    return json.loads((FIX / "golden" / name).read_bytes())


def _symbols(out: dict) -> list:
    return [e["symbol"] for e in out["entries"]]


# --- golden scenarios ------------------------------------------------------------------

def test_f1_ok_golden_from_golden_feed():
    assert _wl().build(list(MANUAL), _golden("feed_ok.json")) == _golden("watchlist_ok.json")


def test_f2_stale_golden_from_golden_feed():
    assert _wl().build(list(MANUAL), _golden("feed_stale.json")) == _golden("watchlist_stale.json")


def test_f1_and_f2_chained_through_latest():
    feed = importlib.import_module("scanner_feed.feed")
    wl = _wl()
    assert wl.build(list(MANUAL), feed.latest(FIX / "ok", NOW_F1)) == _golden("watchlist_ok.json")
    assert wl.build(list(MANUAL), feed.latest(FIX / "ok", NOW_F2)) == _golden("watchlist_stale.json")


# --- shape -----------------------------------------------------------------------------

def test_output_and_entry_keys_exact():
    feed = _golden("feed_ok.json")
    out = _wl().build(list(MANUAL), feed)
    assert set(out) == OUTPUT_KEYS
    assert out["contract"] == "t1_dynamic_watchlist_v1"
    assert out["observational"] is True
    assert out["status"] == feed["status"] == "OK"
    assert out["as_of"] == feed["scan"]["as_of"]
    assert out["disclaimer"] == feed["disclaimer"]
    assert out["entries"]
    for e in out["entries"]:
        assert set(e) == ENTRY_KEYS
        assert e["sources"] in (["MANUAL"], ["SCANNER"], ["MANUAL", "SCANNER"])
        assert e["horizons"] in ([], ["INTRADAY"], ["SWING"], ["INTRADAY", "SWING"])


def test_noscan_as_of_is_null_and_entries_manual_only():
    feed = _golden("feed_noscan.json")
    out = _wl().build(list(MANUAL), feed)
    assert out["status"] == "NO_SCAN" and out["as_of"] is None
    assert out["disclaimer"] == feed["disclaimer"]
    assert _symbols(out) == ["AAA", "ZZZ"]
    for e in out["entries"]:
        assert e["sources"] == ["MANUAL"] and e["horizons"] == [] and e["intraday_rank"] is None


# --- manual normalisation ----------------------------------------------------------------

def test_manual_stripped_uppercased_deduplicated_empty_dropped():
    manual = [" aaa ", "AAA", "", "   ", "zzz", "Zzz", "mmm"]
    out = _wl().build(manual, _golden("feed_noscan.json"))
    assert _symbols(out) == ["AAA", "MMM", "ZZZ"]


def test_empty_manual_and_no_scan_gives_no_entries():
    out = _wl().build([], _golden("feed_noscan.json"))
    assert out["entries"] == []


# --- only an OK feed contributes --------------------------------------------------------

def test_stale_not_completed_and_noscan_contribute_nothing():
    wl = _wl()
    for name in ("feed_stale.json", "feed_notcompleted.json", "feed_noscan.json"):
        feed = _golden(name)
        out = wl.build(list(MANUAL), feed)
        assert out["status"] == feed["status"], name
        assert _symbols(out) == ["AAA", "ZZZ"], name
        assert all(e["sources"] == ["MANUAL"] for e in out["entries"]), name


def test_stale_feed_with_candidates_still_contributes_nothing():
    feed = _golden("feed_ok.json")
    feed["status"] = "STALE"
    out = _wl().build([], feed)
    assert out["entries"] == []


# --- union, sources, horizons and order --------------------------------------------------

def _synthetic_feed() -> dict:
    """The F1 golden feed with candidates renamed and re-ranked (shape unchanged)."""
    feed = _golden("feed_ok.json")
    intraday = feed["horizons"]["INTRADAY"]["candidates"]
    swing = feed["horizons"]["SWING"]["candidates"]
    assert len(intraday) >= 2 and len(swing) >= 2  # precondition from the pinned golden
    a, b = copy.deepcopy(intraday[0]), copy.deepcopy(intraday[1])
    a.update(symbol="QQQ", rank=2)
    b.update(symbol="MMM", rank=1)
    s1, s2 = copy.deepcopy(swing[0]), copy.deepcopy(swing[1])
    s1.update(symbol="BBB")
    s2.update(symbol="QQQ")
    feed["horizons"]["INTRADAY"]["candidates"] = [b, a]
    feed["horizons"]["SWING"]["candidates"] = [s1, s2]
    return feed


def test_union_sources_horizons_and_order():
    out = _wl().build(["aaa", "mmm"], _synthetic_feed())
    assert out["entries"] == [
        {"symbol": "MMM", "sources": ["MANUAL", "SCANNER"], "horizons": ["INTRADAY"], "intraday_rank": 1},
        {"symbol": "QQQ", "sources": ["SCANNER"], "horizons": ["INTRADAY", "SWING"], "intraday_rank": 2},
        {"symbol": "AAA", "sources": ["MANUAL"], "horizons": [], "intraday_rank": None},
        {"symbol": "BBB", "sources": ["SCANNER"], "horizons": ["SWING"], "intraday_rank": None},
    ]


def test_ranked_entries_first_ascending_then_by_symbol():
    out = _wl().build(list(MANUAL), _golden("feed_ok.json"))
    ranks = [e["intraday_rank"] for e in out["entries"]]
    n = sum(r is not None for r in ranks)
    assert ranks[:n] == sorted(ranks[:n])
    assert all(r is None for r in ranks[n:])
    rest = [e["symbol"] for e in out["entries"][n:]]
    assert rest == sorted(rest)


# --- purity ------------------------------------------------------------------------------

def test_inputs_not_mutated_and_deterministic():
    manual = [" aaa ", "ZZZ"]
    feed = _golden("feed_ok.json")
    keep_m, keep_f = copy.deepcopy(manual), copy.deepcopy(feed)
    wl = _wl()
    first = wl.build(manual, feed)
    second = wl.build(manual, feed)
    assert first == second
    assert manual == keep_m and feed == keep_f


def test_output_is_json_serialisable_and_has_no_order_fields():
    out = _wl().build(list(MANUAL), _golden("feed_ok.json"))
    text = json.dumps(out)
    for word in ("order", "quantity", "side", "proposal", "setup", "armed"):
        assert f'"{word}"' not in text
