"""
HDR-1 EC-1: the early-close-aware entry cutoff (CAL_CORRECTION_PLAN_r5.md section 2.4 as r7 re-bases it; execution_v8).
The entry SESSION_POLICY row is execution/engine.py::entry_session_policy: session_policy's base rule first (its BLOCK kept exactly), then the static
execution calendar (autorun/calendar.py): an uncovered date and a covered holiday refuse new entries, and the near-close cutoff is measured from the
calendar close (13:00 on an early close). OD-19 (a): an unreadable calendar BLOCKs. Exits keep session_policy unchanged (X-b).

  TE-1..TE-6   the cutoff on an early close, a normal day, an uncovered date, the exit path, a covered holiday and a configured near_close_minutes
  TE-7         the input keys on every path: the base keys and values kept, exactly three calendar keys added
  TE-8, TE-9   the real entry path (no intent, no POST at 12:50 on 2026-11-27) and the unchanged entry control ids (entry_controls_v2)
  TE-10        the marker, and the only execution -> autorun import of engine.py is inside entry_session_policy
  TE-12        the permanent EC-1 version-block rule (VERSION_BLOCKS_EC1 / VERSION_PINS_EC1, read live), in three test functions
  TE-13        OD-19 (a), with a calendar stub that raises, in this file only (no existing test is monkeypatched, R3)
TE-11 is the mutation run (mutation/ec1_mutants.json), not a test here.

M-E9 (the UTC date used instead of the New York date) is EQUIVALENT for every decision, and is recorded here, not killed (R4): inside 09:30-16:00
New York time the UTC date always equals the New York date (UTC-5 / UTC-4), and outside that window step 1 already BLOCKs with its own reason, so
the result and the reason never differ. Outside the session the three calendar record keys of a step-1 BLOCK may then describe the UTC date; no
decision reads them. test_ME9_* below records the in-session equality over the covered years; no out-of-contract fixture is invented to kill it.
All instants are fixed; New York times are written as UTC (EST is UTC-5 in November, December and January).
"""
import ast
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
import freeze_ledger as FL  # noqa: E402
from test_execution_60 import arm, ctl, cyc, entered, execution_config, go_ready, make_stack, no_execution_wire  # noqa: E402,F401 - the rig's two autouse fixtures
from test_setups_58 import FakeClock  # noqa: E402
from test_wave2_pra import digest, named_nodes, version_pin_problems  # noqa: E402 - read-only: both pin tables hash the same way (r5 2.3a)

sys.path.insert(0, str(ROOT))
import autorun  # noqa: E402
import execution as X  # noqa: E402
from autorun import calendar as CAL  # noqa: E402
from execution import engine as EN  # noqa: E402
from execution import exposure_gate as G  # noqa: E402
from decimal import Decimal  # noqa: E402

UTC = timezone.utc
OPEN = {"is_open": True}
KEYS = ("calendar", "calendar_close_minute", "calendar_minutes_to_close")


def ny(y, mo, d, h, mi, s=0):
    """A New York wall-clock instant in EST (UTC-5: every date used here), as an aware UTC datetime."""
    return datetime(y, mo, d, h, mi, s, tzinfo=UTC) + timedelta(hours=5)


def now_text(rel):
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def row(now, clock=OPEN, n=15):
    return EN.entry_session_policy(now, clock, n)


def with_keys(now, clock, n, calendar, close, mtc):
    return {**EN.session_policy(now, clock, n).input, "calendar": calendar, "calendar_close_minute": close, "calendar_minutes_to_close": mtc}


# ================================================================ TE-1 .. TE-6 ===================================================================

def test_TE1_a_covered_early_close_blocks_from_12_45_and_after_the_13_00_close():
    assert row(ny(2026, 11, 27, 12, 44, 59)).result == "PASS"
    r = row(ny(2026, 11, 27, 12, 45, 0))
    assert (r.control_id, r.result, r.reason) == ("SESSION_POLICY", "BLOCK", "within the final 15 minutes of the session (execution calendar close 13:00)")
    assert row(ny(2026, 11, 27, 12, 59)).result == "BLOCK"
    r = row(ny(2026, 11, 27, 13, 5), None)
    assert (r.result, r.reason) == ("BLOCK", "the session closed at 13:00 (execution calendar)")
    assert EN.session_policy(ny(2026, 11, 27, 13, 5), None, 15).result == "PASS"                  # the base rule alone: the gap EC-1 closes (F2)


