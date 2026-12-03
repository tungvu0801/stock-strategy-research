"""
LF1 / R4-T4 (md_eval/robustness.py): reported robustness, never gating, on hand-built and synthetic engine results only.
  RB01  R-1: trades paired from fills and ledger_log, R = net P/L / (shares x (entry - stop_raw)), the rescaled stop, the exclusions, the
        entry-date block bootstrap over the entry-session groups
  RB02  R-2: strategy minus control, trade-level and daily
  RB03  R-3: the abnormal return against the equal-weight universe (B4); any other source or other sessions are refused
  RB04  R-4: the marked-to-market drawdown with exceeds_10pct / exceeds_15pct
  RB05  R-5: the shares of positive P/L by year, symbol and sector sum to 1; None with a reason otherwise
  RB06  R-6: no input is mutated
  RB07  seed determinism: the same seed gives the same intervals, another seed other draws
  RB08  reports, never gates: no other md_eval module imports robustness (AST)
  RB09  R-7: verdict.verdict is the same before and after a report; every result / identity sha256 holds; engine.py and verdict.py keep
        their reviewed blobs
  RB10  the planted defects: a variant that writes into the verdict input fails RB09's check
"""
import ast
import copy
import subprocess
from pathlib import Path

import pytest

import freeze_ledger as FL
import md_eval_fixtures as FX
import test_md_eval_registry_verdict as TRV
from md_eval import engine as EN
from md_eval import robustness as RB
from md_eval import verdict as VD
from md_eval.double import weekday_sessions
from md_eval.signals import EqualWeight

ROOT = Path(__file__).resolve().parents[1]
S = weekday_sessions("2024-12-23", 12)                     # 0..6 in 2024, 7..11 in 2025
TRADES = [("SIM:A", 1, 3, 10, 100.0, 90.0, 64.0),          # R = 64 / (10 x 10) = 0.64
          ("SIM:B", 1, 4, 10, 50.0, 45.0, -32.0),          # R = -32 / (10 x 5) = -0.64
          ("SIM:A", 5, 8, 20, 100.0, 190.0, 128.0),        # decided at 190 (pre-split), rescaled to 95 at the fill: R = 128 / (20 x 5) = 1.28
          ("SIM:C", 6, 9, 5, 40.0, None, 64.0),            # no stop: NO_RISK (its P/L still counts in R-5)
          ("SIM:D", 10, None, 10, 10.0, 9.0, None),        # OPEN_AT_END
          ("SIM:F", 2, None, 10, 10.0, 9.0, None)]         # no exit and not open at the end: CLOSED_BY_EVENT
SECTORS = {"SIM:A": "TECH", "SIM:B": "TECH", "SIM:C": "ENERGY"}
MEAN_R = 1.28 / 3


