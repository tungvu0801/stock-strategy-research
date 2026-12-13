"""
M-P (PAR1_DATA_PACKAGE.md parts 2-5, AC-P2..AC-P5; COORD_792/2 HDR/T3MP-TESTS): tests first for history_store/report.py (coverage, the storage
section and the canonical hdr_quality_report_v1 file), and C-01/C-02 as characterization tests of the existing L3b app index. Synthetic data
only; the fixtures and helpers are those of test_history_store_increment (tests/fixtures/hdr4c_a/par1, checked there by F00).

Q-01 compares the written file byte for byte with Q-GOLD.hdr_quality_report_v1.json, the cross-lane interface Train 2 byte-copies. Its storage
section is an injected, declared value (GOLD_STORAGE): free disk space is machine-dependent, so the golden file cannot hold a measured one;
S-01 measures real files.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from datetime import timedelta
from pathlib import Path

import pytest

import test_history_store_admission as TA
import test_history_store_bundle as TB
import test_history_store_increment as TI
import test_history_store_vendor_alpaca as TV
from history_store import app_index as AI
from history_store import archive as A
from history_store import boundary as BD
from history_store import builds as B
from history_store import bundle as BU
from history_store import contract_form as CF
from history_store import report as REP

UTC = timezone.utc
FORBIDDEN_KEYS = {"open", "high", "low", "close", "volume", "return", "pnl"}
REPORT_ARGS = dict(kind="SYNTHETIC", provider="ALPACA", feed="SINGLE_VENUE:IEX", licence="NOT_CONFIRMED", as_of=TI.CUTOFF)


def gold_storage():
    return REP.storage_section({"archive": 4096, "store": 65536, "bundles": 0, "app_index": 0}, free_bytes=20_000_000_000,
                               min_free_bytes=10_000_000_000)


def built_store(tmp_path, name, cal=None):
    """The fixture ingested into <tmp>/<name>/store.sqlite, built at the cut-off, and closed: (store path, Build)."""
    d = tmp_path / name
    d.mkdir()
    st = TI.store_with(d, name, store_path=d / "store.sqlite")
    b = TI.build_of(st, cal)
    st.close()
    return d / "store.sqlite", b


def report_of(tmp_path, name, out="out", storage=None, events_completeness="COMPLETE", label="PAR1-SYNTHETIC", cal=None):
    path, b = built_store(tmp_path, name, cal)
    return REP.quality_report(path, b.build_hash, cal or TI.calendar(), TI.boundary(), storage=storage or gold_storage(),
                              events_completeness=events_completeness, dataset_label=label, out_dir=tmp_path / out, **REPORT_ARGS), b


def coverage_of(tmp_path, name, cal=None):
    st = TI.store_with(tmp_path, name)
    b = TI.build_of(st)
    sel = B.bound_selection(st, b.build_hash, TI.calendar())
    return REP.coverage(sel, cal or TI.calendar(), TI.boundary()), b


def entry(cov, sym):
    (e,) = [x for x in cov["per_instrument"] + cov["benchmarks"] if x["symbol"] == sym]
    return e


def dump(path):
    con = AI.open_app_index(path)
    try:
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {t: con.execute(f'SELECT * FROM "{t}"').fetchall() for t in tables}
    finally:
        con.close()


def keys_of(obj):
    if isinstance(obj, dict):
        return set(obj) | set().union(*(keys_of(v) for v in obj.values())) if obj else set()
    if isinstance(obj, list):
        return set().union(*(keys_of(v) for v in obj)) if obj else set()
    return set()


# ============================================================================================================ C-01, C-02 (characterization)
def _tb_store(tmp_path):
    t = datetime(2026, 1, 16, 22, 0, tzinfo=UTC)
    root = TB.archive(tmp_path / "a1", [("f1", t, TB.body(TB.rows(TB.AAA, [10.0] * 10) + TB.rows(TB.BBB, [50.0] * 10)))])
    return TB.store_of(tmp_path, "cs", root)


def test_C01_two_reads_of_one_build_return_identical_rows_and_leave_the_index_file_unchanged(tmp_path):
    st = _tb_store(tmp_path)
    b = TB.build(st)
    assert b.published
    out = TB.write(AI.write_app_index, st, b.build_hash, tmp_path / "ix")
    p = Path(out["path"])
    h0 = TI.sha_file(p)
    first, second = dump(p), dump(p)
    assert first and any(first.values()) and first == second
    assert TI.sha_file(p) == h0


def test_C02_a_pointer_switch_names_one_complete_build_and_the_old_build_stays_intact(tmp_path):
    st = _tb_store(tmp_path)
    b1 = TB.build(st)
    root = tmp_path / "ix"
    out1 = TB.write(AI.write_app_index, st, b1.build_hash, root)
    p1 = Path(out1["path"])
    h1, rows1 = TI.sha_file(p1), dump(p1)
    late = datetime(2026, 1, 17, 22, 0, tzinfo=UTC)
    TB.ingest_more(st, TB.archive(tmp_path / "a2", [("f2", late, TB.body(TB.rows(TB.AAA, [10.0] * 9 + [10.5])))]))
    b2 = TB.build(st, hour=13)
    assert b2.published and b2.build_hash != b1.build_hash
    out2 = TB.write(AI.write_app_index, st, b2.build_hash, root)
    pointer = json.loads((root / AI.POINTER).read_bytes())
    assert pointer["build_hash"] == b2.build_hash and pointer["file"] == Path(out2["path"]).name
    assert pointer["file_sha256"] == TI.sha_file(out2["path"])                     # the pointer names one complete file
    assert TI.sha_file(p1) == h1 and dump(p1) == rows1                              # a reader of the old build still sees it whole
    assert not [p.name for p in root.iterdir() if p.name.endswith(".partial")]


# ============================================================================================================ S-01..S-03 (AC-P3)
def test_S01_the_storage_section_counts_the_exact_bytes_of_each_layer_from_its_files(tmp_path):
    sr = tmp_path / "storage_root"
    TI.materialize("arch_d1_d10", sr / "archive")
    st = TI.S.Store(sr / "store.sqlite")
    TI.ingest(st, sr / "archive")
    TI.build_of(st)
    st.close()
    (sr / "bundles" / "b1").mkdir(parents=True)
    (sr / "bundles" / "b1" / "part.json.gz").write_bytes(b"x" * 123)
    (sr / "app_index").mkdir()
    (sr / "app_index" / "i.sqlite").write_bytes(b"y" * 321)
    want = {"archive": sum(p.stat().st_size for p in (sr / "archive").rglob("*") if p.is_file()),
            "store": sum(p.stat().st_size for p in sr.glob("store.sqlite*") if p.is_file()),
            "bundles": 123, "app_index": 321}
    s = REP.measure_storage(sr, min_free_bytes=10, free_bytes=1000)
    assert s == {"bytes": want, "free_bytes": 1000, "min_free_bytes": 10, "state": "OK"}


def test_S02_no_threshold_is_refused_there_is_no_default(tmp_path):
    with pytest.raises(REP.ReportRefused) as e:
        REP.measure_storage(tmp_path, min_free_bytes=None, free_bytes=1000)
    assert e.value.code == REP.MIN_FREE_BYTES_REQUIRED
    with pytest.raises(REP.ReportRefused) as e:
        REP.storage_section(dict.fromkeys(REP.LAYERS, 0), free_bytes=1000, min_free_bytes=None)
    assert e.value.code == REP.MIN_FREE_BYTES_REQUIRED


def test_S03_free_bytes_below_the_threshold_is_LOW_and_the_report_result_is_WARN(tmp_path):
    low = REP.storage_section(dict.fromkeys(REP.LAYERS, 0), free_bytes=5, min_free_bytes=10)
    assert low["state"] == "LOW"
    out, _b = report_of(tmp_path, "arch_d1_d10", storage=low)
    assert out["report"]["result"] == "WARN" and out["report"]["storage"]["state"] == "LOW"


# ============================================================================================================ R-01..R-05 (AC-P4)
def test_R01_the_complete_fixture_has_ratio_1_and_every_number_traces_to_the_build_hash(tmp_path):
    cov, b = coverage_of(tmp_path, "arch_d1_d10")
    assert cov["build_hash"] == b.build_hash and cov["status"] == "COVERED"
    assert (cov["instruments"], cov["expected_sessions"], cov["observed_bars"], cov["ratio"]) == (3, 30, 30, 1.0)
    assert cov == json.loads((TI.FIX / TI.GOLD).read_bytes())["coverage"]


def test_R02_one_NO_BAR_and_one_HALT_are_counted_by_reason_and_the_declared_HALT_leaves_the_ratio_unchanged(tmp_path):
    cov, _b = coverage_of(tmp_path, "arch_gaps")
    a = entry(cov, "AAA")
    assert a["gaps_by_reason"] == {"HALT": 1, "NO_BAR": 1}
    assert (a["expected_sessions"], a["observed_bars"], a["runs_2_or_more"]) == (10, 8, 0)
    assert a["coverage_ratio"] == 8 / 9                       # the HALT is declared: out of the denominator; the NO_BAR is not


def test_R03_a_3_session_gap_is_one_run_of_2_or_more(tmp_path):
    cov, _b = coverage_of(tmp_path, "arch_gaps")
    bb = entry(cov, "BBB")
    assert bb["gaps_by_reason"] == {"NO_BAR": 3} and bb["runs_2_or_more"] == 1
    assert cov["runs_2_or_more"] == 1


def test_R04_a_window_the_calendar_does_not_cover_is_INSUFFICIENT_DATA(tmp_path):
    cov, _b = coverage_of(tmp_path, "arch_d1_d10", cal=TI.calendar("calendar_partial.json"))
    assert cov["status"] == "INSUFFICIENT_DATA"
    assert {e["status"] for e in cov["per_instrument"]} == {"INSUFFICIENT_DATA"}


def test_R05_the_benchmark_SPY_is_reported_in_a_separate_benchmarks_list(tmp_path):
    cov, _b = coverage_of(tmp_path, "arch_d1_d10")
    assert [e["symbol"] for e in cov["benchmarks"]] == ["SPY"]
    assert [e["symbol"] for e in cov["per_instrument"]] == ["AAA", "BBB", "CCC"] and cov["instruments"] == 3


# ============================================================================================================ Q-01..Q-07 (AC-P5)
def test_Q01_the_clean_fixture_is_PASS_and_byte_equal_to_Q_GOLD(tmp_path):
    out, b = report_of(tmp_path, "arch_d1_d10", label="PAR1-SYNTHETIC-D1-D10")
    p = Path(out["path"])
    assert p == tmp_path / "out" / "reports" / f"hdr_quality_report_v1.{b.build_hash}.json"
    assert p.read_bytes() == (TI.FIX / TI.GOLD).read_bytes()
    assert out["sha256"] == TI.sha_file(p) and out["report"]["result"] == "PASS"
    assert {"as_of", "dataset_label"} <= set(out["report"])                       # Train 2 D-BE-7


def test_Q02_a_duplicate_key_is_BLOCK_with_DUPLICATE_KEY_1(tmp_path):
    out, b = report_of(tmp_path, "arch_dup")
    assert b.status == B.REFUSED
    assert out["report"]["result"] == "BLOCK" and out["report"]["findings"]["BLOCK"] == {"DUPLICATE_KEY": 1}


def test_Q03_a_30_percent_jump_with_no_event_is_WARN_with_DAY_JUMP_UNCLASSIFIED_1(tmp_path):
    out, _b = report_of(tmp_path, "arch_jump")
    assert out["report"]["result"] == "WARN" and out["report"]["findings"]["WARN"] == {"DAY_JUMP_UNCLASSIFIED": 1}


def test_Q04_an_unaccounted_split_gives_CORPORATE_ACTION_UNACCOUNTED(tmp_path):
    out, _b = report_of(tmp_path, "arch_split_unaccounted", events_completeness="PARTIAL")
    f = out["report"]["findings"]
    assert f["corporate_actions"] == {"CORPORATE_ACTION_UNACCOUNTED": 4}             # every written instrument (actions.py:5, :78-79)
    assert f["WARN"] == {"DAY_JUMP_UNCLASSIFIED": 1} and out["report"]["result"] == "WARN"


def test_Q05_the_report_carries_no_bar_or_performance_value_key(tmp_path):
    out, _b = report_of(tmp_path, "arch_d1_d10")
    assert not keys_of(out["report"]) & FORBIDDEN_KEYS
    assert not keys_of(json.loads(Path(out["path"]).read_bytes())) & FORBIDDEN_KEYS


def test_Q06_the_inputs_are_read_only_their_sha256_is_unchanged_and_sqlite_is_opened_with_mode_ro(tmp_path, monkeypatch):
    path, b = built_store(tmp_path, "arch_d1_d10")
    before = {p.name: TI.sha_file(p) for p in path.parent.glob("store.sqlite*")}
    calls, real_connect = [], sqlite3.connect

    def recording_connect(database, *args, **kwargs):                                # M-1 (b): every connection the report opens
        calls.append((str(database), kwargs.get("uri", False)))
        return real_connect(database, *args, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(sqlite3, "connect", recording_connect)
        REP.quality_report(path, b.build_hash, TI.calendar(), TI.boundary(), storage=gold_storage(), events_completeness="COMPLETE",
                           dataset_label="PAR1-SYNTHETIC", out_dir=tmp_path / "out", **REPORT_ARGS)
    assert {p.name: TI.sha_file(p) for p in path.parent.glob("store.sqlite*")} == before            # no change, no -wal/-shm created
    assert calls and all(db.startswith("file:") and "mode=ro" in db and uri is True for db, uri in calls), calls
    src = (TI.ROOT / "history_store" / "report.py").read_text(encoding="utf-8")
    connects = [ln for ln in src.splitlines() if "sqlite3.connect(" in ln]
    assert connects and all("mode=ro" in ln and "uri=True" in ln for ln in connects)                # M-1 (a): non-vacuous


def test_Q07_two_runs_give_identical_bytes(tmp_path):
    out1, _b = report_of(tmp_path, "arch_d1_d10", out="o1")
    path = tmp_path / "arch_d1_d10" / "store.sqlite"
    out2 = REP.quality_report(path, out1["report"]["build_hash"], TI.calendar(), TI.boundary(), storage=gold_storage(),
                              events_completeness="COMPLETE", dataset_label="PAR1-SYNTHETIC", out_dir=tmp_path / "o2", **REPORT_ARGS)
    assert Path(out1["path"]).read_bytes() == Path(out2["path"]).read_bytes()


# ============================================================================================================ helpers of L-3 .. L-5 (TRAIN3_TASK.md 5.3, COORD_814/3)
IEX = REPORT_ARGS["feed"]
RETRIEVED = datetime(2026, 1, 16, 22, 0, tzinfo=UTC)
TEN = TI.calendar().sessions("2026-01-05", "2026-01-16")


def closes(base, days=TEN):
    return [(d, base + 0.25 * (k % 2)) for k, d in enumerate(days)]


def own_store(tmp_path, *series, cutoff=TI.CUTOFF, provider="ALPACA"):
    """A store of one fetch per `series` ({symbol: [(session, close)]}), all retrieved at one instant, built at `cutoff`: (store path, Build)."""
    path = tmp_path / "own.sqlite"
    st = TI.S.Store(path)
    if series:
        fetches = [(f"own-{n}", RETRIEVED, TI.body_of({"series": s, "status_rows": [], "feed": IEX, "events": []})) for n, s in enumerate(series)]
        TI.ingest(st, TB.archive(tmp_path / "own-archive", fetches, provider=provider))
    b = TI.build_of(st, cutoff=cutoff)
    st.close()
    return path, b


def report_on(tmp_path, path, b, cal=None, boundary=None, **over):
    args = {**REPORT_ARGS, "storage": gold_storage(), "events_completeness": "COMPLETE", "dataset_label": "T3-SYNTHETIC", "out_dir": tmp_path / "out",
            **over}
    return REP.quality_report(path, b.build_hash, cal or TI.calendar(), boundary or TI.boundary(), **args)


def refused(tmp_path, code, *args, **kw):
    """The report is refused with `code` and nothing is written."""
    with pytest.raises(REP.ReportRefused) as e:
        report_on(tmp_path, *args, **kw)
    assert e.value.code == code, (e.value.code, e.value.detail)
    assert not (tmp_path / "out").exists()


# ============================================================================================================ L-3: no data is INSUFFICIENT_DATA
@pytest.mark.parametrize("day, sessions", [(5, 1), (9, 5)], ids=["one-closed-session", "several"])
def test_L3a_an_empty_build_is_INSUFFICIENT_DATA(tmp_path, day, sessions):
    path, b = own_store(tmp_path, cutoff=datetime(2026, 1, day, 22, 0, tzinfo=UTC))
    assert b.published
    rep = report_on(tmp_path, path, b)["report"]
    assert (rep["coverage"]["expected_sessions"], rep["coverage"]["observed_bars"]) == (3 * sessions, 0)
    assert rep["findings"]["BLOCK"] == {} and rep["result"] == "INSUFFICIENT_DATA"


def test_L3b_a_universe_with_no_bar_beside_a_benchmark_with_bars_is_INSUFFICIENT_DATA(tmp_path):
    path, b = own_store(tmp_path, {"SPY": closes(400.0)})
    rep = report_on(tmp_path, path, b)["report"]
    assert entry(rep["coverage"], "SPY")["observed_bars"] == 10 and rep["coverage"]["observed_bars"] == 0
    assert rep["result"] == "INSUFFICIENT_DATA"


def test_L3c_a_BLOCK_finding_still_wins_over_no_data(tmp_path):
    path, b = own_store(tmp_path, {"AAA": [("2026-01-05", 10.0)]}, {"AAA": [("2026-01-05", 10.25)]})       # one key, two contents at one time
    rep = report_on(tmp_path, path, b)["report"]
    assert b.status == B.REFUSED and rep["coverage"]["observed_bars"] == 0
    assert rep["findings"]["BLOCK"] == {"DUPLICATE_KEY": 1} and rep["result"] == "BLOCK"


def test_L3d_a_single_gap_still_gives_PASS(tmp_path):
    path, b = own_store(tmp_path, {"AAA": closes(10.0, TEN[:4] + TEN[5:]), "BBB": closes(50.0), "CCC": closes(20.0), "SPY": closes(400.0)})
    rep = report_on(tmp_path, path, b)["report"]
    assert entry(rep["coverage"], "AAA")["gaps_by_reason"] == {"NO_BAR": 1} and rep["coverage"]["ratio"] == 29 / 30
    assert rep["result"] == "PASS"


# ============================================================================================================ L-4: an output refusal that stands
REFUSAL_CODES = ("TOTAL_RETURN_SCOPE_INVALID", "BENCHMARK_FACTOR_STEP_MISMATCH")
AT_2020 = datetime(2020, 1, 4, tzinfo=UTC)


class Bounded:
    """A bounded store with one PUBLISHED build (the synthetic pages of test_history_store_vendor_alpaca), the rows its bundle writes leave in
    build_outputs, and its quality reports."""

    def __init__(self, tmp_path):
        self.tmp, self.n = tmp_path, 0
        self.st, self.build, self.bpath, self.bsha = TA.historical(tmp_path, write=False)
        self.licence = TA.licence(tmp_path)

    def refuse(self, code, *, kind="BUNDLE", feed="CONSOLIDATED", build_hash=None):
        """The row a writer records when it refuses the series with `code`."""
        CF.refused(self.st, CF.OutputRefused(code), kind=kind, build_hash=build_hash or self.build.build_hash, provider="ALPACA", feed=feed,
                   recorded_at=A.utc_text(TV.RUN))

    def write(self, want, kind="HISTORICAL", pin=None):
        """A real bundle write of the series, which must end (status, reason) == want."""
        self.n += 1
        args = dict(provider="ALPACA", feed="CONSOLIDATED", contract=TB.CONTRACT, calendar=TV.PORT, events_completeness="NONE", recorded_at=TV.RUN,
                    kind=kind)
        if kind == "HISTORICAL":
            args.update(boundary=self.bpath, boundary_sha256=self.bsha, licence_record=self.licence[0], licence_sha256=pin or self.licence[1])
        out = BU.write_bundle(self.st, self.build.build_hash, self.tmp / f"bundle-{self.n}", **args)
        assert (out["status"], out["reason"]) == want, out

    def unrelated_refusal(self):
        self.write(("REFUSED", "LICENCE_RECORD_PIN_MISMATCH"), pin="0" * 64)

    def report(self, kind):
        out = report_on(self.tmp, self.st.path, self.build, TV.PORT, BD.load(self.bpath, self.bsha), kind=kind, feed="CONSOLIDATED",
                        events_completeness="NONE", as_of=AT_2020)
        return out["report"]["findings"]["BLOCK"], out["report"]["result"]


@pytest.mark.parametrize("kind", ["SYNTHETIC", "HISTORICAL"])
@pytest.mark.parametrize("code", REFUSAL_CODES)
def test_L4a_a_later_unrelated_refusal_does_not_hide_the_output_refusal(tmp_path, code, kind):
    h = Bounded(tmp_path)
    h.refuse(code)
    assert h.report(kind) == ({code: 1}, "BLOCK")
    h.unrelated_refusal()
    assert h.report(kind) == ({code: 1}, "BLOCK")


def test_L4b_a_later_WRITTEN_row_clears_the_refusal_for_a_SYNTHETIC_report(tmp_path):
    h = Bounded(tmp_path)
    h.refuse(REFUSAL_CODES[0])
    h.write(("WRITTEN", None))
    block, result = h.report("SYNTHETIC")
    assert block == {} and result != "BLOCK"
    h.unrelated_refusal()                                                                # nothing stands any more, so nothing comes back
    block, result = h.report("SYNTHETIC")
    assert block == {} and result != "BLOCK"


@pytest.mark.parametrize("written", ["HISTORICAL", "SYNTHETIC"])
@pytest.mark.parametrize("code", REFUSAL_CODES)
def test_L4c_a_later_WRITTEN_row_never_clears_the_refusal_for_a_HISTORICAL_report(tmp_path, code, written):
    h = Bounded(tmp_path)
    h.refuse(code)
    h.write(("WRITTEN", None), kind=written)
    assert h.report("HISTORICAL") == ({code: 1}, "BLOCK")


@pytest.mark.parametrize("kind", ["SYNTHETIC", "HISTORICAL"])
def test_L4d_a_refusal_after_a_WRITTEN_row_stands_for_both_kinds(tmp_path, kind):
    h = Bounded(tmp_path)
    h.write(("WRITTEN", None))
    h.refuse(REFUSAL_CODES[0])
    assert h.report(kind) == ({REFUSAL_CODES[0]: 1}, "BLOCK")


@pytest.mark.parametrize("kind", ["SYNTHETIC", "HISTORICAL"])
def test_L4e_only_the_series_own_bundle_rows_count(tmp_path, kind):
    h = Bounded(tmp_path)
    h.refuse(REFUSAL_CODES[0], feed="SINGLE_VENUE:IEX")                                 # another feed
    h.refuse(REFUSAL_CODES[0], build_hash="0" * 64)                                     # another build
    h.refuse(REFUSAL_CODES[0], kind="APP_INDEX")                                        # no bundle write
    h.unrelated_refusal()                                                               # another reason
    block, result = h.report(kind)
    assert block == {} and result != "BLOCK"


def test_L4f_the_module_text_states_that_a_build_without_a_bundle_write_is_not_evaluated():
    assert "a build without a bundle write is not evaluated" in " ".join(REP.__doc__.split())


# ============================================================================================================ L-5: the caller's labels are checked
def test_L5a_HISTORICAL_is_refused_for_a_store_that_is_not_bounded_by_the_boundary(tmp_path):
    path, b = built_store(tmp_path, "arch_d1_d10")
    refused(tmp_path, "BOUNDARY_STORE_MISMATCH", path, b, kind="HISTORICAL")


def test_L5b_a_provider_other_than_the_boundarys_is_refused(tmp_path):
    path, b = own_store(tmp_path, {"AAA": closes(10.0)}, provider="OTHER")               # the store and the caller agree; the boundary says ALPACA
    refused(tmp_path, "BOUNDARY_PROVIDER", path, b, provider="OTHER")


def test_L5c_an_as_of_before_the_builds_cut_off_is_refused_and_the_cut_off_itself_is_not(tmp_path):
    path, b = built_store(tmp_path, "arch_d1_d10")
    refused(tmp_path, "AS_OF_BEFORE_CUTOFF", path, b, as_of=TI.CUTOFF - timedelta(microseconds=1))
    assert report_on(tmp_path, path, b, as_of=TI.CUTOFF)["report"]["result"] == "PASS"


def test_L5d_CONFIRMED_without_a_licence_record_is_refused(tmp_path):
    path, b = built_store(tmp_path, "arch_d1_d10")
    refused(tmp_path, "LICENCE_RECORD_REQUIRED", path, b, licence="CONFIRMED")


@pytest.mark.parametrize("over, pin, code", [
    ({}, "0" * 64, "LICENCE_RECORD_PIN_MISMATCH"),
    ({"t2_non_professional": "NO"}, None, "LICENCE_RECORD_INCONSISTENT"),
    ({"t2_non_professional": "NO", "personal_research_use": "NOT_PERMITTED"}, None, "LICENCE_RECORD_NOT_CONFIRMED"),
], ids=["wrong-pin", "inconsistent", "not-confirmed"])
def test_L5e_CONFIRMED_with_a_record_that_is_not_accepted_as_CONFIRMED_is_refused(tmp_path, over, pin, code):
    path, b = built_store(tmp_path, "arch_d1_d10")
    record, sha = TA.licence(tmp_path, **over)
    refused(tmp_path, code, path, b, licence="CONFIRMED", licence_record=record, licence_sha256=pin or sha)


def test_L5f_CONFIRMED_with_an_accepted_made_up_record_is_written(tmp_path):
    path, b = built_store(tmp_path, "arch_d1_d10")
    record, sha = TA.licence(tmp_path)
    rep = report_on(tmp_path, path, b, licence="CONFIRMED", licence_record=record, licence_sha256=sha)["report"]
    assert rep["licence"] == {"personal_research_use": "CONFIRMED"} and rep["result"] == "PASS"