def test_TE2_a_normal_day_keeps_the_base_rule_and_its_reason_text():
    assert row(ny(2026, 12, 1, 15, 44, 59)).result == "PASS"
    r, base = row(ny(2026, 12, 1, 15, 45, 0)), EN.session_policy(ny(2026, 12, 1, 15, 45, 0), OPEN, 15)
    assert (r.control_id, r.result, r.reason) == (base.control_id, base.result, base.reason) == ("SESSION_POLICY", "BLOCK", "within the final 15 minutes of the session")
    r = row(ny(2026, 12, 5, 10, 0))                                                                # a Saturday
    assert (r.result, r.reason) == ("BLOCK", "outside the US regular session")


def test_TE3_an_uncovered_date_refuses_new_entries_with_the_clock_open():
    r = row(ny(2029, 1, 2, 10, 0))                                                                 # uncovered in every table; the next extension migrates it
    assert not CAL.covered(date(2029, 1, 2)) and EN.session_policy(ny(2029, 1, 2, 10, 0), OPEN, 15).result == "PASS"
    assert (r.result, r.reason) == ("BLOCK", f"the execution calendar ({CAL.CALENDAR_VERSION}) does not cover 2029-01-02: new entries are refused")


def test_TE4_an_exit_at_12_50_on_the_early_close_is_still_sent(tmp_path):
    assert EN.session_policy(ny(2026, 11, 27, 12, 50), OPEN, 15).result == "PASS"                   # X-b: session_policy is untouched
    src = now_text("execution/service.py")
    exit_fn = ast.get_source_segment(src, named_nodes(src)["ExecutionService._maybe_submit_exit"])
    assert "session_policy(" in exit_fn and "entry_session_policy(" not in src
    st = make_stack(tmp_path, clock=FakeClock(ny(2026, 11, 27, 11, 0)))
    pv, pos = entered(st)
    inv = Decimal(pv.invalidation_price) - Decimal("0.50")
    st.x.price_fn = lambda sym: (inv, "TEST", st.clock.now.isoformat(timespec="seconds"))
    st.sim.set_price(pv.symbol, float(inv))
    st.clock.now = ny(2026, 11, 27, 12, 50)
    out = cyc(st, 1)
    assert out["summary"]["exits_decided"] == 1 and out["summary"]["exits_submitted"] == 1 and len(st.sim.posts) == 2
    assert st.x.store.position(pos.position_id).state == "EXIT_SUBMITTED"


def test_TE5_a_covered_holiday_blocks_when_the_broker_clock_is_unreadable():
    assert EN.session_policy(ny(2026, 11, 26, 10, 0), None, 15).result == "PASS"                    # F-NEW-1: the base rule alone
    r = row(ny(2026, 11, 26, 10, 0), None)
    assert (r.result, r.reason) == ("BLOCK", "the execution calendar lists 2026-11-26 as an exchange holiday")


def test_TE6_the_configured_near_close_minutes_is_honoured_on_the_early_close():
    assert row(ny(2026, 11, 27, 12, 29, 59), OPEN, 30).result == "PASS"
    r = row(ny(2026, 11, 27, 12, 30, 0), OPEN, 30)
    assert (r.result, r.reason) == ("BLOCK", "within the final 30 minutes of the session (execution calendar close 13:00)")


# ================================================================ TE-7: the input keys on every path ===========================================

def test_TE7_every_path_keeps_the_base_keys_and_adds_exactly_the_three_calendar_keys():
    v = CAL.CALENDAR_VERSION
    cases = [
        (ny(2026, 12, 5, 10, 0), OPEN, "BLOCK", (v, None, None)),                                  # step 1: a Saturday, the base "outside" reason
        (ny(2026, 12, 1, 15, 45, 0), OPEN, "BLOCK", (v, 960, 15.0)),                               # step 1: the base near-close BLOCK
        (ny(2026, 12, 1, 10, 0), {"is_open": False}, "BLOCK", (v, 960, 360.0)),                    # step 1: the broker clock closed
        (ny(2029, 1, 2, 10, 0), OPEN, "BLOCK", ("NOT_COVERED", None, None)),                       # step 2
        (ny(2026, 11, 26, 10, 0), None, "BLOCK", (v, None, None)),                                 # step 3
        (ny(2026, 11, 27, 12, 45, 0), OPEN, "BLOCK", (v, 780, 15.0)),                              # step 4: within the final minutes
        (ny(2026, 11, 27, 13, 5), None, "BLOCK", (v, 780, -5.0)),                                  # step 4: after the close
        (ny(2026, 11, 27, 12, 44, 59), OPEN, "PASS", (v, 780, 15.0)),                              # step 5
    ]
    for now, clock, result, (cal, close, mtc) in cases:
        r = row(now, clock)
        assert r.result == result and r.input == with_keys(now, clock, 15, cal, close, mtc), (now, r.reason, r.input)
        assert set(r.input) - set(EN.session_policy(now, clock, 15).input) == set(KEYS), now
    r = row(ny(2026, 11, 27, 12, 45, 0))
    assert (r.input["minutes_to_close"], r.input["calendar_close_minute"], r.input["calendar_minutes_to_close"]) == (195.0, 780, 15.0)   # r5 2.1 step 5


