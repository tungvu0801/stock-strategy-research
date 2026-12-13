"""
M-P (PAR1_DATA_PACKAGE.md part 1, AC-P1; COORD_792/2 HDR/T3MP-TESTS): tests first for history_store/increment.py, the pure next-window planner,
plus C-03 and the shared synthetic-fixture helpers of tests/fixtures/hdr4c_a/par1 (package section 7). Synthetic data only.

The fixtures are archive SPECIFICATIONS (archive.json: anchors and fetches, each fetch a per-symbol close series plus status rows), not gzip
files: materialize() expands one into the exact raw-archive layout of history_store/archive.py (gzip with mtime 0, manifest.jsonl,
anchors.jsonl; the same writer form as test_history_store_bundle.archive) inside a pytest temporary folder, byte for byte deterministic.
Expansion rule: instrument_id PAR1:<SYM>:2026-01-05 (the boundary fixture's form), open = close, high = close + 0.5, low = close - 0.5,
volume 1000, provider ALPACA, endpoint /synthetic/daily (not a registered vendor endpoint, so no boundary is needed to ingest).
Every fixture is first checked against PAR1_FIXTURES.sha256 (F00).
"""
from __future__ import annotations

import ast
import gzip
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from history_store import archive as A
from history_store import boundary as BD
from history_store import builds as B
from history_store import increment as INC
from history_store import ingest as I
from history_store import store as S

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "hdr4c_a" / "par1"
UTC = timezone.utc
CUTOFF = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)        # the build cut-off of the d1-d10 fixtures (after their 2026-01-16 retrieval)
REC = datetime(2026, 2, 2, 12, 0, tzinfo=UTC)
GOLD = "Q-GOLD.hdr_quality_report_v1.json"
SYMS = ("AAA", "BBB", "CCC", "SPY")


def iid(sym):
    return f"PAR1:{sym}:2026-01-05"


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fixture_hashes():
    out = {}
    for line in (FIX / "PAR1_FIXTURES.sha256").read_text(encoding="utf-8").splitlines():
        if line.strip():
            h, rel = line.split("  ", 1)
            out[rel] = h
    return out


class FixtureCalendar:
    """A calendar from a fixture spec (calendar_full.json / calendar_partial.json): weekdays minus holidays; `uncovered` days are outside its
    coverage; closes and opens at fixed UTC times; sha256 = the spec file's sha256."""

    def __init__(self, name="calendar_full.json"):
        path = FIX / name
        spec = json.loads(path.read_text(encoding="utf-8"))
        self.version, self.sha256 = spec["version"], sha_file(path)
        self.first, self.last, self.uncovered = spec["first"], spec["last"], frozenset(spec["uncovered"])
        self._close, self._open = spec["close_utc"], spec["open_utc"]
        days, d = [], date.fromisoformat(self.first)
        while d <= date.fromisoformat(self.last):
            if d.weekday() < 5 and d.isoformat() not in spec["holidays"]:
                days.append(d.isoformat())
            d += timedelta(days=1)
        self.days = days

    def covered(self, day):
        return self.first <= day <= self.last and day not in self.uncovered

    def is_session(self, day):
        return day in self.days

    def sessions(self, first, last):
        return [d for d in self.days if first <= d <= last]

    def close_utc(self, session):
        return datetime.fromisoformat(f"{session}T{self._close}+00:00")

    def open_utc(self, session):
        return datetime.fromisoformat(f"{session}T{self._open}+00:00")

    def last_session_closed_by(self, t):
        out = None
        for d in self.days:
            if self.close_utc(d) <= t:
                out = d
        return out


def calendar(name="calendar_full.json"):
    return FixtureCalendar(name)


def boundary():
    p = FIX / "boundary.json"
    return BD.load(p, sha_file(p))


