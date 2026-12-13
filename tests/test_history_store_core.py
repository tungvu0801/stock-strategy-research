"""
HDR-4a, the history store core: the behaviour tests of HDR's specification section 4 (HDR4_STORE_CORE_SPEC_AND_TASK_2026-11-27.md).

Offline, on synthetic fixtures generated here: every archive, store and calendar lives under pytest's tmp_path; nothing is fetched and no real
data is read. The calendar is a fixture built in this file and injected through history_store.calendar_port. The one import of market_intel
is the layout compatibility test's (A04: its RawArchive writer, test-only).
  P1-P4  the four properties of architecture section 5.2: idempotence, order independence, rebuild equivalence, "as known at T"
  A01-04 the archive reader: a sha256 mismatch and a missing anchor refuse, the reader writes nothing, the existing layout reads back exactly
  S01-02 append-only on every table; an existing file that is not a history store is refused before it is opened
  R01    a changed bar is a revision that names its predecessor; an identical bar creates no row
  G01    each typed gap is derived from the calendar and never filled
  V01-02 each WARN and BLOCK code on its fixture; a build with a BLOCK is not published and the previous build stays current
  C01-02 an uncovered date raises through the port; a calendar change changes the build hash
  I01    a body that is not the format refuses the whole ingest
  X01-02 no data access (the package's imports) and no clock
"""
import ast
import gzip
import hashlib
import inspect
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from history_store import VERSION
from history_store import archive as A
from history_store import builds as B
from history_store import calendar_port as CP
from history_store import ingest as I
from history_store import store as S
from history_store import validate as V

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "history_store"
UTC = timezone.utc
PROVIDER = "SYN"
T_A = datetime(2026, 1, 9, 22, 0, tzinfo=UTC)          # archive A's retrieval (after the 2026-01-09 close)
T_B = datetime(2026, 1, 16, 22, 0, tzinfo=UTC)         # archive B's retrieval
T_MID = datetime(2026, 1, 12, 12, 0, tzinfo=UTC)       # between the two
T_END = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)       # after both
CONTRACT_BLOCK = {"DUPLICATE_KEY", "NON_CALENDAR_SESSION", "CALENDAR_NOT_COVERED", "KNOWN_AT_MISMATCH", "FACTOR_NOT_FINITE_OR_NONPOSITIVE",
                  "FACTOR_CHANGE_WITHOUT_EVENT", "TICKER_REUSE_COLLISION", "SPLIT_SERIES_MISSING", "MANIFEST_HASH_MISMATCH",
                  "CALENDAR_CROSSCHECK_DISAGREEMENT", "TZDATA_UNAVAILABLE"}                  # contract v1 section 5 (HDC1:156-166), as MD-A codes them
CONTRACT_WARN = {"DAY_JUMP_UNCLASSIFIED", "GAP_2_OR_MORE_SESSIONS", "POSSIBLE_TICKER_REUSE", "SPIN_OFF_NOT_ADJUSTED",
                 "VOLUME_FEED_NOT_CONSOLIDATED", "PRICE_SOURCE_NOT_CONSOLIDATED", "INFERRED_SPLIT",
                 "POSSIBLE_DELISTING"}                                                         # HDC1:167-173 and the v2 amendment's A5


class FixtureCalendar:
    """A synthetic calendar built in the test (specification section 3): its own trading days, holidays, early closes, coverage, version
    and sha256. Closes are 21:00 UTC, 18:00 UTC on an early-close day."""

    def __init__(self, first="2026-01-02", last="2026-02-27", holidays=("2026-01-19", "2026-02-16"), early=("2026-01-30",),
                 version="fixture-calendar-v1", salt=""):
        self.first, self.last, self.version, self.early = first, last, version, frozenset(early)
        days, d = [], date.fromisoformat(first)
        while d <= date.fromisoformat(last):
            if d.weekday() < 5 and d.isoformat() not in holidays:
                days.append(d.isoformat())
            d += timedelta(days=1)
        self.days = days
        spec = {"first": first, "last": last, "holidays": sorted(holidays), "early": sorted(early), "version": version, "salt": salt}
        self.sha256 = hashlib.sha256(json.dumps(spec, sort_keys=True).encode("utf-8")).hexdigest()

    def covered(self, day):
        return self.first <= day <= self.last

    def is_session(self, day):
        return day in self.days

    def sessions(self, first, last):
        return [d for d in self.days if first <= d <= last]

    def last_session_closed_by(self, t):
        out = None
        for d in self.days:
            if datetime.fromisoformat(f"{d}T{'18' if d in self.early else '21'}:00:00+00:00") <= t:
                out = d
        return out