def _result(trades, *, equity=None, name="STRAT", open_ids=("SIM:D",), extras=True):
    fills, log, decisions = [], [], []
    for iid, k_in, k_out, shares, px, stop, pnl in trades:
        decisions.append({"session": S[k_in - 1], "action": "ENTRY", "instrument_id": iid, "reason": "SIGNAL", "notional": shares * px,
                          "stop_raw": stop, "target_raw": None})
        fills.append((k_in, 1, {"session": S[k_in], "decision_session": S[k_in - 1], "kind": "ENTRY", "instrument_id": iid, "shares": shares,
                                "price": px, "cost": 0.0, "costs": {}}))
        log.append((k_in, 1, {"session": S[k_in], "kind": "BUY", "instrument_id": iid, "shares": shares, "price": px, "cost": 0.0}))
        if k_out is not None:
            out_px = px + pnl / shares
            fills.append((k_out, 0, {"session": S[k_out], "decision_session": S[k_out - 1], "kind": "EXIT", "instrument_id": iid, "shares": shares,
                                     "price": out_px, "cost": 0.0, "costs": {}, "reason": "TIME"}))
            log.append((k_out, 0, {"session": S[k_out], "kind": "SELL", "instrument_id": iid, "shares": shares, "price": out_px, "cost": 0.0,
                                   "reason": "TIME", "realised": pnl}))
    if extras:
        log.append((5, 0, {"session": S[5], "kind": "PENDING_LEVELS_RESCALED", "instrument_id": "SIM:A", "event_id": "E-SPLIT", "ratio": 2.0,
                           "before": [190.0, None], "after": [95.0, None]}))
        fills.append((7, 0, {"session": S[7], "decision_session": S[6], "kind": "EXIT", "instrument_id": "SIM:E", "shares": 3, "price": 10.0,
                             "cost": 0.0, "costs": {}, "reason": "RECEIVED_SHARES"}))
        log.append((7, 0, {"session": S[7], "kind": "SELL", "instrument_id": "SIM:E", "shares": 3, "price": 10.0, "cost": 0.0,
                           "reason": "RECEIVED_SHARES", "realised": 5.0}))
    eq = equity or [100.0, 150.0, 75.0] + [150.0] * 9
    return {"identity": {"source": {"name": name}}, "identity_sha256": name.lower() * 8, "result_sha256": "r" * 64,
            "fills": [f for _, _, f in sorted(fills, key=lambda x: (x[0], x[1]))], "ledger_log": [e for _, _, e in sorted(log, key=lambda x: (x[0], x[1]))],
            "decisions": decisions, "rows": [{"session": s, "equity": e} for s, e in zip(S, eq)],
            "open_positions": [{"instrument_id": i} for i in open_ids]}


def _control():
    return _result([("SIM:A", 1, 3, 10, 100.0, 90.0, 25.0)], equity=[100.0] * 12, name="CTRL", open_ids=(), extras=False)


def _universe(name="EQUAL_WEIGHT"):
    return _result([], equity=[100.0, 200.0] + [100.0] * 10, name=name, open_ids=(), extras=False)


# ============================================================================================================ R-1 .. R-6
def test_RB01_trade_level_mean_net_r_with_an_entry_date_block_bootstrap():
    tr, excluded = RB.trades(_result(TRADES))
    assert [(t["instrument_id"], t["entry_session"], t["stop_raw"], t["r"]) for t in tr] == [
        ("SIM:A", S[1], 90.0, 0.64), ("SIM:B", S[1], 45.0, -0.64), ("SIM:A", S[5], 95.0, 1.28), ("SIM:C", S[6], None, None)]
    assert excluded == {"CLOSED_BY_EVENT": 1, "EXIT_WITHOUT_ENTRY": 1, "NO_RISK": 1, "OPEN_AT_END": 1}
    out = RB.report(_result(TRADES), seed=3, resamples=400, mean_block=5.0)
    t = out["trade_r"]
    assert (t["n_trades"], t["mean_net_r"], t["excluded"], t["interval_reason"]) == (3, MEAN_R, excluded, None)
    iv = t["interval"]
    assert (iv["method"], iv["groups"], iv["seed"], iv["resamples"], iv["mean_block"]) == ("ENTRY_DATE_BLOCK_BOOTSTRAP", 2, 3, 400, 5.0)
    p = iv["percentiles"]
    assert set(p) == {"5.0", "50.0", "95.0"} and set(p.values()) <= {0.0, MEAN_R, 1.28} and p["5.0"] <= p["50.0"] <= p["95.0"]
    assert p["50.0"] == MEAN_R                                                                  # two groups: (g1 g2) or (g2 g1) is 90 % of the draws
    one = RB.report(_result(TRADES[:2]))["trade_r"]                                             # one entry session: no interval, a reason
    assert (one["n_trades"], one["mean_net_r"], one["interval"], one["interval_reason"]) == (2, 0.0, None, "FEWER_THAN_TWO_ENTRY_SESSIONS")
    assert out["reports_only"] is True and out["robustness_version"] == RB.ROBUSTNESS_VERSION


