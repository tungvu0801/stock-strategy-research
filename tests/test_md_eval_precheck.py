"""
LF1 / R4-T3 (md_eval/precheck.py): the outcome-free TEST count, on synthetic doubles only (md_eval.double, tests/md_eval_fixtures.py).
  PC01      P-1: only as_of views of the TEST decision sessions are read (a fill channel that raises, the engine's _Run and run that raise); no
            view shows a bar after its decision session
  PC02-PC05 P-2: refused before any data read: no PREREG_RECORDED, an existing TEST_OPENED, a range other than segments.TEST, book overrides
  PC06      P-3: the holdout ledger and the trial registry are byte-identical after a precheck (and nothing is appended)
  PC07-PC08 P-4 / P-5: hand-computed counts where the book caps do not bind and where they bind (exposure sessions, meets_n_min)
  PC09      truncation: every bar after the TEST end deleted changes nothing
  PC10      fill invariance: every fill-channel value changed changes nothing
  PC11      P-6: deterministic, with the inputs' identities and PRECHECK_VERSION
  PC12      the planted defects: a variant that calls the fill channel fails PC01's check, a variant without the TEST_OPENED check fails PC03's
"""
import hashlib
import json

import pytest

import md_eval_fixtures as FX
from md_eval import engine as EN
from md_eval import precheck as PC
from md_eval import prereg as PR
from md_eval import registry as RG
from md_eval.signals import Signal, SignalSource, bar_at

N = 40
INSTR = ("SIM:A", "SIM:B", "SIM:C", "SIM:D", "SIM:E", "SIM:F", "SIM:G")
TECH = {"SIM:A": "TECH", "SIM:B": "TECH", "SIM:C": "TECH"}
TEST_LO, TEST_HI = 20, 34                                   # TEST = sessions 20..34 (15 sessions, decisions at 20..33); 35..39 lie after it
NOCAPS = {20: [("SIM:A", 2.0, 0.9, 3), ("SIM:B", 1.0, 0.9, 3)], 25: [("SIM:C", 1.0, 0.9, 3)], 30: [("SIM:D", 1.0, 0.9, 3)]}
CAPS = {20: [("SIM:A", 4.0, 0.9, 3), ("SIM:B", 3.0, 0.9, 3), ("SIM:C", 2.0, 0.9, 3), ("SIM:D", 1.0, 0.9, 3)],
        21: [("SIM:C", 2.0, 0.9, 3), ("SIM:E", 1.0, 0.9, 3)],
        22: [("SIM:D", 2.0, 0.9, 3), ("SIM:F", 1.0, 0.9, 3)],
        23: [("SIM:A", 1.0, 0.9, 3)],
        24: [("SIM:A", 1.0, 0.9, 3)],
        26: [("SIM:G", 1.0, 1.0, 3)],                       # the stop at the close: INVALID_STOP
        33: [("SIM:E", 1.0, 0.9, 3)]}                       # i = 13 of 14: 13 + 3 + 1 > 14, PURGE_BOUNDARY


class _Forbidden(Exception):
    pass


class _Src(SignalSource):
    """A STRATEGY source scripted by session index: (instrument, score, stop as a fraction of the view's close, max_hold). It reads the view."""
    role = "STRATEGY"

    def __init__(self, sessions, script, name="LF1_PC_SOURCE"):
        self.idx, self.script, self.name, self.seen = {x: i for i, x in enumerate(sessions)}, script, name, []

    def identity(self):
        return {"name": self.name, "version": "1"}

    def entries(self, ctx):
        latest = max(b.session for iid in INSTR for b in ctx.view.bars(iid, "0000-00-00", "9999-99-99"))
        self.seen.append((ctx.session, latest))
        out = []
        for iid, score, stop_frac, max_hold in self.script.get(self.idx[ctx.session], ()):
            b = bar_at(ctx.view, iid, ctx.session)
            c = b.raw_close if b is not None else None
            out.append(Signal(iid, score=score, raw_close=c, stop_raw=None if c is None else c * stop_frac, max_hold=max_hold))
        return out


