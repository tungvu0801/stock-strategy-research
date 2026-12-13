"""
HDR-4c-A: the V-tests of the Alpaca Basic daily-bar adapter (L2), the pinned boundary at ingest, the bounded store and the quarantine writer
(HDR-4c specification chain r2 section 7.2, r3 R3-9, r4 R4-9, r5 R5-3 / R5-4 / R5-9, r6 R6-5). Offline: every response is hand-written JSON in
the shape of r2 section 3.1 with invented symbols (ZZA, ZZB; SPY as the benchmark id form only) on contract-calendar sessions of December
2019. Nothing here fetches, and no real data is read.
"""
from __future__ import annotations

import gzip
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import test_history_store_bundle as TB
from history_store import archive as A
from history_store import boundary as BD
from history_store import builds as B
from history_store import bundle as BU
from history_store import ingest as I
from history_store import store as S
from history_store import vendors as VN

UTC = timezone.utc
PORT = TB.PORT
FIRST, LAST = "2019-12-23", "2019-12-31"
SESSIONS = ("2019-12-23", "2019-12-24", "2019-12-26", "2019-12-27", "2019-12-30", "2019-12-31")
TEMPLATE = "adjustment=raw&end=2019-12-31T23:59:59Z&feed=sip&limit=10000&sort=asc&start=2019-12-23T00:00:00Z&symbols={SYMBOLS}&timeframe=1Day"
RECORDS_TEMPLATE = "end=2019-12-31&start=2019-12-23&symbols=SPY&types=cash_dividend,split"
RECORDS_ENDPOINT = "/records/synthetic"
RUN = datetime(2020, 1, 3, 12, 0, tzinfo=UTC)
LATE = datetime(2020, 1, 2, 23, 0, tzinfo=UTC)                       # every page retrieved after the window


# ============================================================================================================ fixtures
def boundary_doc(storage_root, **over) -> dict:
    doc = {"boundary_id": "TEST-BND", "provider": "ALPACA", "endpoint": "/v2/stocks/bars", "query_template": TEMPLATE,
           "page_token_rule": "appended as &page_token=<token> on continuation pages only", "universe_symbols": ["ZZA", "ZZB"],
           "benchmark_symbols": ["SPY"], "first_session": FIRST, "last_session": LAST, "protected_after": LAST, "storage_root": str(storage_root),
           "records": {"endpoint": RECORDS_ENDPOINT, "query_template": RECORDS_TEMPLATE, "symbols": ["SPY"], "first_session": FIRST,
                       "last_session": LAST}}
    doc.update(over)
    return {k: v for k, v in doc.items() if v is not None}


def write_boundary(tmp_path, storage_root, name="boundary.json", **over):
    p = Path(tmp_path) / name
    raw = json.dumps(boundary_doc(storage_root, **over), sort_keys=True, separators=(",", ":")).encode("utf-8")
    p.write_bytes(raw)
    return p, hashlib.sha256(raw).hexdigest()


def endpoint(symbols="ZZA,ZZB,SPY", token=None, template=TEMPLATE, path="/v2/stocks/bars"):
    return f"{path}?{template.replace('{SYMBOLS}', symbols)}" + (f"&page_token={token}" if token else "")


def rec_endpoint(token=None):
    return f"{RECORDS_ENDPOINT}?{RECORDS_TEMPLATE}" + (f"&page_token={token}" if token else "")


def stamp(day: str) -> str:
    return f"{day}T05:00:00Z"                                         # New York midnight in December (EST) expressed in UTC


def alpaca(token=None, **series) -> dict:
    """{"bars": {SYM: [{t, o, h, l, c, v, n, vw}]}, "next_page_token"}; series: SYM=[(day, close)] or [(day, o, h, l, c, v)]."""
    out = {}
    for sym, rows in series.items():
        out[sym] = []
        for r in rows:
            day, o, h, lo, c, v = (r[0], r[1], r[1] + 0.5, r[1] - 0.5, r[1], 1000) if len(r) == 2 else r
            out[sym].append({"t": stamp(day), "o": o, "h": h, "l": lo, "c": c, "v": v, "n": 7, "vw": c})
    return {"bars": out, "next_page_token": token}