def test_RB02_strategy_minus_control_trade_level_and_daily():
    out = RB.report(_result(TRADES), control=_control(), resamples=200)["vs_control"]
    assert out["status"] == "COMPUTED" and out["trade_level_mean_net_r_difference"] == MEAN_R - 0.25
    d = out["daily"]
    assert (d["n_sessions"], d["mean_daily_difference"]) == (11, 1.0 / 11)                    # 0.5, -0.5, 1.0 and eight zeros, minus a flat control
    assert d["interval"]["method"] == "STATIONARY_BOOTSTRAP_BASIC" and set(d["interval"]["percentiles"]) == {"5.0", "50.0", "95.0"}
    assert RB.report(_result(TRADES))["vs_control"] == {"status": "NOT_GIVEN"}
    short = _control()
    short["rows"] = short["rows"][:-1]
    with pytest.raises(ValueError, match="different sessions"):
        RB.report(_result(TRADES), control=short)


def test_RB03_abnormal_return_against_the_equal_weight_universe():
    out = RB.report(_result(TRADES), universe=_universe(), resamples=200)["vs_equal_weight"]
    assert (out["status"], out["n_sessions"], out["mean_daily_difference"]) == ("COMPUTED", 11, 0.5 / 11)   # -0.5, 0.0, 1.0 and eight zeros
    assert set(out["interval"]["percentiles"]) == {"5.0", "50.0", "95.0"} and out["universe_identity_sha256"] == "equal_weight" * 8
    with pytest.raises(ValueError, match="equal-weight"):
        RB.report(_result(TRADES), universe=_universe("BUY_AND_HOLD"))
    assert RB.report(_result(TRADES))["vs_equal_weight"] == {"status": "NOT_GIVEN"}


@pytest.mark.parametrize("equity, dd, peak, trough, over10, over15", [
    ([100.0, 150.0, 75.0] + [150.0] * 9, 0.5, 1, 2, True, True),
    ([100.0, 125.0] + [110.0] * 10, 15.0 / 125.0, 1, 2, True, False),
    ([100.0, 104.0] + [100.0] * 10, 4.0 / 104.0, 1, 2, False, False),
    ([100.0 + k for k in range(12)], 0.0, 0, 0, False, False)])
def test_RB04_the_marked_to_market_drawdown_is_reported_only(equity, dd, peak, trough, over10, over15):
    out = RB.report(_result(TRADES, equity=equity))["drawdown"]
    assert out == {"max_drawdown": dd, "peak_session": S[peak], "trough_session": S[trough], "exceeds_10pct": over10, "exceeds_15pct": over15, "reason": None}
    empty = _result(TRADES)
    empty["rows"] = []
    assert RB.report(empty)["drawdown"]["reason"] == "NO_ROWS"


def test_RB05_positive_pnl_shares_by_year_symbol_and_sector_sum_to_one_or_are_none_with_a_reason():
    c = RB.report(_result(TRADES), sectors=SECTORS)["concentration"]
    assert c["total_positive_pnl"] == 256.0                                                     # 64 + 128 + 64 (the received shares are no trade)
    assert c["by_year"] == {"2024": 0.25, "2025": 0.75} and c["by_symbol"] == {"SIM:A": 0.75, "SIM:C": 0.25} and c["by_sector"] == {"ENERGY": 0.25, "TECH": 0.75}
    assert all(sum(c[k].values()) == 1.0 for k in ("by_year", "by_symbol", "by_sector")) and (c["reason"], c["sector_reason"]) == (None, None)
    nomap = RB.report(_result(TRADES))["concentration"]
    assert nomap["by_sector"] is None and nomap["sector_reason"] == "NO_SECTOR_MAP" and nomap["by_year"] == c["by_year"]
    loss = RB.report(_result([TRADES[1]], extras=False, open_ids=()), sectors=SECTORS)["concentration"]
    assert (loss["by_year"], loss["by_symbol"], loss["by_sector"], loss["reason"]) == (None, None, None, "NO_POSITIVE_PNL")


def test_RB06_no_input_is_mutated():
    res, ctrl, uni, sectors = _result(TRADES), _control(), _universe(), dict(SECTORS)
    before = copy.deepcopy((res, ctrl, uni, sectors))
    out = RB.report(res, control=ctrl, universe=uni, sectors=sectors, resamples=100)
    assert (res, ctrl, uni, sectors) == before
    out["trade_r"]["excluded"]["NO_RISK"] = 99                                                  # the report shares nothing with its inputs
    assert (res, ctrl, uni, sectors) == before