def _prereg(d, s, n_min):
    p = PR.template()
    p.update({"hypothesis_id": "H-LF1", "family": ["H-LF1"], "dataset_sha256": d.manifest().content_sha256, "author": "test",
              "created_at": "2026-11-28T00:00:00Z", "benchmark_instrument": "SIM:A", "embargo_sessions": 0, "initial_cash": 10_000.0,
              "segments": {"TRAIN": [s[0], s[9]], "VALIDATION": [s[10], s[19]], "TEST": [s[TEST_LO], s[TEST_HI]]},
              "thresholds": {"alpha": 0.10, "n_min_sessions": n_min, "min_dsr": None}})
    p["strategy"]["preregistration_hash"] = "0" * 64
    return p


def _world(tmp_path, *, sectors=None, record=True, n_min=8):
    d = FX.simple_double({iid: FX.flat(N) for iid in INSTR}, n=N, sectors=sectors)
    s = d.sessions("0", "9")
    p = _prereg(d, s, n_min)
    reg, led = RG.TrialRegistry(tmp_path / "trials.jsonl"), RG.HoldoutLedger(tmp_path / "holdout.jsonl")
    reg.register(p)
    if record:
        led.record_prereg(p)
    cfg = EN.RunConfig(start_session=s[TEST_LO], end_session=s[TEST_HI], initial_cash=10_000.0, embargo_sessions=0, prereg_sha256=PR.validate(p),
                       segment_label="TEST")
    return {"d": d, "s": s, "p": p, "reg": reg, "led": led, "cfg": cfg, "files": (tmp_path / "trials.jsonl", tmp_path / "holdout.jsonl")}


def _run(w, script=CAPS, d=None, cfg=None, name="LF1_PC_SOURCE"):
    d = d or w["d"]
    return PC.precheck(d, _Src(d.sessions("0", "9"), script, name), cfg or w["cfg"], w["p"], holdout=w["led"])


def _bytes(w):
    return tuple(f.read_bytes() if f.exists() else None for f in w["files"])


def _refusal(fn):
    try:
        fn()
    except PC.PrecheckRefused as e:
        return str(e)
    return None


def _p1_holds(w, script, mp):
    """P-1: the fill channel raises, the engine's _Run and run raise; only the decision views of the TEST range are read."""
    d = w["d"]

    def no_fill(*a, **k):
        raise _Forbidden("the fill channel was called")

    class _NoRun:
        def __init__(self, *a, **k):
            raise _Forbidden("md_eval.engine._Run was built")

    def no_engine(*a, **k):
        raise _Forbidden("md_eval.engine.run was called")
    mp.setattr(d, "execution_open", no_fill)
    mp.setattr(EN, "_Run", _NoRun)
    mp.setattr(EN, "run", no_engine)
    times, as_of = [], d.as_of
    mp.setattr(d, "as_of", lambda t: (times.append(t), as_of(t))[1])
    n0 = len(d.calls)
    src = _Src(d.sessions("0", "9"), script)
    out = PC.precheck(d, src, w["cfg"], w["p"], holdout=w["led"])
    decision = w["s"][TEST_LO:TEST_HI]
    assert times == [d.session_times(x)[1] for x in decision]                                   # one view per decision session, at its close
    assert set(d.calls[n0:]) == {"manifest", "as_of"} and d.exec_calls == []                     # no bars / events / gaps / fill-channel read
    assert src.seen == [(x, x) for x in decision]                                                # no view shows a bar after its session
    return out


def _p2_test_opened_refused(w):
    w["led"].open_test(w["p"], w["d"].manifest().content_sha256)
    before, n0 = _bytes(w), len(w["d"].calls)
    why = _refusal(lambda: _run(w))
    assert why is not None and "TEST_OPENED" in why
    assert "as_of" not in w["d"].calls[n0:] and _bytes(w) == before                             # nothing computed, nothing written


# ============================================================================================================ P-1
def test_PC01_only_the_test_decision_views_are_read_never_the_fill_channel_or_the_engine(tmp_path, monkeypatch):
    out = _p1_holds(_world(tmp_path, sectors=TECH), CAPS, monkeypatch)
    assert out["test_signals"] == 12 and out["decision_sessions"] == 14


