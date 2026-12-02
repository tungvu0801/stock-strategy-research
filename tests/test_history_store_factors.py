"""
HDR-4b: the factor engine (HDR's specification r3 sections 2.2 and 4.2; contract v1 section 3.2, HDC1:84). Hand-computed cases on HDR-4a's
FixtureCalendar; the T and membership cases go through a store, a bound build and the bundle writer.
  FX01  every event type, hand-computed; the four non-factor types change nothing
  FX02  the boundary: an event on d is excluded, on d-1 included
  FX03  the cash rule uses raw_close(e-1)
  FX04  the e-1 gap rule and the other missing inputs give UNAVAILABLE
  FX05  split x distribution
  FX06  the snapshot property by rebuild: a later adjustment_as_of rescales every earlier factor by one constant per instrument
  FX07  T: an event retrieved after T is invisible
  FX08  membership: an event of another provider, or of an instrument outside the series, changes no factor
"""
import math
from datetime import datetime, timezone

import test_history_store_bundle as TB
import test_history_store_core as TC
from history_store import bundle as BU
from history_store import factors as F
from history_store.calendar_port import guard

UTC = timezone.utc
CAL = guard(TC.FixtureCalendar())
P, Q = "SYN:P", "SYN:Q"
D = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
PREV, DIST, CHILD = "PREVIOUS_CLOSE_UNAVAILABLE", "DISTRIBUTION_NOT_BELOW_CLOSE", "SPIN_OFF_CHILD_UNAVAILABLE"


def bars(iid, closes, days=D):
    return [{"instrument_id": iid, "session": d, "close": c} for d, c in zip(days, closes) if c is not None]


def ev(iid, typ, session, **fields):
    return {"instrument_id": iid, "type": typ, "effective_session": session, "provider_event_id": f"{typ}-{session}", "fields": fields}


def run(b, e, as_of="2026-01-09"):
    return F.compute(b, e, CAL, as_of)


def series(out, iid):
    return [out[(iid, d)] for d in D if (iid, d) in out]


def u(reason):
    return {"status": "UNAVAILABLE", "reason": reason}


def test_FX01_every_event_type_hand_computed_and_no_change_for_the_four_non_factor_types():
    flat = [20.0, 20.0, 17.0, 16.0, 16.0]
    for typ, ratio in (("SPLIT", 2.0), ("REVERSE_SPLIT", 0.1), ("STOCK_DIVIDEND", 1.05)):
        out = run(bars(P, flat), [ev(P, typ, "2026-01-07", ratio=ratio)])
        assert series(out, P) == [(ratio, ratio), (ratio, ratio), (1.0, 1.0), (1.0, 1.0), (1.0, 1.0)], typ
    for typ in ("CASH_DIVIDEND", "SPECIAL_DIVIDEND"):
        out = run(bars(P, flat), [ev(P, typ, "2026-01-08", cash_amount=1.0)])                  # raw_close(e-1) = 17.0: 17 / 16 = 1.0625
        assert series(out, P) == [(1.0, 1.0625), (1.0, 1.0625), (1.0, 1.0625), (1.0, 1.0), (1.0, 1.0)], typ
    out = run(bars(P, flat) + bars(Q, [4.0, 4.0, 4.0, 4.0, 4.0]), [ev(P, "SPIN_OFF", "2026-01-08", child_instrument_id=Q, child_ratio=0.25)])
    assert series(out, P) == [(1.0, 1.0625), (1.0, 1.0625), (1.0, 1.0625), (1.0, 1.0), (1.0, 1.0)]   # D = 0.25 x 4.0 = 1.0
    assert series(out, Q) == [(1.0, 1.0)] * 5
    for typ, fields in (("SYMBOL_CHANGE", {}), ("MERGER", {"cash_amount": 5.0}), ("DELISTING", {"last_trade_session": "2026-01-09", "last_raw_price": 16.0}),
                        ("TICKER_REUSE", {})):
        assert series(run(bars(P, flat), [ev(P, typ, "2026-01-07", **fields)]), P) == [(1.0, 1.0)] * 5, typ