# ================================================================ TE-8, TE-9: the real entry path and the control ids ==========================

def _blocked(out, sym="SNDK"):
    return set((out["summary"].get("entries") or {}).get("blocked", {}).get(sym, []))


def test_TE8_the_scan_at_12_50_on_the_early_close_creates_no_intent_and_no_post(tmp_path):
    ok = make_stack(tmp_path / "before", clock=FakeClock(ny(2026, 11, 27, 12, 38)))
    arm(ok)
    out = cyc(ok)                                                                                  # 12:39:30: 20.5 minutes before the 13:00 close
    assert out["summary"]["entries"]["submitted"] == ["SNDK"] and len(ok.sim.posts) == 1
    st = make_stack(tmp_path / "after", clock=FakeClock(ny(2026, 11, 27, 12, 48)))
    arm(st)
    st.clock.now = ny(2026, 11, 27, 12, 50)
    st.proposals.evaluate("SNDK", st.clock.now, "TEST")
    out = cyc(st, 1)
    assert "SESSION_POLICY" in _blocked(out) and out["summary"]["entries"]["submitted"] == []
    assert st.sim.posts == [] and st.x.store.intents() == []
    c = ctl(st, "SESSION_POLICY")
    assert c["last_result"] == "BLOCK" and c["last_reason"] == "within the final 15 minutes of the session (execution calendar close 13:00)"
    assert c["last_input"]["calendar_close_minute"] == 780 and c["last_input"]["calendar"] == CAL.CALENDAR_VERSION


def test_TE9_entry_controls_returns_the_same_ids_in_the_same_order(tmp_path):
    st = make_stack(tmp_path, clock=FakeClock(ny(2026, 11, 27, 11, 0)))
    pv = go_ready(st, "SNDK")
    assert G.VERSION == "entry_controls_v2"
    for now in (ny(2026, 11, 27, 11, 2), ny(2026, 11, 27, 12, 50), ny(2029, 1, 2, 10, 0)):
        base = dict(now=now, mode="PAPER_AUTO", environment={"paper": True}, safety=None, proposal=pv, setup=st.setups.current("SNDK"))
        rows = EN.entry_controls(EN.EntryContext(**base))
        assert [c.control_id for c in rows] == list(G.ENTRY_CONTROLS_V1)
        assert [c.control_id for c in EN.entry_controls(EN.EntryContext(**base, exposure_gate=G.GateSettings(enabled=True), unified_portfolio=None))] == list(G.ENTRY_CONTROLS_V2)
        sp = next(c for c in rows if c.control_id == "SESSION_POLICY")
        assert sp == EN.entry_session_policy(now, None, 15) and set(KEYS) <= set(sp.input)


# ================================================================ TE-10: the marker and the import edge =========================================

def test_TE10_the_marker_and_the_only_autorun_import_of_engine_py_is_inside_entry_session_policy():
    assert EN.CALENDAR_CLOSE_CUTOFF == "cal_close_v1"
    tree = ast.parse(now_text("execution/engine.py"))
    found = []
    for top in tree.body:
        for n in ast.walk(top):
            if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "autorun" or isinstance(n, ast.Import) and any(a.name.split(".")[0] == "autorun" for a in n.names):
                found.append((getattr(top, "name", None), ast.unparse(n)))
    assert found == [("entry_session_policy", "from autorun import calendar as CAL")]
    fn = named_nodes(now_text("execution/engine.py"))["entry_session_policy"]
    tries = [t for t in fn.body if isinstance(t, ast.Try)]
    assert len(tries) == 1 and isinstance(tries[0].body[0], ast.ImportFrom) and tries[0].body[0].module == "autorun"


# ================================================================ TE-12: the permanent EC-1 version-block rule ==================================

def ec1_block_hashes(text_of) -> dict:
    """FL.VERSION_BLOCKS_EC1 hashed exactly as tests/test_wave2_pra.py's block_hashes hashes VERSION_BLOCKS_W2A."""
    out = {}
    for key in FL.VERSION_BLOCKS_EC1:
        rel, name = key.split("::")
        text = text_of(rel)
        node = named_nodes(text).get(name) if text is not None else None
        out[key] = digest(node) if node is not None else "ABSENT"
    return out


def test_TE12a_every_ec1_version_block_hashes_as_its_current_version_pins_it():
    assert version_pin_problems(FL.VERSION_PINS_EC1, X.VERSION, ec1_block_hashes(now_text)) == []