def arch(root, fetches, anchors=(("DS-V", "v"),)):
    """The raw-archive layout; fetches: (fetch_id, retrieved_at, body dict, endpoint, provider)."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for fid, t, b, ep, provider in fetches:
        raw = json.dumps(b, sort_keys=True).encode("utf-8")
        rel = f"{t.astimezone(UTC):%Y-%m-%d}/{fid}.json.gz"
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(gzip.compress(raw, mtime=0))
        line = {"fetch_id": fid, "path": rel, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "provider": provider, "endpoint": ep,
                "retrieved_at": t.astimezone(UTC).isoformat(timespec="microseconds")}
        with (root / "manifest.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, sort_keys=True) + "\n")
    with (root / "anchors.jsonl").open("a", encoding="utf-8") as f:
        for did, h in anchors:
            f.write(json.dumps({"dataset_id": did, "content_sha256": h * 64, "records_sha256": h * 64, "metadata_sha256": h * 64,
                                "status": "SEALED", "sealed_at": "2020-01-03T00:00:00.000000+00:00"}, sort_keys=True) + "\n")
    return root


def page(fid="p1", t=LATE, token=None, ep=None, provider="ALPACA", **series):
    return fid, t, alpaca(token, **series), ep or endpoint(), provider


def v1_body(bars=(), events=(), feed="CONSOLIDATED"):
    return {"format": "history_store_body_v1", "feed": feed, "bars": list(bars), "events": list(events)}


def records(fid="r1", t=LATE, events=(), bars=(), provider="ALPACA", ep=None):
    return fid, t, v1_body(bars, events), ep or rec_endpoint(), provider


def iid(sym):
    return f"TEST-BND:{sym}:{FIRST}"


def spy_event(typ, session, peid, **fields):
    return {"instrument_id": iid("SPY"), "type": typ, "effective_session": session, "provider_event_id": peid, "fields": fields}


GOOD = dict(ZZA=[(s, 10.0 + k) for k, s in enumerate(SESSIONS)], ZZB=[(s, 20.0 + k) for k, s in enumerate(SESSIONS)],
            SPY=[(s, 300.0 + k) for k, s in enumerate(SESSIONS)])


def setup(tmp_path, fetches, name="v", store_bounded=True, **bover):
    root = tmp_path / f"{name}-root"
    arch(root, fetches)
    bpath, bsha = write_boundary(tmp_path, root, name=f"{name}-boundary.json", **bover)
    st = S.Store(tmp_path / f"{name}.sqlite", boundary=bpath if store_bounded else None, boundary_sha256=bsha if store_bounded else None)
    return st, root, bpath, bsha


def go(st, root, bpath, bsha, run_at=RUN):
    return I.ingest(st, A.read_archive(root), run_at=run_at, boundary=bpath, boundary_sha256=bsha, calendar=PORT)


def refused(fn, code):
    with pytest.raises(I.IngestRefused) as e:
        fn()
    assert e.value.code == code, (e.value.code, str(e.value))
    return e.value


def nothing_stored(st):
    return all(not st.rows(t) for t in ("bars", "events", "bar_observations", "event_observations", "ingest_runs", "instruments"))


def qlines(root):
    p = Path(root) / "quarantine.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


# ============================================================================================================ V01 - V08 (r2 section 7.2)
def test_V01_one_raw_page_normalizes_to_the_exact_body_and_twice_gives_identical_bytes(tmp_path):
    root = arch(tmp_path / "r", [page(ZZA=[("2019-12-23", 10.0, 10.5, 9.5, 10.25, 1200)], SPY=[("2019-12-24", 300.0)])])
    bpath, bsha = write_boundary(tmp_path, tmp_path / "r")
    b = BD.load(bpath, bsha)
    f = A.read_archive(root).fetches[0]
    out = VN.normalize(f, b, PORT)
    assert out == VN.normalize(f, b, PORT)
    assert json.loads(out) == {"format": "history_store_body_v1", "feed": "CONSOLIDATED", "events": [], "bars": [   # the response's own order
        {"instrument_id": "TEST-BND:SPY:2019-12-23", "symbol": "SPY", "session": "2019-12-24", "status": "BAR", "open": 300.0, "high": 300.5,
         "low": 299.5, "close": 300.0, "volume": 1000},
        {"instrument_id": "TEST-BND:ZZA:2019-12-23", "symbol": "ZZA", "session": "2019-12-23", "status": "BAR", "open": 10.0, "high": 10.5,
         "low": 9.5, "close": 10.25, "volume": 1200}]}
    assert out == S.canonical(json.loads(out)).encode("utf-8")
    assert VN.ADAPTERS == {("ALPACA", "stocks_bars"): VN.alpaca_basic_daily_v1}


def test_V02_pagination_gives_every_bar_once_in_order(tmp_path):
    st, root, bpath, bsha = setup(tmp_path, [page("p1", token="tok1", ZZA=[(s, 10.0) for s in SESSIONS[:3]]),
                                             page("p2", ep=endpoint(token="tok1"), ZZA=[(s, 11.0) for s in SESSIONS[3:]])])
    counts = go(st, root, bpath, bsha)
    assert counts["bars_inserted"] == 6 and counts["bars_duplicate"] == 0
    assert [r["session"] for r in st.rows("bars")] == list(SESSIONS)


@pytest.mark.parametrize("series, ep, code", [
    (dict(ZZC=[("2019-12-23", 1.0)]), None, "BOUNDARY_SYMBOL"),
    (dict(ZZA=[("2020-01-02", 1.0)]), None, "BOUNDARY_AFTER_END"),
    (dict(ZZA=[("2019-12-20", 1.0)]), None, "BOUNDARY_BEFORE_START"),
    (dict(ZZA=[("2019-12-25", 1.0)]), None, "NOT_A_SESSION"),
    (dict(ZZA=[("2019-12-23", 1.0)]), endpoint(template=TEMPLATE.replace("timeframe=1Day", "timeframe=1Hour")), "BOUNDARY_PARAMETER"),
    (dict(ZZA=[("2019-12-23", 1.0)]), endpoint(template=TEMPLATE.replace("feed=sip", "feed=iex")), "BOUNDARY_PARAMETER"),
    (dict(ZZA=[("2019-12-23", 1.0)]), endpoint(symbols="ZZB,ZZA"), "BOUNDARY_PARAMETER"),
])
def test_V03_the_boundary_refuses_the_whole_ingest_and_the_store_holds_nothing(tmp_path, series, ep, code):
    st, root, bpath, bsha = setup(tmp_path, [page("ok", ZZB=[(s, 5.0) for s in SESSIONS]), page("bad", ep=ep, **series)])
    refused(lambda: go(st, root, bpath, bsha), code)
    assert nothing_stored(st)


def test_V04_an_unknown_response_shape_refuses_ALPACA_SHAPE(tmp_path):
    for n, b in enumerate(({"bars": [], "next_page_token": None}, {"bars": {"ZZA": [{"t": stamp(FIRST), "o": 1}]}, "next_page_token": None},
                           {"bars": {"ZZA": []}}, {"bars": {"ZZA": [{"t": "2019-12-23T12:00:00Z", "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}]},
                                                   "next_page_token": None},
                           {"bars": {"ZZA": [{"t": stamp(FIRST), "o": "1", "h": 1, "l": 1, "c": 1, "v": 1}]}, "next_page_token": None})):
        st, root, bpath, bsha = setup(tmp_path, [("x", LATE, b, endpoint(), "ALPACA")], name=f"v4-{n}")
        refused(lambda: go(st, root, bpath, bsha), "ALPACA_SHAPE")
        assert nothing_stored(st)


def test_V05_a_split_adjusted_pass_is_refused_there_is_no_provider_series_in_HDR4cA(tmp_path):
    st, root, bpath, bsha = setup(tmp_path, [page(ep=endpoint(template=TEMPLATE.replace("adjustment=raw", "adjustment=split")),
                                                  ZZA=[(s, 1.0) for s in SESSIONS])])
    refused(lambda: go(st, root, bpath, bsha), "BOUNDARY_PARAMETER")
    assert nothing_stored(st)


def test_V06_a_registered_providers_body_without_a_boundary_refuses(tmp_path):
    st, root, _bpath, _bsha = setup(tmp_path, [page(**GOOD)], store_bounded=False)
    refused(lambda: I.ingest(st, A.read_archive(root), run_at=RUN), "BOUNDARY_REQUIRED")
    assert nothing_stored(st)


def test_V07_look_ahead_a_build_as_known_at_T_excludes_a_bar_whose_close_is_after_T(tmp_path):
    early = datetime(2019, 12, 24, 17, 0, tzinfo=UTC)                 # before the 2019-12-24 early close (18:00Z)
    st, root, bpath, bsha = setup(tmp_path, [page("p1", t=early, ZZA=[("2019-12-23", 10.0), ("2019-12-24", 10.5)])])
    go(st, root, bpath, bsha)
    close = PORT.close_utc("2019-12-24")
    assert close == datetime(2019, 12, 24, 18, 0, tzinfo=UTC)
    before = B.build(st, cutoff=close.replace(minute=0, hour=17, second=30), calendar=PORT, recorded_at=RUN, boundary=bpath, boundary_sha256=bsha)
    at = B.build(st, cutoff=close, calendar=PORT, recorded_at=RUN, boundary=bpath, boundary_sha256=bsha)
    assert [b["session"] for b in before.validation["bars"]] == ["2019-12-23"]
    assert [b["session"] for b in at.validation["bars"]] == ["2019-12-23", "2019-12-24"]


def test_V08_byte_identical_re_run_in_either_ingest_order(tmp_path):
    pages = {"p1": (page("p1", token="t", ZZA=[(s, 10.0) for s in SESSIONS[:3]], SPY=[(s, 300.0) for s in SESSIONS[:3]]), (("DS-1", "a"),)),
             "p2": (page("p2", ep=endpoint(token="t"), t=datetime(2020, 1, 2, 23, 30, tzinfo=UTC), ZZA=[(s, 11.0) for s in SESSIONS[3:]],
                         SPY=[(s, 301.0) for s in SESSIONS[3:]]), (("DS-2", "b"),))}
    import shutil
    outs = []
    root = tmp_path / "root"                                             # one storage_root path, so one boundary for every order
    bpath, bsha = write_boundary(tmp_path, root, name="v8-b.json")
    for name, order in (("o1", ("p1", "p2")), ("o2", ("p2", "p1")), ("o3", ("p1", "p2"))):
        if root.exists():
            shutil.move(str(root), str(tmp_path / f"{name}-previous"))   # a fresh archive at the same storage_root, grown page by page
        st = S.Store(tmp_path / f"{name}.sqlite", boundary=bpath, boundary_sha256=bsha)
        for k, key in enumerate(order):
            fetch, anchors = pages[key]
            arch(root, [fetch], anchors=anchors)
            go(st, root, bpath, bsha, run_at=datetime(2020, 1, 3, k, tzinfo=UTC))
        b = B.build(st, cutoff=datetime(2020, 1, 4, tzinfo=UTC), calendar=PORT, recorded_at=RUN, boundary=bpath, boundary_sha256=bsha)
        out = BU.write_bundle(st, b.build_hash, tmp_path / f"{name}-out", provider="ALPACA", feed="CONSOLIDATED", contract=TB.CONTRACT,
                              calendar=PORT, events_completeness="NONE", recorded_at=RUN)
        assert out["status"] == "WRITTEN", out
        outs.append({k: v for k, v in TB.tree(out["path"]).items()})
    assert outs[0] == outs[1] == outs[2]


# ============================================================================================================ V09 - V12 (r3 R3-9)
def test_V09_an_archive_endpoint_off_the_template_is_quarantined_a_root_off_storage_root_is_refused_without_a_line(tmp_path):
    st, root, bpath, bsha = setup(tmp_path, [page(ep="/v2/stocks/bars?symbols=ZZA&timeframe=1Day", ZZA=[(FIRST, 1.0)])])
    before = TB.tree(root)
    e = refused(lambda: go(st, root, bpath, bsha), "BOUNDARY_PARAMETER")
    assert nothing_stored(st) and e.code == "BOUNDARY_PARAMETER"
    lines = qlines(root)
    assert [(q["fetch_id"], q["reason"], q["layer"]) for q in lines] == [("p1", "BOUNDARY_PARAMETER", "L1")]
    assert {k: v for k, v in TB.tree(root).items() if k != "quarantine.jsonl"} == before
    other = arch(tmp_path / "elsewhere", [page(**GOOD)])
    st2 = S.Store(tmp_path / "v9b.sqlite", boundary=bpath, boundary_sha256=bsha)
    refused(lambda: go(st2, other, bpath, bsha), "BOUNDARY_STORAGE_ROOT")
    assert nothing_stored(st2) and not qlines(other) and len(qlines(root)) == 1


def test_V10_a_v1_body_under_the_boundary_carrying_a_bar_after_last_session_is_refused(tmp_path):
    bar = {"instrument_id": iid("SPY"), "symbol": "SPY", "session": "2020-01-02", "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1}
    st, root, bpath, bsha = setup(tmp_path, [records(bars=[bar])])
    refused(lambda: go(st, root, bpath, bsha), "BOUNDARY_AFTER_END")
    assert nothing_stored(st)
    st2, root2, b2, s2 = setup(tmp_path, [records(provider="SYN")], name="v10b")
    refused(lambda: go(st2, root2, b2, s2), "BOUNDARY_PROVIDER")


def test_V11_a_boundary_file_that_does_not_hash_to_the_pin_is_refused_with_no_line(tmp_path):
    st, root, bpath, bsha = setup(tmp_path, [page(**GOOD)])
    refused(lambda: go(st, root, bpath, "0" * 64), "BOUNDARY_PIN_MISMATCH")
    with pytest.raises(BD.BoundaryRefused) as e:
        BD.load(bpath, "f" * 64)
    assert e.value.code == "BOUNDARY_PIN_MISMATCH" and nothing_stored(st) and not qlines(root)
    with pytest.raises(BD.BoundaryRefused):
        S.Store(tmp_path / "v11b.sqlite", boundary=bpath, boundary_sha256="0" * 64)
    assert not (tmp_path / "v11b.sqlite").exists()


def test_V12_a_build_over_an_observation_of_another_run_boundary_is_refused(tmp_path):
    st, root, bpath, bsha = setup(tmp_path, [page(**GOOD)])
    go(st, root, bpath, bsha)
    con = st.connection
    for (name,) in list(con.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND name LIKE '%_boundary_run'")):
        con.execute(f"DROP TRIGGER {name}")                          # the named residual (r5 R5-3): a session of the same account drops triggers
    row = dict(st.rows("bar_observations")[0], observation_seq=None, run_id="FOREIGN", fetch_id="foreign")
    del row["observation_seq"]
    st.insert("bar_observations", row)
    with pytest.raises(BD.BoundaryRefused) as e:
        B.build(st, cutoff=RUN, calendar=PORT, recorded_at=RUN, boundary=bpath, boundary_sha256=bsha)
    assert e.value.code == "BUILD_UNBOUNDED_OBSERVATION"


# ============================================================================================================ V13 - V18 (r4 R4-9, r5, r6)
def test_V13_a_bounded_store_requires_its_boundary(tmp_path):
    st, root, bpath, bsha = setup(tmp_path, [page(**GOOD)])
    refused(lambda: I.ingest(st, A.read_archive(root), run_at=RUN, calendar=PORT), "BOUNDARY_REQUIRED")
    other, osha = write_boundary(tmp_path, root, name="other.json", boundary_id="OTHER")
    refused(lambda: go(st, root, other, osha), "BOUNDARY_STORE_MISMATCH")
    unbounded = S.Store(tmp_path / "plain.sqlite")
    refused(lambda: go(unbounded, root, bpath, bsha), "BOUNDARY_STORE_MISMATCH")
    assert nothing_stored(st) and nothing_stored(unbounded) and not qlines(root)


def test_V14_a_build_or_a_historical_write_over_a_store_without_that_boundary_is_refused(tmp_path):
    st, root, bpath, bsha = setup(tmp_path, [page(**GOOD)])
    go(st, root, bpath, bsha)
    other, osha = write_boundary(tmp_path, root, name="other.json", boundary_id="OTHER")
    for b, s in ((other, osha),):
        with pytest.raises(BD.BoundaryRefused) as e:
            B.build(st, cutoff=RUN, calendar=PORT, recorded_at=RUN, boundary=b, boundary_sha256=s)
        assert e.value.code == "BUILD_UNBOUNDED_STORE"
    plain = S.Store(tmp_path / "plain.sqlite")
    with pytest.raises(BD.BoundaryRefused) as e:
        B.build(plain, cutoff=RUN, calendar=PORT, recorded_at=RUN, boundary=bpath, boundary_sha256=bsha)
    assert e.value.code == "BUILD_UNBOUNDED_STORE"
    with pytest.raises(BD.BoundaryRefused) as e:
        B.build(st, cutoff=RUN, calendar=PORT, recorded_at=RUN)
    assert e.value.code == "BOUNDARY_REQUIRED"


def test_V15_quarantine_is_written_for_archive_content_only_and_never_moves_the_archive(tmp_path):
    st, root, bpath, bsha = setup(tmp_path, [page("bad", ZZA=[("2020-01-02", 1.0)])])
    before = TB.tree(root)
    refused(lambda: go(st, root, bpath, bsha), "BOUNDARY_AFTER_END")
    q = qlines(root)
    sha = hashlib.sha256((root / A.read_archive(root).fetches[0].path).read_bytes()).hexdigest()
    assert q == [{"archive_sha256": sha, "boundary_sha256": bsha, "fetch_id": "bad", "layer": "INGEST", "reason": "BOUNDARY_AFTER_END"}]
    assert (root / "quarantine.jsonl").read_text(encoding="utf-8") == S.canonical(q[0]) + "\n"
    assert {k: v for k, v in TB.tree(root).items() if k != "quarantine.jsonl"} == before and nothing_stored(st)
    assert not (root / "quarantine.jsonl.tmp").exists()
    # (c) a caller or boundary-file fault writes no line, and a later correct ingest of that fetch id proceeds
    st2, root2, b2, s2 = setup(tmp_path, [page("good", **GOOD)], name="v15c")
    refused(lambda: go(st2, root2, b2, "0" * 64), "BOUNDARY_PIN_MISMATCH")
    refused(lambda: I.ingest(st2, A.read_archive(root2), run_at=RUN, calendar=PORT), "BOUNDARY_REQUIRED")
    assert not qlines(root2)
    assert go(st2, root2, b2, s2)["bars_inserted"] == 18
    # (d) NOT_A_SESSION writes its line
    st3, root3, b3, s3 = setup(tmp_path, [page("hol", ZZA=[("2019-12-25", 1.0)])], name="v15d")
    refused(lambda: go(st3, root3, b3, s3), "NOT_A_SESSION")
    assert [x["reason"] for x in qlines(root3)] == ["NOT_A_SESSION"]


def test_V15b_a_second_ingest_of_a_quarantined_fetch_id_is_refused_QUARANTINED(tmp_path):
    st, root, bpath, bsha = setup(tmp_path, [page("bad", ZZA=[("2020-01-02", 1.0)])])
    refused(lambda: go(st, root, bpath, bsha), "BOUNDARY_AFTER_END")
    refused(lambda: go(st, root, bpath, bsha), "QUARANTINED")
    assert len(qlines(root)) == 1


@pytest.mark.parametrize("event, code", [
    (spy_event("CASH_DIVIDEND", "2020-01-02", "D1", cash_amount=1.0), "BOUNDARY_AFTER_END"),
    (spy_event("CASH_DIVIDEND", "2019-12-20", "D1", cash_amount=1.0), "BOUNDARY_BEFORE_START"),
    (spy_event("CASH_DIVIDEND", "2019-12-27", "D1", cash_amount=1.0, known_at="2020-01-02T14:00:00+00:00"), "BOUNDARY_AFTER_END"),
    ({**spy_event("SPLIT", "2019-12-27", "S1", ratio=2.0), "instrument_id": iid("ZZA")}, "BOUNDARY_SYMBOL"),
    ({**spy_event("SPLIT", "2019-12-27", "S1", ratio=2.0), "instrument_id": "OTHER:SPY:2019-12-23"}, "BOUNDARY_SYMBOL"),
])
def test_V16_one_out_of_window_or_out_of_boundary_value_per_dated_field_refuses(tmp_path, event, code):
    st, root, bpath, bsha = setup(tmp_path, [page(**GOOD), records(events=[event])])
    refused(lambda: go(st, root, bpath, bsha), code)
    assert nothing_stored(st)


def test_V17_the_store_boundary_row_is_singleton_and_observations_must_carry_it(tmp_path):
    import sqlite3
    st, root, bpath, bsha = setup(tmp_path, [page(**GOOD)])
    go(st, root, bpath, bsha)
    con = st.connection
    assert [tuple(r) for r in con.execute("SELECT boundary_sha256 FROM store_boundary").fetchall()] == [(bsha,)]
    assert st.bounded_sha256 == bsha and S.Store(tmp_path / "plain.sqlite").bounded_sha256 is None
    for sql in ("INSERT INTO store_boundary (boundary_id, boundary_sha256) VALUES ('X', 'y')", "UPDATE store_boundary SET boundary_sha256 = 'y'",
                "DELETE FROM store_boundary"):
        with pytest.raises(sqlite3.DatabaseError):
            con.execute(sql)
    row = dict(st.rows("bar_observations")[0])
    del row["observation_seq"]
    row.update(run_id="NOT-A-BOUNDED-RUN", fetch_id="x2")
    with pytest.raises(sqlite3.DatabaseError):
        st.insert("bar_observations", row)
    assert "store_boundary" not in S.ALL_TABLES and S.SCHEMA_VERSION == 2


def test_V18_record_and_pay_dates_after_the_boundary_are_stored_UNAVAILABLE_and_the_event_is_kept(tmp_path):
    div = spy_event("CASH_DIVIDEND", "2019-12-27", "D1", cash_amount=1.0, record_session="2020-01-02", pay_session="2020-01-03")
    st, root, bpath, bsha = setup(tmp_path, [page(**GOOD), records(events=[div])])
    go(st, root, bpath, bsha)
    (ev,) = st.rows("events")
    f = json.loads(ev["fields_json"])
    assert f == {"cash_amount": 1.0, "record_session": {"status": "UNAVAILABLE", "reason": "AFTER_BOUNDARY"},
                 "pay_session": {"status": "UNAVAILABLE", "reason": "AFTER_BOUNDARY"}}
    assert "2020" not in ev["fields_json"]
    st2, root2, b2, s2 = setup(tmp_path, [page(**GOOD), records(events=[dict(div, effective_session="2020-01-02")])], name="v18b")
    refused(lambda: go(st2, root2, b2, s2), "BOUNDARY_AFTER_END")


# ============================================================================================================ V19 - V20 (Train 3 review F-3 (a), F-4)
@pytest.mark.parametrize("known_at", ["2020-03-01", "2019-12-27T14:00:00", "soon", 1577455200, None],
                         ids=["date_only", "no_zone", "no_time_at_all", "number", "null"])
def test_V19_a_known_at_that_is_no_time_with_a_zone_is_refused_without_a_quarantine_line(tmp_path, known_at):
    div = spy_event("CASH_DIVIDEND", "2019-12-27", "D1", cash_amount=1.0, known_at=known_at)
    st, root, bpath, bsha = setup(tmp_path, [page(**GOOD), records(events=[div])])
    refused(lambda: go(st, root, bpath, bsha), "KNOWN_AT_INVALID")
    assert nothing_stored(st) and not qlines(root)


@pytest.mark.parametrize("known_at", ["2019-12-26T14:00:00+00:00", "2019-12-26T09:00:00-05:00", "2019-12-26T14:00:00Z"])
def test_V19_a_valid_known_at_inside_the_window_is_accepted_as_received(tmp_path, known_at):
    div = spy_event("CASH_DIVIDEND", "2019-12-27", "D1", cash_amount=1.0, known_at=known_at)
    st, root, bpath, bsha = setup(tmp_path, [page(**GOOD), records(events=[div])])
    assert go(st, root, bpath, bsha)["events_inserted"] == 1
    (ev,) = st.rows("events")
    assert json.loads(ev["fields_json"]) == {"cash_amount": 1.0, "known_at": known_at} and not qlines(root)


class ShortCalendar(TB.HDCalendarPort):
    """The contract calendar without coverage of the last session."""

    def covered(self, day):
        return day < LAST and super().covered(day)


class WrongTypeCalendar(TB.HDCalendarPort):
    """A calendar whose is_session answers with a number."""

    def is_session(self, day):
        return int(super().is_session(day))


@pytest.mark.parametrize("calendar, fault", [(ShortCalendar(), "CalendarNotCovered"), (WrongTypeCalendar(), "CalendarPortError")],
                         ids=["not_covered", "wrong_type"])
def test_V20_a_calendar_fault_is_refused_without_a_quarantine_line_and_a_later_ingest_succeeds(tmp_path, calendar, fault):
    st, root, bpath, bsha = setup(tmp_path, [page(**GOOD)])
    e = refused(lambda: I.ingest(st, A.read_archive(root), run_at=RUN, boundary=bpath, boundary_sha256=bsha, calendar=calendar), "CALENDAR_REFUSED")
    assert str(e) == f"CALENDAR_REFUSED: {fault}"
    assert nothing_stored(st) and not qlines(root)
    assert go(st, root, bpath, bsha)["bars_inserted"] == 18