def test_FX02_the_boundary_an_event_on_d_is_excluded_and_on_d_minus_1_included():
    out = run(bars(P, [20.0] * 5), [ev(P, "SPLIT", "2026-01-07", ratio=2.0)])
    assert out[(P, "2026-01-07")] == (1.0, 1.0) and out[(P, "2026-01-06")] == (2.0, 2.0)
    out = run(bars(P, [20.0] * 5), [ev(P, "SPLIT", "2026-01-09", ratio=3.0)], as_of="2026-01-09")
    assert out[(P, "2026-01-09")] == (1.0, 1.0) and out[(P, "2026-01-08")] == (3.0, 3.0)        # 1.0 on and after the last event
    out = run(bars(P, [20.0] * 5), [ev(P, "SPLIT", "2026-01-12", ratio=3.0)], as_of="2026-01-09")
    assert series(out, P) == [(1.0, 1.0)] * 5                                                     # after adjustment_as_of: not in (d, as_of]


def test_FX03_the_cash_rule_uses_raw_close_of_e_minus_1():
    out = run(bars(P, [20.0, 20.0, 17.0, 16.0, 16.0]), [ev(P, "CASH_DIVIDEND", "2026-01-08", cash_amount=1.0)])
    assert out[(P, "2026-01-07")] == (1.0, 17.0 / (17.0 - 1.0)) == (1.0, 1.0625)                 # raw_close(2026-01-07), not raw_close(e) = 16
    assert out[(P, "2026-01-07")][1] != 16.0 / (16.0 - 1.0)


def test_FX04_the_e_minus_1_gap_rule_and_the_other_missing_inputs_give_unavailable():
    out = run(bars(P, [20.0, 20.0, None, 16.0, 16.0]), [ev(P, "CASH_DIVIDEND", "2026-01-08", cash_amount=1.0)])   # e-1 = 2026-01-07 has no bar
    assert series(out, P) == [(1.0, u(PREV)), (1.0, u(PREV)), (1.0, 1.0), (1.0, 1.0)]
    out = run(bars(P, [20.0, 20.0, 17.0, 16.0, 16.0]), [ev(P, "SPLIT", "2026-01-06", ratio=2.0), ev(P, "CASH_DIVIDEND", "2026-01-08", cash_amount=17.0)])
    assert series(out, P) == [(2.0, u(DIST)), (1.0, u(DIST)), (1.0, u(DIST)), (1.0, 1.0), (1.0, 1.0)]   # cash >= raw_close(e-1)
    out = run(bars(P, [20.0, 20.0, 17.0, 16.0, 16.0]), [ev(P, "SPIN_OFF", "2026-01-08", child_instrument_id=Q, child_ratio=0.5)])
    assert series(out, P)[:3] == [(1.0, u(CHILD))] * 3                                            # the child is not in the series
    out = run(bars(P, [20.0, 20.0, 17.0, 16.0, 16.0]), [ev(P, "CASH_DIVIDEND", "2026-01-05", cash_amount=1.0)])
    assert series(out, P) == [(1.0, 1.0)] * 5                                                     # on the first bar: no earlier session to adjust


def test_FX05_split_times_distribution():
    out = run(bars(P, [40.0, 20.0, 20.0, 17.0, 16.0]), [ev(P, "SPLIT", "2026-01-06", ratio=2.0), ev(P, "CASH_DIVIDEND", "2026-01-09", cash_amount=1.0)])
    assert series(out, P) == [(2.0, 2.0 * 1.0625), (1.0, 1.0625), (1.0, 1.0625), (1.0, 1.0625), (1.0, 1.0)]
    assert out[(P, "2026-01-05")] == (2.0, 2.125)