def write_layout(dest, fetches, anchors):
    """The raw-archive layout; fetches: (fetch_id, retrieved_at text, body dict); anchors: (dataset_id, hash char)."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for fid, at, body in fetches:
        t = datetime.fromisoformat(at)
        raw = json.dumps(body, sort_keys=True).encode("utf-8")
        rel = f"{t.astimezone(UTC):%Y-%m-%d}/{fid}.json.gz"
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        (dest / rel).write_bytes(gzip.compress(raw, mtime=0))
        line = {"fetch_id": fid, "path": rel, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "provider": "ALPACA",
                "endpoint": "/synthetic/daily", "retrieved_at": t.astimezone(UTC).isoformat(timespec="microseconds")}
        with (dest / "manifest.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, sort_keys=True) + "\n")
    with (dest / "anchors.jsonl").open("a", encoding="utf-8") as f:
        for did, h in anchors:
            f.write(json.dumps({"dataset_id": did, "content_sha256": h * 64, "records_sha256": h * 64, "metadata_sha256": h * 64,
                                "status": "SEALED", "sealed_at": "2026-03-01T00:00:00.000000+00:00"}, sort_keys=True) + "\n")
    return dest


def body_of(fetch):
    bars = []
    for sym in sorted(fetch["series"]):
        for session, close in fetch["series"][sym]:
            bars.append({"instrument_id": iid(sym), "symbol": sym, "session": session, "open": close, "high": close + 0.5,
                         "low": close - 0.5, "close": close, "volume": 1000})
    for sym, session, status in fetch["status_rows"]:
        bars.append({"instrument_id": iid(sym), "symbol": sym, "session": session, "status": status})
    return {"format": I.BODY_FORMAT, "feed": fetch["feed"], "bars": bars, "events": fetch["events"]}


def materialize(name, dest):
    """Fixture `name` (a folder holding archive.json) as a raw archive at `dest`."""
    spec = json.loads((FIX / name / "archive.json").read_text(encoding="utf-8"))
    return write_layout(dest, [(f["fetch_id"], f["retrieved_at"], body_of(f)) for f in spec["fetches"]],
                        [(a["dataset_id"], a["hash_char"]) for a in spec["anchors"]])


def ingest(st, root, hour=0):
    return I.ingest(st, A.read_archive(root), run_at=datetime(2026, 2, 1, hour, tzinfo=UTC))


def store_with(tmp_path, *names, store_path=None):
    st = S.Store(store_path or (tmp_path / "store.sqlite"))
    for n, name in enumerate(names):
        ingest(st, materialize(name, tmp_path / f"arch-{n}-{name}"), hour=n)
    return st


def build_of(st, cal=None, cutoff=CUTOFF):
    return B.build(st, cutoff=cutoff, calendar=cal or calendar(), recorded_at=REC)


def instruments():
    b = boundary()
    return {BD.instrument_id(b, s): b.first_session for s in b.symbols}


def counts(c):
    return {k: c[k] for k in I.COUNTS}


# ============================================================================================================ fixtures and the golden hash
def test_F00_every_fixture_file_matches_PAR1_FIXTURES_sha256_and_none_is_unlisted():
    listed = fixture_hashes()
    present = {p.relative_to(FIX).as_posix() for p in FIX.rglob("*") if p.is_file() and p.name != "PAR1_FIXTURES.sha256"}
    assert present == set(listed)
    for rel, h in listed.items():
        assert sha_file(FIX / rel) == h, rel


MATERIALIZED = {                                                                 # L-1: OBSERVED values (see T3_MP_TESTS_REPORT.r3.md)
    "arch_d1_d10": ("de636807a58cdb04883951e667457270e8cc5772a32352c69c5e5135b499aede", "203da3c2fa797815ace79a57668b1027c2adbacddb4e4dcf8a95ae32b39b883d"),
    "arch_d6_d12": ("2123f76a9de9e0dd42542b8545eb9defc7c92d80fdc62efb00905e4b8bb3ac50", "1aa977115752d9e013c02dc0c1e3494672526f496130101c1254cf32d498845d"),
    "arch_dup": ("c0b621be9c5359472ab80d135ae4ce73b7259b5b47dcf9ff59c0f7a8ff63a808", "c86422cffd5feb77cdd609c1fc9a0d2a198d7a19aa716bc063645f7b4fc47bcb"),
    "arch_gaps": ("edcad01065b0a89f15b998c1b58faa7fa7a98363708069e3b8893989ec5e04e6", "7fe804f78ebe994b643b95d2f5a9435a335f7fd5e9451ff24b34129c32511fae"),
    "arch_jump": ("c1599165a62b04e9138c6787bf710e8cb05a50796c00cf4ed9c7538ba36befcc", "e8b56eb0f5c54e789c38b668d7efb34b2647e6cdc8620f2283daa47e98563804"),
    "arch_split_unaccounted": ("32ad51882f667a451484467c546f1563a12e0c12097eb9809b41a2b4ee81532c", "6bcf433e7687b6efcca62dd44d2b8a3a20a06549f224ef0bab227e544d4e7171"),
}


def test_F01_materialize_writes_the_pinned_manifest_and_anchors_bytes_for_every_archive_fixture(tmp_path):
    got = {}
    for name in sorted(MATERIALIZED):
        root = materialize(name, tmp_path / name)
        got[name] = (sha_file(root / "manifest.jsonl"), sha_file(root / "anchors.jsonl"))
    assert got == MATERIALIZED, json.dumps(got, sort_keys=True)


def test_Q00_the_golden_build_hash_is_the_build_of_arch_d1_d10_with_the_full_calendar(tmp_path):
    st = store_with(tmp_path, "arch_d1_d10")
    b = build_of(st)
    assert b.published and b.validation["status"] == "CLEAN"
    assert b.build_hash == json.loads((FIX / GOLD).read_bytes())["build_hash"]


# ============================================================================================================ I-01..I-07 (AC-P1)
def test_I01_an_empty_store_plans_from_the_boundary_first_session():
    plan = INC.next_window({}, instruments=instruments(), last_completed_session="2026-01-16", overlap_sessions=5, calendar=calendar(),
                           as_of=datetime(2026, 1, 17, 0, 0, tzinfo=UTC))
    assert plan["format"] == INC.PLAN_FORMAT
    assert plan["windows"] == {iid(s): {"first_session": "2026-01-05", "last_session": "2026-01-16"} for s in SYMS}


def test_I02_a_store_at_S_with_overlap_5_plans_from_S_minus_4_sessions_and_the_plan_is_byte_identical_twice(tmp_path):
    st = store_with(tmp_path, "arch_d1_d10")
    view = INC.store_view(st, provider="ALPACA", feed="SINGLE_VENUE:IEX", as_of=datetime(2026, 1, 24, 0, 0, tzinfo=UTC))
    assert view == {iid(s): "2026-01-16" for s in SYMS}
    args = dict(instruments=instruments(), last_completed_session="2026-01-23", overlap_sessions=5, calendar=calendar(),
                as_of=datetime(2026, 1, 24, 0, 0, tzinfo=UTC))
    plan = INC.next_window(view, **args)
    assert plan["windows"] == {iid(s): {"first_session": "2026-01-12", "last_session": "2026-01-23"} for s in SYMS}   # 01-12 = S - 4 sessions
    assert S.canonical(plan) == S.canonical(INC.next_window(INC.store_view(st, provider="ALPACA", feed="SINGLE_VENUE:IEX", as_of=args["as_of"]), **args))                             # AC-P1: byte-identical


def test_I03_re_ingesting_the_overlap_archive_changes_only_the_duplicate_counts(tmp_path):
    st = store_with(tmp_path, "arch_d1_d10")
    overlap = materialize("arch_d6_d12", tmp_path / "overlap")
    first = counts(ingest(st, overlap, hour=5))
    assert first == {"bars_inserted": 8, "bars_revised": 1, "bars_duplicate": 19, "events_inserted": 0, "events_revised": 0,
                     "events_duplicate": 0}
    again = counts(ingest(st, overlap, hour=6))
    assert again == {"bars_inserted": 0, "bars_revised": 0, "bars_duplicate": 28, "events_inserted": 0, "events_revised": 0,
                     "events_duplicate": 0}


def test_I04_one_revised_close_inside_the_overlap_is_a_REVISED_BAR_and_the_old_row_is_unchanged(tmp_path):
    st = store_with(tmp_path, "arch_d1_d10")
    where = ("WHERE instrument_id = ? AND session = ?", (iid("AAA"), "2026-01-14"))
    before = st.rows("bars", *where)
    assert len(before) == 1 and before[0]["close"] == 10.75
    ingest(st, materialize("arch_d6_d12", tmp_path / "overlap"), hour=5)
    after = st.rows("bars", *where)
    assert len(after) == 2 and after[0] == before[0]                                    # the old row never changes
    assert after[1]["close"] == 11.5 and after[1]["flag"] == "REVISED_BAR" and after[1]["revision"] == 1


def test_I05_an_incomplete_last_session_and_an_uncovered_weekday_are_refused():
    with pytest.raises(INC.IncrementRefused) as e:          # 2026-01-23 has not closed at 15:00Z (close 21:00Z): "today"
        INC.next_window({}, instruments=instruments(), last_completed_session="2026-01-23", overlap_sessions=5, calendar=calendar(),
                        as_of=datetime(2026, 1, 23, 15, 0, tzinfo=UTC))
    assert e.value.code == INC.INCOMPLETE_SESSION
    with pytest.raises(INC.IncrementRefused) as e:          # 2026-01-13 and 01-14 are outside the partial calendar's coverage
        INC.next_window({}, instruments=instruments(), last_completed_session="2026-01-16", overlap_sessions=5,
                        calendar=calendar("calendar_partial.json"), as_of=datetime(2026, 1, 17, 0, 0, tzinfo=UTC))
    assert e.value.code == INC.CALENDAR_NOT_COVERED


def test_I06_a_store_already_at_the_last_completed_session_is_NOTHING_DUE(tmp_path):
    st = store_with(tmp_path, "arch_d1_d10")
    plan = INC.next_window(INC.store_view(st, provider="ALPACA", feed="SINGLE_VENUE:IEX", as_of=datetime(2026, 1, 17, 0, 0, tzinfo=UTC)), instruments=instruments(), last_completed_session="2026-01-16", overlap_sessions=5,
                           calendar=calendar(), as_of=datetime(2026, 1, 17, 0, 0, tzinfo=UTC))
    assert plan["windows"] == {iid(s): INC.NOTHING_DUE for s in SYMS}


def test_I07_increment_py_imports_no_network_module():
    tree = ast.parse((ROOT / "history_store" / "increment.py").read_text(encoding="utf-8"))
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    assert not roots & {"socket", "urllib", "http", "requests"}, roots


# ============================================================================================================ C-03 (characterization)
def test_C03_the_same_body_fetched_twice_gives_two_manifest_lines_with_one_sha256_and_one_stored_content(tmp_path):
    spec = json.loads((FIX / "arch_d1_d10" / "archive.json").read_text(encoding="utf-8"))["fetches"][0]
    at = spec["retrieved_at"]
    root = write_layout(tmp_path / "twice", [("same-1", at, body_of(spec)), ("same-2", at, body_of(spec))], [("PAR1-TWICE", "9")])
    snap = A.read_archive(root)
    assert [f.fetch_id for f in snap.fetches] == ["same-1", "same-2"] and snap.fetches[0].sha256 == snap.fetches[1].sha256
    st = S.Store(tmp_path / "store.sqlite")
    c = counts(I.ingest(st, snap, run_at=datetime(2026, 2, 1, 0, tzinfo=UTC)))
    assert c["bars_inserted"] == 40 and c["bars_duplicate"] == 40 and c["bars_revised"] == 0
    assert len(st.rows("bars")) == 40


# ============================================================================================================ L-1 (TRAIN3_TASK.md 5.3, COORD_814/3)
IEX, CONSOLIDATED = "SINGLE_VENUE:IEX", "CONSOLIDATED"
D1, D2, D3 = "2026-01-05", "2026-01-06", "2026-01-07"


def seen_at(day):
    return datetime(2026, 1, day, 22, 0, tzinfo=UTC)


def add_fetch(st, tmp_path, fid, day, series=None, status_rows=(), feed=IEX):
    """Ingest an archive of one fetch, retrieved on 2026-01-`day` at 22:00Z: series {symbol: [(session, close)]}, rows (symbol, session, status)."""
    body = body_of({"series": series or {}, "status_rows": list(status_rows), "feed": feed, "events": []})
    root = write_layout(tmp_path / f"one-{fid}", [(fid, seen_at(day).isoformat(timespec="microseconds"), body)], [(f"DS-{fid}", "a")])
    return ingest(st, root, hour=len(st.rows("ingest_runs")))


def view_at(st, day, feed=IEX, provider="ALPACA"):
    return INC.store_view(st, provider=provider, feed=feed, as_of=seen_at(day))


def test_L1a_BAR_then_HALT_then_the_first_BAR_again_counts_as_stored(tmp_path):
    st = S.Store(tmp_path / "store.sqlite")
    add_fetch(st, tmp_path, "f1", 8, {"AAA": [(D1, 10.0), (D2, 10.25), (D3, 10.5)]})
    add_fetch(st, tmp_path, "f2", 9, status_rows=[("AAA", D3, "HALT")])
    assert view_at(st, 9) == {iid("AAA"): D2}                                           # the latest observation of D3 is the HALT
    again = add_fetch(st, tmp_path, "f3", 12, {"AAA": [(D3, 10.5)]})
    assert counts(again)["bars_duplicate"] == 1                                         # the first content again: an observation, no bars row
    assert view_at(st, 12) == {iid("AAA"): D3}


def test_L1b_an_older_archive_ingested_late_does_not_replace_the_latest_observation(tmp_path):
    st = S.Store(tmp_path / "store.sqlite")
    add_fetch(st, tmp_path, "new", 14, {"AAA": [(D1, 10.0), (D2, 10.25)]}, status_rows=[("AAA", D3, "HALT")])
    add_fetch(st, tmp_path, "old", 8, {"AAA": [(D3, 10.5)]})                             # retrieved earlier, ingested later: the last bars row
    assert st.rows("bars")[-1]["status"] == "BAR" and st.rows("bars")[-1]["session"] == D3
    assert view_at(st, 14) == {iid("AAA"): D2}
    assert view_at(st, 8) == {iid("AAA"): D3}                                           # as known on 01-08 it was a BAR


def test_L1c_a_row_learned_after_as_of_is_ignored(tmp_path):
    st = S.Store(tmp_path / "store.sqlite")
    add_fetch(st, tmp_path, "f1", 8, {"AAA": [(D1, 10.0), (D2, 10.25)]})
    add_fetch(st, tmp_path, "f2", 12, {"AAA": [(D3, 10.5)], "BBB": [(D1, 50.0)]})
    assert view_at(st, 7) == {}
    assert view_at(st, 8) == view_at(st, 11) == {iid("AAA"): D2}                        # retrieved_at <= as_of: the equal instant counts
    assert view_at(st, 12) == {iid("AAA"): D3, iid("BBB"): D1}


def test_L1d_two_feeds_give_two_views_and_another_provider_none(tmp_path):
    st = S.Store(tmp_path / "store.sqlite")
    add_fetch(st, tmp_path, "f1", 8, {"AAA": [(D1, 10.0), (D2, 10.25)]})
    add_fetch(st, tmp_path, "f2", 8, {"AAA": [(D1, 10.0), (D2, 10.25), (D3, 10.5)]}, feed=CONSOLIDATED)
    assert view_at(st, 8) == {iid("AAA"): D2}
    assert view_at(st, 8, feed=CONSOLIDATED) == {iid("AAA"): D3}
    assert view_at(st, 8, provider="OTHER") == {}


def test_L1e_two_contents_at_the_same_latest_time_do_not_count_as_stored(tmp_path):
    st = S.Store(tmp_path / "store.sqlite")
    add_fetch(st, tmp_path, "f1", 8, {"AAA": [(D1, 10.0), (D2, 10.25)]})
    add_fetch(st, tmp_path, "f2", 8, {"AAA": [(D1, 10.0), (D2, 10.75)]})                 # D1: the same content twice; D2: two contents
    assert view_at(st, 8) == {iid("AAA"): D1}
    add_fetch(st, tmp_path, "f3", 9, {"AAA": [(D2, 10.75)]})
    assert view_at(st, 9) == {iid("AAA"): D2}                                           # one content at the new latest time


def test_L1f_provider_feed_and_as_of_have_no_default(tmp_path):
    st = store_with(tmp_path, "arch_d1_d10")
    full = dict(provider="ALPACA", feed=IEX, as_of=seen_at(16))
    assert INC.store_view(st, **full) == {iid(s): "2026-01-16" for s in SYMS}
    for k in full:
        with pytest.raises(TypeError):
            INC.store_view(st, **{n: v for n, v in full.items() if n != k})


# ============================================================================================================ L-2 (TRAIN3_TASK.md 5.3, COORD_814/3)
@pytest.mark.parametrize("bad", ["2026-1-5", "20260105", "2026-02-30", "2026-W02-1", "", 20260105, None, date(2026, 1, 5)], ids=repr)
def test_L2a_a_first_session_that_is_not_a_real_date_is_refused_before_any_comparison(bad):
    for stored in ({}, {iid("AAA"): "2026-01-16"}):                                     # an instrument that is up to date is checked too
        with pytest.raises(INC.IncrementRefused) as e:
            INC.next_window(stored, instruments={**instruments(), iid("AAA"): bad}, last_completed_session="2026-01-16", overlap_sessions=5,
                            calendar=calendar(), as_of=datetime(2026, 1, 17, 0, 0, tzinfo=UTC))
        assert e.value.code == "FIRST_SESSION_INVALID"


def test_L2b_a_real_first_session_after_the_last_completed_session_stays_NOTHING_DUE():
    plan = INC.next_window({}, instruments={**instruments(), iid("AAA"): "2026-01-20"}, last_completed_session="2026-01-16", overlap_sessions=5,
                           calendar=calendar(), as_of=datetime(2026, 1, 17, 0, 0, tzinfo=UTC))
    assert plan["windows"][iid("AAA")] == INC.NOTHING_DUE
    assert plan["windows"][iid("BBB")] == {"first_session": "2026-01-05", "last_session": "2026-01-16"}