def body(bars=(), events=(), feed="SIP"):
    return {"format": I.BODY_FORMAT, "feed": feed, "bars": list(bars), "events": list(events)}


def bar(iid, session, close, **over):
    r = {"instrument_id": iid, "symbol": iid.split(":")[1], "session": session, "open": close, "high": close + 0.5, "low": close - 0.5,
         "close": close, "volume": 1000}
    r.update(over)
    return r


def status_row(iid, session, status):
    return {"instrument_id": iid, "symbol": iid.split(":")[1], "session": session, "status": status}


def write_archive(root, fetches, anchors=(("DS-1", "a"),)):
    """The raw-archive layout, written here (gzip with mtime 0, manifest.jsonl, anchors.jsonl). fetches: (fetch_id, retrieved_at, body)."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for fid, t, b in fetches:
        raw = json.dumps(b, sort_keys=True).encode("utf-8")
        rel = f"{t.astimezone(UTC):%Y-%m-%d}/{fid}.json.gz"
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(gzip.compress(raw, mtime=0))
        line = {"fetch_id": fid, "path": rel, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "provider": PROVIDER,
                "endpoint": "/synthetic/daily", "retrieved_at": t.astimezone(UTC).isoformat(timespec="microseconds")}
        with (root / "manifest.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, sort_keys=True) + "\n")
    with (root / "anchors.jsonl").open("a", encoding="utf-8") as f:
        for did, h in anchors:
            f.write(json.dumps({"dataset_id": did, "content_sha256": h * 64, "records_sha256": h * 64, "metadata_sha256": h * 64,
                                "status": "SEALED", "sealed_at": "2026-03-01T00:00:00.000000+00:00"}, sort_keys=True) + "\n")
    return root


AAA_A = [("2026-01-05", 10.0), ("2026-01-06", 10.2), ("2026-01-07", 10.1), ("2026-01-08", 10.4), ("2026-01-09", 10.3)]
AAA_B = [("2026-01-08", 10.4), ("2026-01-09", 10.35), ("2026-01-12", 10.5), ("2026-01-13", 10.6), ("2026-01-14", 10.55),
         ("2026-01-15", 10.7), ("2026-01-16", 10.8)]                                       # 01-08 identical, 01-09 revised
BBB_A = [("2026-01-05", 50.0), ("2026-01-06", 51.0), ("2026-01-07", 50.5), ("2026-01-08", 50.8), ("2026-01-09", 51.2)]
BBB_B = [("2026-01-08", 50.8), ("2026-01-09", 51.2), ("2026-01-12", 51.0), ("2026-01-13", 51.5), ("2026-01-14", 52.0),
         ("2026-01-15", 51.8), ("2026-01-16", 52.2)]                                       # 01-08 and 01-09 identical
DIVIDEND = {"instrument_id": "SYN:AAA", "type": "CASH_DIVIDEND", "effective_session": "2026-01-08", "provider_event_id": "DIV-1",
            "fields": {"cash_amount": 0.1}}


def archive_a(tmp_path):
    return write_archive(tmp_path / "archive_a", [("fa1", T_A, body([bar("SYN:AAA", s, c) for s, c in AAA_A], [DIVIDEND])),
                                                  ("fa2", T_A, body([bar("SYN:BBB", s, c) for s, c in BBB_A]))], anchors=(("DS-A", "a"),))


def archive_b(tmp_path):
    return write_archive(tmp_path / "archive_b", [("fb1", T_B, body([bar("SYN:AAA", s, c) for s, c in AAA_B], [DIVIDEND])),
                                                  ("fb2", T_B, body([bar("SYN:BBB", s, c) for s, c in BBB_B]))], anchors=(("DS-B", "b"),))


def new_store(tmp_path, name="store"):
    return S.Store(tmp_path / f"{name}.sqlite")


def ingest(st, root, hour=0):
    return I.ingest(st, A.read_archive(root), run_at=datetime(2026, 2, 1, hour, tzinfo=UTC))


def build(st, cutoff=T_END, calendar=None, hour=12):
    return B.build(st, cutoff=cutoff, calendar=calendar or FixtureCalendar(), recorded_at=datetime(2026, 2, 2, hour, tzinfo=UTC))


def bars_of(b, iid):
    return [(x["session"], x["close"]) for x in b.validation["bars"] if x["instrument_id"] == iid]


def counts(c):
    return {k: c[k] for k in I.COUNTS}


# ============================================================================================================ P1-P4: the four properties
def test_P1_idempotence_the_same_archive_twice_gives_the_same_build_hash_and_the_second_run_counts_only_duplicates(tmp_path):
    a = archive_a(tmp_path)
    st = new_store(tmp_path)
    first = ingest(st, a)
    b1 = build(st)
    second = ingest(st, a, hour=1)
    b2 = build(st, hour=13)
    assert counts(first) == {"bars_inserted": 10, "bars_revised": 0, "bars_duplicate": 0, "events_inserted": 1, "events_revised": 0,
                             "events_duplicate": 0}
    assert counts(second) == {"bars_inserted": 0, "bars_revised": 0, "bars_duplicate": 10, "events_inserted": 0, "events_revised": 0,
                              "events_duplicate": 1}
    assert b1.build_hash == b2.build_hash and b1.published and b1.validation["status"] == V.CLEAN
    assert (len(st.rows("bars")), len(st.rows("events")), len(st.rows("ingest_runs"))) == (10, 1, 2)


def test_P2_order_independence_two_archives_in_either_order_give_the_same_build(tmp_path):
    a, b = archive_a(tmp_path), archive_b(tmp_path)
    stores = {}
    for name, order in (("ab", (a, b)), ("ba", (b, a))):
        st = stores[name] = new_store(tmp_path, name)
        for i, root in enumerate(order):
            ingest(st, root, hour=i)
    end = {name: build(st) for name, st in stores.items()}
    mid = {name: build(st, cutoff=T_MID, hour=13) for name, st in stores.items()}
    assert end["ab"].build_hash == end["ba"].build_hash and end["ab"].validation == end["ba"].validation
    assert mid["ab"].build_hash == mid["ba"].build_hash and mid["ab"].validation == mid["ba"].validation   # an earlier cut-off too
    assert end["ab"].build_hash != mid["ab"].build_hash and end["ab"].validation["status"] == V.CLEAN
    assert bars_of(end["ba"], "SYN:AAA") == AAA_A[:3] + AAA_B and bars_of(mid["ba"], "SYN:AAA") == AAA_A


def test_P3_rebuild_equivalence_a_build_from_scratch_equals_the_incremental_build(tmp_path):
    a, b = archive_a(tmp_path), archive_b(tmp_path)
    inc = new_store(tmp_path, "incremental")
    ingest(inc, a)
    first = build(inc, cutoff=T_MID)
    ingest(inc, b, hour=1)
    incremental = build(inc, hour=13)
    scratch = new_store(tmp_path, "scratch")
    ingest(scratch, a, hour=2)
    ingest(scratch, b, hour=3)
    rebuilt = build(scratch, hour=14)
    assert rebuilt.build_hash == incremental.build_hash and rebuilt.validation == incremental.validation
    assert incremental.previous_build_hash == first.build_hash and rebuilt.previous_build_hash is None
    again = build(scratch, cutoff=T_MID, hour=15)                                          # the earlier cut-off, from scratch
    assert again.content_sha256 == first.content_sha256 and again.validation == first.validation
    assert again.anchors != first.anchors and again.build_hash != first.build_hash          # it read archive B's anchor too


def test_P4_as_known_at_T_a_build_uses_only_rows_retrieved_at_or_before_T(tmp_path):
    st = new_store(tmp_path)
    ingest(st, archive_a(tmp_path))
    ingest(st, archive_b(tmp_path), hour=1)
    before_all = build(st, cutoff=T_A - timedelta(microseconds=1))
    at_a = build(st, cutoff=T_A, hour=13)
    before_b = build(st, cutoff=T_B - timedelta(microseconds=1), hour=14)
    at_b = build(st, cutoff=T_B, hour=15)
    later = build(st, cutoff=T_B + timedelta(days=1), hour=16)
    assert before_all.validation["bars"] == [] and before_all.validation["events"] == []
    assert bars_of(at_a, "SYN:AAA") == AAA_A and bars_of(before_b, "SYN:AAA") == AAA_A           # B's revision is invisible before T_B
    assert bars_of(at_b, "SYN:AAA") == AAA_A[:3] + AAA_B == bars_of(later, "SYN:AAA")            # ... and visible from T_B on (<=, not <)
    assert at_a.content_sha256 == before_b.content_sha256 != at_b.content_sha256 == later.content_sha256


# ============================================================================================================ A01-A04: the archive reader
def test_A01_a_body_whose_sha256_differs_from_its_manifest_line_is_refused(tmp_path):
    root = archive_a(tmp_path)
    first = A.read_archive(root).fetches[0]
    raw = gzip.decompress((root / first.path).read_bytes())
    tampered = raw.replace(b'"SIP"', b'"IEX"', 1)
    assert len(tampered) == len(raw) == first.size and tampered != raw                     # same length: only the sha256 differs
    (root / first.path).write_bytes(gzip.compress(tampered, mtime=0))
    with pytest.raises(A.ArchiveRefused) as refused:
        A.read_archive(root)
    assert refused.value.code == "ARCHIVE_INTEGRITY" and first.fetch_id in str(refused.value)


def test_A02_a_missing_anchor_is_refused(tmp_path):
    root = archive_a(tmp_path)
    assert A.read_archive(root, anchors=["DS-A"]).anchors == {"DS-A": {"content_sha256": "a" * 64, "records_sha256": "a" * 64,
                                                                       "metadata_sha256": "a" * 64, "status": "SEALED"}}
    with pytest.raises(A.ArchiveRefused, match="anchor DS-X is missing"):
        A.read_archive(root, anchors=["DS-A", "DS-X"])
    two = write_archive(tmp_path / "two", [("t1", T_A, body([bar("SYN:AAA", "2026-01-05", 10.0)]))], anchors=(("DS-T", "a"), ("DS-T", "b")))
    with pytest.raises(A.ArchiveRefused, match="two different anchors"):
        A.read_archive(two)
    (root / "anchors.jsonl").unlink()
    with pytest.raises(A.ArchiveRefused, match="no anchor"):
        A.read_archive(root)


def _tree(root):
    return {p.relative_to(root).as_posix(): (p.is_dir(), p.stat().st_size if p.is_file() else 0,
                                             hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "") for p in sorted(root.rglob("*"))}


def test_A03_the_reader_writes_nothing(tmp_path):
    root = archive_a(tmp_path)
    before = _tree(root)
    snap = A.read_archive(root, anchors=["DS-A"])
    with pytest.raises(A.ArchiveRefused):
        A.read_archive(root, anchors=["DS-NOPE"])
    st = new_store(tmp_path)
    I.ingest(st, snap, run_at=datetime(2026, 2, 1, tzinfo=UTC))
    build(st)
    assert _tree(root) == before and len(before) == 5                                      # one day folder, two bodies, manifest, anchors


def test_A04_layout_compatibility_an_archive_written_by_raw_archive_reads_back_exactly(tmp_path):
    from market_intel.archive import RawArchive                                           # the one test-only import of market_intel
    ra = RawArchive(tmp_path / "raw")
    written = []
    for fid, t, b in (("lay1", T_A, body([bar("SYN:AAA", s, c) for s, c in AAA_A], [DIVIDEND])),
                      ("lay2", T_B, body([bar("SYN:BBB", s, c) for s, c in BBB_B]))):
        raw = json.dumps(b).encode("utf-8")
        written.append((ra.write(fid, raw, provider=PROVIDER, endpoint="/synthetic/daily", retrieved_at=t), raw))
    ra.anchor("DS-L", "c" * 64, records_sha256="d" * 64, metadata_sha256="e" * 64, status="SEALED", sealed_at=T_B + timedelta(hours=1))
    snap = A.read_archive(tmp_path / "raw", anchors=["DS-L"])
    assert [(f.entry, f.body) for f in snap.fetches] == written
    assert [(f.fetch_id, f.path, f.sha256, f.size, f.provider, f.endpoint) for f in snap.fetches] == \
        [(e["fetch_id"], e["path"], e["sha256"], e["bytes"], e["provider"], e["endpoint"]) for e, _ in written]
    assert [f.retrieved_at for f in snap.fetches] == ["2026-01-09T22:00:00.000000Z", "2026-01-16T22:00:00.000000Z"]
    assert snap.anchors == ra.anchors() == {"DS-L": {"content_sha256": "c" * 64, "records_sha256": "d" * 64, "metadata_sha256": "e" * 64,
                                                     "status": "SEALED"}}
    assert ra.verify() == {"entries": 2, "ok": True, "problems": []}
    st = new_store(tmp_path)
    c = I.ingest(st, snap, run_at=datetime(2026, 2, 1, tzinfo=UTC))
    assert (c["bars_inserted"], c["events_inserted"]) == (12, 1) and build(st).published


# ============================================================================================================ S01-S02, R01: the store
def test_S01_append_only_an_update_and_a_delete_raise_on_every_table_and_no_row_ever_changes(tmp_path):
    st = new_store(tmp_path)
    ingest(st, archive_a(tmp_path))
    build(st)
    before = {t: st.rows(t) for t in S.TABLES}
    for t in S.TABLES:
        assert before[t], t                                                                # every table holds a row to refuse
        pk = S.PRIMARY_KEYS[t]
        for sql in (f"UPDATE {t} SET {pk} = {pk}", f"UPDATE {t} SET retrieved_at = 'x'", f"DELETE FROM {t}"):
            with pytest.raises(sqlite3.DatabaseError, match="append-only"):
                st.connection.execute(sql)
        row = before[t][0]
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):                    # a REPLACE deletes the old row: refused too
            st.connection.execute(f"INSERT OR REPLACE INTO {t} ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", list(row.values()))
    assert {t: st.rows(t) for t in S.TABLES} == before
    ingest(st, archive_b(tmp_path), hour=1)                                                 # archive B revises one bar
    build(st, hour=13)
    after = {t: st.rows(t) for t in S.TABLES}
    for t in S.TABLES:
        assert after[t][:len(before[t])] == before[t], t                                    # every earlier row is still there, unchanged
    assert [r["flag"] for r in after["bars"] if r["revision"]] == [I.REVISED_BAR]


def test_S02_an_existing_file_that_is_not_a_history_store_is_refused_from_its_header_before_it_is_opened(tmp_path):
    other = tmp_path / "other.sqlite"
    con = sqlite3.connect(other)
    con.execute("CREATE TABLE t (x)")
    con.commit()
    con.close()
    raw = other.read_bytes()
    with pytest.raises(S.StoreRefused, match="not a history store"):
        S.Store(other)
    assert other.read_bytes() == raw and sorted(p.name for p in tmp_path.iterdir()) == ["other.sqlite"]
    S.Store(tmp_path / "h.sqlite").close()
    with S.Store(tmp_path / "h.sqlite") as again:                                           # a history store reopens
        assert again.rows("bars") == [] and again.connection.execute("PRAGMA application_id").fetchone()[0] == S.APPLICATION_ID


def test_R01_a_changed_bar_creates_a_revision_that_names_its_predecessor_and_an_identical_bar_creates_no_row(tmp_path):
    st = new_store(tmp_path)
    ingest(st, archive_a(tmp_path))
    c = ingest(st, archive_b(tmp_path), hour=1)
    assert counts(c) == {"bars_inserted": 10, "bars_revised": 1, "bars_duplicate": 3, "events_inserted": 0, "events_revised": 0,
                         "events_duplicate": 1}
    chain = st.rows("bars", "WHERE instrument_id = ? AND session = ?", ("SYN:AAA", "2026-01-09"))
    assert [(r["revision"], r["close"], r["flag"], r["fetch_id"]) for r in chain] == [(0, 10.3, None, "fa1"), (1, 10.35, I.REVISED_BAR, "fb1")]
    assert chain[1]["supersedes"] == chain[0]["bar_id"] and chain[0]["supersedes"] is None
    for iid, s, fid in (("SYN:AAA", "2026-01-08", "fa1"), ("SYN:BBB", "2026-01-08", "fa2"), ("SYN:BBB", "2026-01-09", "fa2")):
        same = st.rows("bars", "WHERE instrument_id = ? AND session = ?", (iid, s))
        assert [(r["revision"], r["fetch_id"]) for r in same] == [(0, fid)], (iid, s)          # the identical copy created no row
    assert (len(st.rows("bars")), len(st.rows("events"))) == (21, 1)


# ============================================================================================================ G01, V01-V02: gaps and validation
def test_G01_each_typed_gap_is_derived_from_the_calendar_and_never_filled(tmp_path):
    rows = [bar("SYN:GAP", "2026-01-05", 30.0), status_row("SYN:GAP", "2026-01-06", "HALT"),
            bar("SYN:GAP", "2026-01-08", 30.0, high=29.0, low=31.0), status_row("SYN:GAP", "2026-01-09", "SUSPENDED"),
            status_row("SYN:GAP", "2026-01-12", "UNKNOWN"), bar("SYN:GAP", "2026-01-13", 30.0), bar("SYN:GAP", "2026-01-16", 30.0)]
    st = new_store(tmp_path)
    ingest(st, write_archive(tmp_path / "gaps", [("g1", T_B, body(rows))]))
    b = build(st)
    want = [("2026-01-06", "HALT"), ("2026-01-07", "NO_BAR"), ("2026-01-08", "REMOVED_INVALID"), ("2026-01-09", "SUSPENDED"),
            ("2026-01-12", "UNKNOWN"), ("2026-01-14", "NO_BAR"), ("2026-01-15", "NO_BAR")]
    assert [(g["session"], g["reason"]) for g in b.validation["gaps"]] == want and {g["reason"] for g in b.validation["gaps"]} == set(V.GAP_REASONS)
    assert [x["session"] for x in b.validation["bars"]] == ["2026-01-05", "2026-01-13", "2026-01-16"]      # never filled or carried forward
    assert [(r["code"], r["session"]) for r in b.validation["reasons"]] == [(V.GAP_2_OR_MORE_SESSIONS, "2026-01-06"),
                                                                            (V.GAP_2_OR_MORE_SESSIONS, "2026-01-14")]
    kept = st.rows("bars", "WHERE session = ?", ("2026-01-08",))
    assert [(r["high"], r["low"]) for r in kept] == [(29.0, 31.0)]                                       # removed from the build, never repaired


CASES = {
    V.GAP_2_OR_MORE_SESSIONS: [bar("SYN:G", "2026-01-05", 20.0), bar("SYN:G", "2026-01-08", 20.0), bar("SYN:G", "2026-01-09", 20.0)],
    V.DAY_JUMP_UNCLASSIFIED: [bar("SYN:J", s, c) for s, c in (("2026-01-05", 10.0), ("2026-01-06", 13.0), ("2026-01-07", 13.0), ("2026-01-08", 16.25))]
    + [bar("SYN:K", s, c) for s, c in (("2026-01-05", 10.0), ("2026-01-06", 13.0), ("2026-01-07", 13.0), ("2026-01-08", 13.0))],
    V.POSSIBLE_DELISTING: [bar("SYN:D", "2026-01-05", 5.0), bar("SYN:D", "2026-01-06", 5.0)] + [bar("SYN:E", s, 5.0) for s, _ in AAA_A]
    + [bar("SYN:F", "2026-01-05", 5.0), bar("SYN:F", "2026-01-06", 5.0)],
    V.NON_CALENDAR_SESSION: [bar("SYN:N", "2026-01-05", 7.0), bar("SYN:N", "2026-01-03", 7.0)],
    V.CALENDAR_NOT_COVERED: [bar("SYN:U", "2026-01-05", 7.0), bar("SYN:U", "2026-03-02", 7.0)],
    V.TICKER_REUSE_COLLISION: [bar("SYN:R1", s, 7.0, symbol="RR") for s in ("2026-01-05", "2026-01-06", "2026-01-07")]
    + [bar("SYN:R2", "2026-01-07", 7.0, symbol="RR")],
}
CASE_EVENTS = {V.DAY_JUMP_UNCLASSIFIED: [{"instrument_id": "SYN:K", "type": "SPLIT", "effective_session": "2026-01-06",
                                         "provider_event_id": "SPL-K", "fields": {"ratio": 0.77}}],          # K's jump is classified
               V.POSSIBLE_DELISTING: [{"instrument_id": "SYN:F", "type": "DELISTING", "effective_session": "2026-01-07",
                                       "provider_event_id": "DEL-F", "fields": {}}]}                        # F stops with its delisting
WHERE = {V.GAP_2_OR_MORE_SESSIONS: ("SYN:G", "2026-01-06"), V.DAY_JUMP_UNCLASSIFIED: ("SYN:J", "2026-01-06"),
         V.POSSIBLE_DELISTING: ("SYN:D", "2026-01-06"), V.NON_CALENDAR_SESSION: ("SYN:N", "2026-01-03"),
         V.CALENDAR_NOT_COVERED: ("SYN:U", "2026-03-02"), V.TICKER_REUSE_COLLISION: (None, "2026-01-07")}


def test_V01_each_warn_and_block_code_appears_on_its_fixture(tmp_path):
    seen = set()
    for code, rows in CASES.items():
        st = new_store(tmp_path, code)
        ingest(st, write_archive(tmp_path / code, [("v1", T_A, body(rows, CASE_EVENTS.get(code, ())))]))
        b = build(st)
        assert [(r["code"], r["instrument_id"], r["session"]) for r in b.validation["reasons"]] == [(code, *WHERE[code])], code
        assert b.validation["status"] == (V.BLOCK if code in V.BLOCK_CODES else V.WARN) and b.published == (code in V.WARN_CODES), code
        seen.add(code)
    st = new_store(tmp_path, "dup")                                                         # two contents for one key at one retrieved_at
    ingest(st, write_archive(tmp_path / "dup", [("q1", T_A, body([bar("SYN:Q", "2026-01-05", 10.0)])),
                                                ("q2", T_A, body([bar("SYN:Q", "2026-01-05", 11.0)]))]))
    b = build(st)
    assert [(r["code"], r["instrument_id"], r["session"]) for r in b.validation["reasons"]] == [(V.DUPLICATE_KEY, "SYN:Q", "2026-01-05")]
    assert not b.published
    seen.add(V.DUPLICATE_KEY)
    st = new_store(tmp_path, "anchors")                                                     # two different seals for one dataset
    for i, (name, h, iid) in enumerate((("m1", "1", "SYN:M1"), ("m2", "2", "SYN:M2"))):
        ingest(st, write_archive(tmp_path / name, [(name, T_A, body([bar(iid, s, 9.0) for s, _ in AAA_A]))], anchors=(("DS-M", h),)), hour=i)
    b = build(st)
    assert [(r["code"], r["detail"]) for r in b.validation["reasons"]] == [(V.MANIFEST_HASH_MISMATCH, "dataset DS-M has two different anchors")]
    assert not b.published
    seen.add(V.MANIFEST_HASH_MISMATCH)
    assert seen == set(V.BLOCK_CODES) | set(V.WARN_CODES)
    assert set(V.BLOCK_CODES) <= CONTRACT_BLOCK and set(V.WARN_CODES) <= CONTRACT_WARN
    assert V.GAP_REASONS == ("NO_BAR", "HALT", "SUSPENDED", "REMOVED_INVALID", "UNKNOWN")      # contract v1 section 3.2 (HDC1:90)


def test_V02_a_build_with_a_block_is_not_published_and_the_previous_build_stays_current(tmp_path):
    st = new_store(tmp_path)
    ingest(st, archive_a(tmp_path))
    good = build(st)
    assert good.published and B.current(st)["build_hash"] == good.build_hash
    ingest(st, write_archive(tmp_path / "bad", [("x1", T_B, body([bar("SYN:AAA", "2026-01-10", 10.0)]))], anchors=(("DS-X", "c"),)), hour=1)
    bad = build(st, hour=13)
    assert bad.status == B.REFUSED and not bad.published and bad.validation["status"] == V.BLOCK
    assert [(r["code"], r["session"]) for r in bad.validation["reasons"]] == [(V.NON_CALENDAR_SESSION, "2026-01-10")]
    assert B.current(st)["build_hash"] == good.build_hash and bad.previous_build_hash == good.build_hash
    rows = st.rows("builds")
    assert [(r["build_hash"], r["status"]) for r in rows] == [(good.build_hash, B.PUBLISHED), (bad.build_hash, B.REFUSED)]
    assert json.loads(rows[1]["validation_json"])["reasons"][0]["code"] == V.NON_CALENDAR_SESSION             # the record says why


# ============================================================================================================ C01-C02: the calendar port
def test_C01_an_uncovered_date_raises_through_the_port():
    cal = CP.guard(FixtureCalendar())
    assert (cal.covered("2026-03-02"), cal.covered("2026-01-05")) == (False, True)
    assert (cal.is_session("2026-01-05"), cal.is_session("2026-01-03"), cal.is_session("2026-01-19")) == (True, False, False)
    assert cal.sessions("2026-01-16", "2026-01-21") == ["2026-01-16", "2026-01-20", "2026-01-21"]
    assert cal.last_session_closed_by(datetime(2026, 1, 30, 18, 0, tzinfo=UTC)) == "2026-01-30"                   # the early close
    assert cal.last_session_closed_by(datetime(2026, 1, 30, 17, 59, tzinfo=UTC)) == "2026-01-29"
    for call in (lambda: cal.is_session("2026-03-02"), lambda: cal.is_session("2025-12-31"), lambda: cal.sessions("2025-12-31", "2026-01-09"),
                 lambda: cal.sessions("2026-01-05", "2026-03-02"), lambda: cal.last_session_closed_by(datetime(2026, 3, 3, tzinfo=UTC))):
        with pytest.raises(CP.CalendarNotCovered):
            call()

    class Lenient(FixtureCalendar):                                                          # a source that calls every day a session
        def is_session(self, day):
            return True

    with pytest.raises(CP.CalendarNotCovered):
        CP.guard(Lenient()).is_session("2026-03-02")
    with pytest.raises(CP.CalendarPortError):
        CP.guard(object())


def test_C02_a_calendar_change_changes_the_build_hash(tmp_path):
    st = new_store(tmp_path)
    ingest(st, archive_a(tmp_path))
    base, same = build(st), build(st, hour=13)
    resealed = build(st, calendar=FixtureCalendar(salt="the same days, another table file"), hour=14)    # only the sha256 differs
    renamed = build(st, calendar=FixtureCalendar(version="fixture-calendar-v2"), hour=15)
    moved = build(st, calendar=FixtureCalendar(holidays=("2026-01-07", "2026-01-19", "2026-02-16")), hour=16)
    assert base.build_hash == same.build_hash
    assert resealed.content_sha256 == renamed.content_sha256 == base.content_sha256 and resealed.calendar_version == base.calendar_version
    assert len({base.build_hash, resealed.build_hash, renamed.build_hash, moved.build_hash}) == 4
    assert not moved.published and (V.NON_CALENDAR_SESSION, "2026-01-07") in [(r["code"], r["session"]) for r in moved.validation["reasons"]]
    assert len(st.rows("calendar_versions")) == 4


# ============================================================================================================ I01: ingest refuses
def test_I01_a_body_that_is_not_the_format_refuses_the_whole_ingest_and_nothing_is_stored(tmp_path):
    root = write_archive(tmp_path / "mixed", [("ok1", T_A, body([bar("SYN:AAA", "2026-01-05", 10.0)])), ("zz9", T_A, {"format": "other"})])
    st = new_store(tmp_path)
    with pytest.raises(I.IngestRefused, match="zz9"):
        I.ingest(st, A.read_archive(root), run_at=datetime(2026, 2, 1, tzinfo=UTC))
    assert all(st.rows(t) == [] for t in S.TABLES)
    halt = write_archive(tmp_path / "halt", [("h1", T_A, body([{**status_row("SYN:AAA", "2026-01-06", "HALT"), "close": 1.0}]))])
    with pytest.raises(I.IngestRefused, match="carries no price"):
        I.ingest(st, A.read_archive(halt), run_at=datetime(2026, 2, 1, tzinfo=UTC))
    assert all(st.rows(t) == [] for t in S.TABLES)


# ============================================================================================================ X01-X02: no data access, no clock
FORBIDDEN = ("urllib", "http", "requests", "socket", "ssl", "ftplib", "smtplib", "httpx", "aiohttp", "websocket", "websockets", "alpaca",
             "robinhood", "rh_gateway", "broker", "paper", "market_intel", "execution", "autorun", "research_gate")
ALLOWED = {"__future__", "contextlib", "dataclasses", "datetime", "gzip", "hashlib", "json", "math", "pathlib", "re", "sqlite3", "typing",
           "zlib", "history_store", "os"}
MODULES = ["__init__.py", "actions.py", "app_index.py", "archive.py", "boundary.py", "builds.py", "bundle.py", "calendar_port.py", "contract_form.py",
           "factors.py", "increment.py", "ingest.py", "report.py", "store.py", "validate.py", "vendors/__init__.py",
           "vendors/alpaca_basic_daily_v1.py"]   # HDR-4b's twelve package modules (HDR4B-C1) + HDR-4c-A's three (r3 R3-6, R3-6.1)


def imported(tree):
    """Every module a tree imports (a relative import as its dots, a dynamic import as <dynamic import>)."""
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            mods.add("." * n.level + (n.module or ""))
        elif isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) in ("__import__", "import_module"):
            mods.add("<dynamic import>")
    return mods


def refused(mods):
    return sorted(m for m in mods if m.startswith(".") or m == "<dynamic import>" or m.split(".")[0] not in ALLOWED
                  or any(m == f or m.startswith(f + ".") for f in FORBIDDEN))


def package_imports():
    return {p.relative_to(PKG).as_posix(): imported(ast.parse(p.read_text(encoding="utf-8")))                   # HDR-4c-A (r3 R3-6.1): recursive
            for p in sorted(PKG.rglob("*.py")) if "__pycache__" not in p.parts}


def test_X01_no_data_access_the_package_imports_no_network_broker_market_intel_execution_autorun_or_research_gate_module():
    imports = package_imports()
    assert sorted(imports) == MODULES
    assert {name: refused(mods) for name, mods in imports.items()} == {name: [] for name in imports}
    probe = imported(ast.parse("import urllib.request\nfrom market_intel import sources\nfrom market_intel.sources import x\n"
                               "import execution.broker\nfrom autorun import calendar\nimport research_gate\nimport socket\n"
                               "from http import client\nimport requests\n__import__('os')\nfrom . import store\n"))
    assert len(refused(probe)) == len(probe) == 11                                          # the rule catches each kind
    assert VERSION == "history_store_v2"


def test_X02_no_clock_time_enters_only_as_parameters():
    for p in sorted(PKG.glob("*.py")):
        text = p.read_text(encoding="utf-8")
        tree = ast.parse(text)
        attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        assert not attrs & {"now", "utcnow", "today", "time_ns", "monotonic", "perf_counter", "localtime", "gmtime"}, p.name
        assert "time" not in {m.split(".")[0] for m in imported(tree)} and "datetime.now" not in text and "date.today" not in text, p.name
    for fn, arg in ((I.ingest, "run_at"), (B.build, "cutoff"), (B.build, "recorded_at")):
        assert inspect.signature(fn).parameters[arg].default is inspect.Parameter.empty, (fn.__name__, arg)