# ============================================================================================================ P-2
def test_PC02_no_prereg_recorded_is_refused_before_any_data_read(tmp_path):
    w = _world(tmp_path, record=False)
    before, n0 = _bytes(w), len(w["d"].calls)
    why = _refusal(lambda: _run(w))
    assert why is not None and "PREREG_RECORDED" in why
    assert "as_of" not in w["d"].calls[n0:] and _bytes(w) == before


def test_PC03_an_existing_test_opened_is_refused_before_any_data_read(tmp_path):
    _p2_test_opened_refused(_world(tmp_path))


def test_PC04_a_range_other_than_the_pre_registered_test_segment_is_refused(tmp_path):
    w = _world(tmp_path)
    s, n0 = w["s"], len(w["d"].calls)
    for lo, hi in ((10, 19), (TEST_LO, TEST_HI - 1), (TEST_LO + 1, TEST_HI), (TEST_LO - 1, TEST_HI), (0, 39)):
        cfg = EN.RunConfig(start_session=s[lo], end_session=s[hi], initial_cash=10_000.0, segment_label="TEST")
        why = _refusal(lambda: _run(w, cfg=cfg))
        assert why is not None and "TEST segment" in why, (lo, hi)
    assert "as_of" not in w["d"].calls[n0:] and "manifest" not in w["d"].calls[n0:]


def test_PC05_book_overrides_are_refused_and_only_a_strategy_source_is_counted(tmp_path):
    w = _world(tmp_path)
    n0 = len(w["d"].calls)
    for over in ({"max_positions": 5}, {"max_new_per_session": 3}, {"risk_fraction_of_current_equity": 0.01}):
        cfg = EN.RunConfig(start_session=w["s"][TEST_LO], end_session=w["s"][TEST_HI], initial_cash=10_000.0, book_overrides=over)
        why = _refusal(lambda: _run(w, cfg=cfg))
        assert why is not None and "FROZEN" in why, over
    assert "as_of" not in w["d"].calls[n0:]
    bench = _Src(w["s"], CAPS)
    bench.role = "BENCHMARK"
    with pytest.raises(ValueError, match="STRATEGY"):
        PC.precheck(w["d"], bench, w["cfg"], w["p"], holdout=w["led"])


# ============================================================================================================ P-3
def test_PC06_the_holdout_ledger_and_the_trial_registry_are_byte_identical_and_nothing_is_appended(tmp_path, monkeypatch):
    w = _world(tmp_path, sectors=TECH)
    before = _bytes(w)
    assert all(before)

    def no_append(*a, **k):
        raise _Forbidden("a ledger append")
    monkeypatch.setattr(RG.HashChainLog, "append", no_append)
    out = _run(w)
    assert _bytes(w) == before and out["meets_n_min"] is False
    assert w["led"].test_open_entry(PR.validate(w["p"]), w["d"].manifest().content_sha256) is None        # TEST is never opened


# ============================================================================================================ P-4 / P-5
def test_PC07_hand_computed_counts_where_the_book_caps_do_not_bind(tmp_path):
    out = _run(_world(tmp_path), script=NOCAPS)
    # i 0: A, B fill at 1, held 1..3; i 5: C held 6..8; i 10: D held 11..13 (10 + 3 + 1 = 14: inside the purge boundary)
    assert (out["test_signals"], out["upper_bound_entries"], out["conservative_entries"]) == (4, 4, 4)
    assert out["refused"] == {"upper_bound": {}, "conservative": {}}
    assert (out["exposure_sessions"], out["n_min_sessions"], out["meets_n_min"]) == (9, 8, True)
    assert (out["test_sessions"], out["decision_sessions"], out["sizing_equity"]) == (15, 14, 10_000.0)