def test_RB07_the_same_seed_gives_the_same_intervals_and_another_seed_other_draws():
    kw = dict(control=_control(), universe=_universe(), resamples=400)
    a, b, c = RB.report(_result(TRADES), seed=1, **kw), RB.report(_result(TRADES), seed=1, **kw), RB.report(_result(TRADES), seed=2, **kw)
    assert a == b
    assert a["trade_r"]["interval"]["draws_sha256"] != c["trade_r"]["interval"]["draws_sha256"] and (a["seed"], c["seed"]) == (1, 2)
    assert c["vs_control"]["daily"]["interval"]["seed"] == 2 and c["trade_r"]["mean_net_r"] == a["trade_r"]["mean_net_r"]


def test_RB08_reports_never_gates_no_other_md_eval_module_imports_robustness():
    seen = 0
    for f in sorted((ROOT / "md_eval").glob("*.py")):
        if f.name == "robustness.py":
            continue
        text = f.read_text(encoding="utf-8")
        tree = ast.parse(text)
        mods = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        names = {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "md_eval" for a in n.names}
        assert not {m for m in mods if m == "md_eval.robustness" or m.startswith("md_eval.robustness.")} and "robustness" not in names, f.name
        assert "robustness" not in text, f.name
        seen += 1
    assert seen == 19                                                                          # the 18 reviewed modules and precheck.py


# ============================================================================================================ R-7
def _r7_holds(w, res, uni, report):
    before = copy.deepcopy(res)
    first = TRV._verdict(w, res)
    rep = report(res["strategy"], control=res["control"], universe=uni, sectors={"SIM:X": "TECH"}, resamples=200)
    second = TRV._verdict(w, res)
    assert first == second                                                                      # the verdict's output dict is unchanged
    assert res == before                                                                        # its input is unchanged, deep-equal
    for role, r in res.items():
        assert EN.result_sha256(r) == r["result_sha256"] == before[role]["result_sha256"], role
        assert EN.sha256_of(r["identity"]) == r["identity_sha256"] == before[role]["identity_sha256"], role
    for rel in ("md_eval/engine.py", "md_eval/verdict.py"):
        out = subprocess.run(["git", "hash-object", rel], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        assert out == FL.REVIEWED_BLOBS_I1[rel], rel                                            # the reviewed blobs, never re-pinned
    return rep


def _world_runs(tmp_path):
    w = TRV._world(tmp_path)
    res, _ = TRV._runs(w, "VALIDATION", 10, 29)
    uni = EN.run(w["d"], EqualWeight(FX.UNIVERSE), EN.RunConfig(start_session=w["s"][10], end_session=w["s"][29], initial_cash=10_000.0))
    return w, res, uni


def test_RB09_the_verdict_is_the_same_before_and_after_a_report(tmp_path):
    w, res, uni = _world_runs(tmp_path)
    rep = _r7_holds(w, res, uni, RB.report)
    assert rep["identity_sha256"] == res["strategy"]["identity_sha256"] and rep["vs_equal_weight"]["status"] == "COMPUTED"
    assert rep["trade_r"]["n_trades"] == 0 and rep["trade_r"]["excluded"] == {"OPEN_AT_END": 1}   # the engine's one entry is still held at the end


def _writes_a_hashed_field(r, **kw):
    r["final_equity"] = r["final_equity"] + 1.0
    return RB.report(r, **kw)


def _writes_an_unhashed_field(r, **kw):
    r["robustness"] = RB.report(r, **kw)
    return r["robustness"]


@pytest.mark.parametrize("variant", [_writes_a_hashed_field, _writes_an_unhashed_field])
def test_RB10_a_variant_that_writes_into_the_verdict_input_fails_the_r7_check(tmp_path, variant):
    w, res, uni = _world_runs(tmp_path)
    with pytest.raises((AssertionError, VD.VerdictRefused)):
        _r7_holds(w, res, uni, variant)