def test_FX06_the_snapshot_property_by_rebuild_a_later_adjustment_as_of_rescales_earlier_factors_by_one_constant():
    days2 = D + ["2026-01-12", "2026-01-13", "2026-01-14"]
    p_closes, q_closes = [40.0, 20.0, 20.0, 20.0, 20.0, 18.0, 17.0, 16.0], [30.0] * 8
    events1 = [ev(P, "SPLIT", "2026-01-06", ratio=2.0)]
    events2 = events1 + [ev(P, "STOCK_DIVIDEND", "2026-01-13", ratio=1.05), ev(P, "CASH_DIVIDEND", "2026-01-14", cash_amount=1.0)]
    first = run(bars(P, p_closes[:5]) + bars(Q, q_closes[:5]), events1, as_of="2026-01-09")
    later = run(bars(P, p_closes, days2) + bars(Q, q_closes, days2), events2, as_of="2026-01-14")
    constants = {P: (1.05, 1.05 * (17.0 / 16.0)), Q: (1.0, 1.0)}                                  # hand-checked: the events in (2026-01-09, 2026-01-14]
    for iid, (cs, ct) in constants.items():
        for d in D:
            (s1, t1), (s2, t2) = first[(iid, d)], later[(iid, d)]
            assert math.isclose(s2, s1 * cs, rel_tol=1e-12) and math.isclose(t2, t1 * ct, rel_tol=1e-12), (iid, d)


def test_FX07_an_event_retrieved_after_T_is_invisible(tmp_path):
    aaa = TB.AAA
    st = TB.store_of(tmp_path, "fx7", TB.archive(tmp_path / "fx7-a", [("fa", TB.T_A, TB.body(TB.rows(aaa, [20.0, 20.0, 20.0, 20.0, 20.0], TB.DAYS[:5])))]),
                     TB.archive(tmp_path / "fx7-b", [("fe", TB.T_AFTER, TB.body([], [TB.event(aaa, "SPLIT", "2026-01-08", "LATE", ratio=2.0)]))],
                                anchors=(("DS-E", "e"),)))
    b = TB.build(st)
    doc = BU.read_bundle(TB.write(BU.write_bundle, st, b.build_hash, tmp_path / "fx7-out")["path"]).document
    assert doc["events"] == [] and [(x["split_factor"], x["total_return_factor"]) for x in doc["bars"]] == [(1.0, 1.0)] * 5
    later = TB.build(st, cutoff=datetime(2026, 1, 30, tzinfo=UTC), hour=13)
    doc2 = BU.read_bundle(TB.write(BU.write_bundle, st, later.build_hash, tmp_path / "fx7-later")["path"]).document
    assert [x["split_factor"] for x in doc2["bars"]] == [2.0, 2.0, 2.0, 1.0, 1.0] and len(doc2["events"]) == 1


def test_FX08_an_event_of_another_provider_or_of_an_instrument_outside_the_series_changes_no_factor(tmp_path):
    aaa = TB.AAA
    base = TB.rows(aaa, [20.0, 20.0, 20.0, 20.0, 20.0], TB.DAYS[:5])
    st = TB.store_of(tmp_path, "fx8", TB.archive(tmp_path / "fx8-a", [("fa", TB.T_A, TB.body(base, [TB.event("SYN:OUT:2026-01-05", "SPLIT", "2026-01-07", "X1", ratio=2.0)]))]),
                     TB.archive(tmp_path / "fx8-o", [("fo", TB.T_A, TB.body([], [TB.event(aaa, "SPLIT", "2026-01-07", "X2", ratio=4.0)]))],
                                anchors=(("DS-O", "o"),), provider="OTH"))
    b = TB.build(st)
    out = TB.write(BU.write_bundle, st, b.build_hash, tmp_path / "fx8-out")
    doc = BU.read_bundle(out["path"]).document
    assert [(x["split_factor"], x["total_return_factor"]) for x in doc["bars"]] == [(1.0, 1.0)] * 5 and doc["events"] == []
    assert sorted((f["code"], f["instrument_id"]) for f in out["findings"]) == [("EVENT_OUTSIDE_SERIES", aaa), ("EVENT_OUTSIDE_SERIES", "SYN:OUT:2026-01-05")]