def test_TE12b_the_ec1_blocks_are_listed_disjoint_from_w2a_and_every_table_has_exactly_their_keys():
    required = {"execution/engine.py::entry_session_policy", "execution/engine.py::minutes_to_close", "autorun/calendar.py::covered", "autorun/calendar.py::close_minute"}
    blocks = set(FL.VERSION_BLOCKS_EC1)
    assert required <= blocks and len(blocks) == len(FL.VERSION_BLOCKS_EC1)
    assert blocks.isdisjoint(FL.VERSION_BLOCKS_W2A)
    assert X.VERSION in FL.VERSION_PINS_EC1 and set(FL.VERSION_PINS_EC1["execution_v8"]) == blocks
    for version, table in FL.VERSION_PINS_EC1.items():
        assert set(table) == blocks, version
    for key in FL.VERSION_BLOCKS_EC1:
        rel, name = key.split("::")
        assert name in named_nodes(now_text(rel)), key                                              # every listed block exists live


def test_TE12c_every_engine_function_entry_session_policy_calls_by_name_is_a_listed_block():
    tree = ast.parse(now_text("execution/engine.py"))
    module_fns = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    fn = named_nodes(now_text("execution/engine.py"))["entry_session_policy"]
    called = {c.func.id for c in ast.walk(fn) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
    listed = {k.split("::")[1] for k in FL.VERSION_BLOCKS_W2A + FL.VERSION_BLOCKS_EC1 if k.startswith("execution/engine.py::")}
    assert "session_policy" in called and called & module_fns <= listed, sorted(called & module_fns - listed)


# ================================================================ TE-13: OD-19 (a), a calendar that cannot be read ==============================

class _Calendar:
    """A stand-in for autorun.calendar whose `where` read raises `exc` (the import or a lookup can fail: in contract)."""
    CALENDAR_VERSION = CAL.CALENDAR_VERSION

    def __init__(self, where, exc):
        self.where, self.exc = where, exc

    def covered(self, d):
        if self.where == "covered":
            raise self.exc
        return CAL.covered(d)

    def close_minute(self, d):
        if self.where == "close_minute":
            raise self.exc
        return CAL.close_minute(d)


def test_TE13_an_unreadable_calendar_blocks_new_entries_with_an_auditable_row(monkeypatch):
    now = ny(2026, 11, 27, 11, 0)
    unreadable = with_keys(now, OPEN, 15, "UNREADABLE", None, None)
    for where in ("covered", "close_minute"):
        monkeypatch.setattr(autorun, "calendar", _Calendar(where, RuntimeError("table damaged")))
        r = row(now)
        assert (r.control_id, r.result, r.reason) == ("SESSION_POLICY", "BLOCK", "the execution calendar is unreadable: new entries are refused"), where
        assert r.input == unreadable, where
        sat = row(ny(2026, 12, 5, 10, 0))                                                          # a step-1 BLOCK keeps its base reason; only the keys say UNREADABLE
        assert (sat.result, sat.reason) == ("BLOCK", "outside the US regular session") and sat.input == with_keys(ny(2026, 12, 5, 10, 0), OPEN, 15, "UNREADABLE", None, None)
    monkeypatch.delattr(autorun, "calendar")
    monkeypatch.setitem(sys.modules, "autorun.calendar", None)                                    # the function-level import itself fails
    r = row(now)
    assert (r.result, r.reason, r.input) == ("BLOCK", "the execution calendar is unreadable: new entries are refused", unreadable) and [(s.result, s.reason, s.input) for s in [row(ny(2026, 12, 5, 10, 0))]] == [("BLOCK", "outside the US regular session", with_keys(ny(2026, 12, 5, 10, 0), OPEN, 15, "UNREADABLE", None, None))]   # fix2 L-1: the import fault on a base-BLOCK instant keeps the base reason, with the UNREADABLE keys


def test_TE13_a_keyboard_interrupt_is_not_swallowed(monkeypatch):
    monkeypatch.setattr(autorun, "calendar", _Calendar("covered", KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        row(ny(2026, 11, 27, 11, 0))
    monkeypatch.setattr(autorun, "calendar", _Calendar("close_minute", KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        row(ny(2026, 11, 27, 11, 0))


# ================================================================ M-E9: the documented equivalence ===============================================

def test_ME9_equivalence_inside_the_session_the_utc_date_is_the_new_york_date():
    from setups.market_hours import session_date
    d = date(2026, 1, 1)
    while d.year in CAL.COVERED_YEARS:
        if d.weekday() < 5:
            for h, m, s in ((9, 30, 0), (15, 59, 59)):
                local = datetime(d.year, d.month, d.day, h, m, s)
                for off in (4, 5):                                                                 # EDT and EST
                    t = (local + timedelta(hours=off)).replace(tzinfo=UTC)
                    if EN.session_policy(t, None, 15).input["regular_session"]:
                        assert t.date() == session_date(t), t
        d += timedelta(days=1)