def test_PC08_hand_computed_counts_where_the_book_caps_bind(tmp_path):
    out = _run(_world(tmp_path, sectors=TECH), script=CAPS)
    # upper bound (each session alone): i0 A, B (C, D MAX_NEW); i1 C, E; i2 D, F; i3 A; i4 A; i6 G INVALID_STOP; i13 E PURGE_BOUNDARY = 8
    # conservative: i0 A, B (held 1..3); i1 C MAX_PER_SECTOR (A, B TECH), E (2..4); i2 D (3..5), F MAX_POSITIONS (A, B, E, D);
    #               i3 A ALREADY_HELD; i4 A (5..7: A, B gone, E exiting, D one slot); i6 G INVALID_STOP; i13 E PURGE_BOUNDARY = 5
    assert (out["test_signals"], out["upper_bound_entries"], out["conservative_entries"]) == (12, 8, 5)
    assert out["refused"] == {"upper_bound": {"INVALID_STOP": 1, "MAX_NEW_PER_SESSION": 2, "PURGE_BOUNDARY": 1},
                              "conservative": {"ALREADY_HELD": 1, "INVALID_STOP": 1, "MAX_NEW_PER_SESSION": 2, "MAX_PER_SECTOR": 1, "MAX_POSITIONS": 1,
                                               "PURGE_BOUNDARY": 1}}
    assert (out["exposure_sessions"], out["meets_n_min"]) == (7, False)                       # sessions 1..7 hold a position


# ============================================================================================================ invariance
def test_PC09_deleting_every_bar_after_the_test_end_changes_nothing(tmp_path):
    w = _world(tmp_path, sectors=TECH)
    cut = w["d"].truncate(w["s"][TEST_HI])
    assert len(w["d"].bars("SIM:A", w["s"][TEST_HI + 1], w["s"][-1])) == N - 1 - TEST_HI and cut.bars("SIM:A", w["s"][TEST_HI + 1], w["s"][-1]) == []
    assert _run(w, d=cut) == _run(w)


def test_PC10_changing_every_fill_channel_value_changes_nothing(tmp_path, monkeypatch):
    w = _world(tmp_path, sectors=TECH)
    base = _run(w)
    d = w["d"]
    real = d.execution_open
    monkeypatch.setattr(d, "execution_open", lambda iid, session, *, decision_session: real(iid, session, decision_session=decision_session) * 3.7)
    assert _run(w) == base and d.exec_calls == []


# ============================================================================================================ P-6
def test_PC11_deterministic_with_the_inputs_identities_and_its_version(tmp_path):
    w = _world(tmp_path, sectors=TECH)
    a, b = _run(w), _run(w)
    assert a == b
    assert (a["precheck_version"], a["prereg_sha256"], a["dataset_sha256"], a["source"]) == (
        PC.PRECHECK_VERSION, PR.validate(w["p"]), w["d"].manifest().content_sha256, {"name": "LF1_PC_SOURCE", "version": "1"})
    body = {k: v for k, v in a.items() if k != "precheck_sha256"}
    assert a["precheck_sha256"] == hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()
    other = _run(w, name="LF1_PC_OTHER")
    assert other["source"]["name"] == "LF1_PC_OTHER" and other["precheck_sha256"] != a["precheck_sha256"]


# ============================================================================================================ the planted defects
def test_PC12_planted_defects_a_fill_channel_call_fails_p1_and_a_skipped_test_opened_check_fails_p2(tmp_path, monkeypatch):
    real = PC._decision_view

    def leaky(provider, session):
        provider.execution_open("SIM:A", provider.next_session(session), decision_session=session)
        return real(provider, session)
    with monkeypatch.context() as mp:
        mp.setattr(PC, "_decision_view", leaky)
        with pytest.raises(_Forbidden):
            _p1_holds(_world(tmp_path / "p1", sectors=TECH), CAPS, mp)
    with monkeypatch.context() as mp:
        mp.setattr(PC, "_test_opened", lambda holdout, prereg_sha256, dataset_sha256: None)
        with pytest.raises(AssertionError):
            _p2_test_opened_refused(_world(tmp_path / "p2"))
    _p2_test_opened_refused(_world(tmp_path / "p3"))                                            # restored: the real check refuses again
