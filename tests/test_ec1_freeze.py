"""
HDR-1 EC-1 (the early-close-aware entry cutoff, execution_v8): the freeze pins of stage EC1 (CAL_CORRECTION_PLAN_r5.md section 2.7 items 1-11, as
r6, r7 and r7 erratum 1 re-base them). BASE_EC1 is the AO r2 commit 65490536 (the restage).
  F01E  the change set since BASE_EC1 is exactly NEW_EC1 + EDITED_EC1 (untracked files included), nothing is deleted, nothing is hidden under
        execution/, autorun/ or tests/; the SEMANTIC_EC1 reasons state live effects
  F02E  the exact line operations of the four production files; session_policy and minutes_to_close are AST-identical to the base
  F03*  item 3: the v8 table and the EC-1 table equal the live block hashes (F03E, Windows-authoritative: OD-23), v8 moves exactly entry_controls,
        VERSION_BLOCKS_EC1 is the declared tuple, VERSION_PINS_EC1 equals this file's independent literal, the W2A blocks and the v1-v7 tables are the base's
  F04E  FV.frozen_hash() and both CONTRACT_HASH values are unchanged (FC-0)
  F05E  UNTOUCHED_MDA / UNTOUCHED_REC / UNTOUCHED_GATE minus EC-1's files equal BASE_EC1 live; MD-A's directories and FROZEN_LIVE_I1 differ only in EC-1's files
  F06E  the pre_ec1 sites are exactly erratum 1 point 2's three, by file and exact line text
  F07E  the CI delta (two additions) and the live count
  F08E  the design-7a proofs (R5) and every in-place edit undone exactly; every changed older test definition is declared
  F09E  the marker; F10E the execution -> autorun import edge of engine.py; F11E the :1351 pair (r5 L-1)
  F12E  the ledger changes only the EC1 block, its two helpers and the re-hashed entries
"""
import ast
import difflib
import hashlib
import json
import re
# git is read only through test_recovery_freeze's _git and at (hdr1-ec1-fix1, AUTH COORD_274 option A)
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import freeze_ledger as FL  # noqa: E402
import test_ao_freeze as TAO  # noqa: E402
import test_gate_freeze as TG  # noqa: E402
import test_i1_freeze as TI  # noqa: E402
import test_mda_freeze as TMA  # noqa: E402
import test_mdb_freeze as TMB  # noqa: E402
import test_ex06_freeze as TX  # noqa: E402
import test_recovery_freeze as TR  # noqa: E402
from test_wave2_pra import block_hashes, digest, named_nodes  # noqa: E402 - read-only

sys.path.insert(0, str(ROOT))
from execution import engine as EN  # noqa: E402

SCRATCH = ("scratchpad/", "runtime/", "data/market_intel", "logs/", "browser_tests/artifacts/")
PROD_EC1 = {"execution/engine.py", "execution/__init__.py", "autorun/calendar.py", "autorun/session.py"}
ENGINE_194_OLD = "    out.append(session_policy(c.now, c.broker_clock, c.near_close_minutes))"
ENGINE_194_NEW = "    out.append(entry_session_policy(c.now, c.broker_clock, c.near_close_minutes))"
ENGINE_BLOCK_SHA256 = "41e8e48eb7749c67e9491458e9f91d6eeff7d3f6d89974c806afb0f4a3b54333"                                                           # sha256 of the reviewed text after line 388 (task r6: migration (b) rests on it)
INIT_15_NEW = ('VERSION = "execution_v8"  # HDR-1 EC-1: the entry SESSION_POLICY row measures the near-close cutoff from autorun/calendar.py and refuses '
               'uncovered dates and covered holidays; a new 6.10A cohort')
CAL_7_NEW = "an order by itself: the executor's entry SESSION_POLICY row (HDR-1 EC-1) reads `covered` and `close_minute` and decides, with the broker clock when it is read."
SESSION_9_NEW = "Recording and arming policy only: new entries stay regular-session only through the executor's SESSION_POLICY control; nothing here"
HARNESS_K06_NEW = ['    s.b.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "no-preference"}]})',
                   '    s.pump(0.3)   # the plain reading sets its own preference: a machine with animations off reports reduce']   # AO-K06 (CI run 47252271665): the plain reading sets no-preference itself
BLOCKS_EC1 = ("execution/engine.py::entry_session_policy", "execution/engine.py::minutes_to_close", "autorun/calendar.py::covered", "autorun/calendar.py::close_minute")
PINS_EC1_V8 = {                                                                            # the independent literal (r5 2.3a residual; M-E14): never derived from FL
    "execution/engine.py::entry_session_policy": "64a59559cdfa10e9507ef4d840d886aa6765bc2960baac08dce1b000d0cc2560",
    "execution/engine.py::minutes_to_close": "ce555aa48e262143f611603777015219617486541d2a4e99bfd40f651789107b",
    "autorun/calendar.py::covered": "bbe870bbc33b00fb89803cb5d49fa9b93ac8c6160a2f524af5b215c93554ea01",
    "autorun/calendar.py::close_minute": "d6011834fef1ebdc8c56ef8d450413f8e26880c74bd320d6f3b16efad7ba0474",
}
ENTRY_CONTROLS_V8 = "d580a188305028909ed19ba2bd665d2e7fd07b09fa52e3a7734fca9456f106fa"
PRE_EC1_SITES = {                                                                          # erratum 1 point 2: (file, line) -> the exact line text
    ("tests/test_forward_paper_610a.py", 1441): "        assert not [l for l in post(rel).splitlines() if l not in set(FL.undo_w1(rel, FL.pre_w2a(rel, FL.pre_w2b(rel, FL.pre_w2c(rel, FL.pre_ex06(rel, FL.pre_gate(rel, FL.pre_rec(rel, FL.pre_ao(rel, FL.pre_ec1(rel, now_text(rel)))))))))).splitlines())], rel   # a later stage keeps every line Stage 6.10A left (Wave 1's declared config.py edit undone first)",
    ("tests/test_unified_exposure_gate_691.py", 662): "        assert not [l for l in post(rel).splitlines() if l not in set(FL.undo_w1(rel, FL.pre_w2a(rel, FL.pre_w2b(rel, FL.pre_w2c(rel, FL.pre_ex06(rel, FL.pre_panel(rel, FL.pre_j04(rel, FL.pre_gate(rel, FL.pre_rec(rel, FL.pre_ao(rel, FL.pre_ec1(rel, _now(rel)))))))))))).splitlines())], rel   # Stage 6.10A keeps every line Stage 6.9.1 left (Wave 1's declared config.py edit undone first)",
    ("tests/test_wave2_prc.py", 211): "    bh2, bh3 = block_hashes(lambda rel: None if rel in FL.NEW_EXEC1 | FL.NEW_B1 | FL.NEW_HDR4A | FL.NEW_HDR4B | FL.NEW_M4A | FL.NEW_EC1 else at_base(rel)), block_hashes(lambda rel: FL.pre_gate(rel, FL.pre_rec(rel, FL.pre_ao(rel, FL.pre_ec1(rel, now_text(rel))))))",
}
MDA_SECURITY_PINS = ("tests/test_ex06_local_gate.py", "tests/test_xss01_freeze.py", "tests/test_xss01_csp.py", "tests/frontend/xss01_app_js.test.cjs", "tests/test_stop_latch_read.py",
                     "tests/frontend/stop_priority.test.cjs", "tests/test_stop_order_gate.py", "tests/frontend/stop_gate_copy.test.cjs", "tests/test_bot_position_recovery.py",
                     "tests/frontend/recovery_activity.test.cjs")                         # tests/test_mda_freeze.py F06A's loop
REASONS_R6 = {                                                                             # task r6 (K4b, K7, K2b): the reason texts that follow the id
    "tests/test_dynamic_universe_610c.py::test_I01_no_live_module_imports_the_dynamic_universe_and_the_live_coverage_files_are_byte_identical_to_the_base":
        "freeze bookkeeping (task r6, migration (a)): the live-coverage check gains SEMANTIC_EC1, the escape that every semantic stage from W1 to REC added on this line, because EC-1 changes execution/engine.py on purpose; the dynamic-universe import check and every other comparison of the function are unchanged",
    "tests/test_wave1_safety_remediation.py::test_F01_the_change_set_is_exactly_the_declared_files_and_no_strategy_market_data_broker_or_research_file_changed":
        "freeze bookkeeping (task r6, migration (b)): Wave 1's change-set union gains EC-1's declared files, and its rule-file pin excludes execution/engine.py, which EC-1 declares in SEMANTIC_EC1 for good, as the risk controls panel's carve-out does for safety/engine.py; EC-1's change of execution/engine.py is pinned by tests/test_ec1_freeze.py F02E (every base line, the new line 194, the appended block and nothing after it), and execution/broker.py, safety/engine.py, proposals/engine.py and proposals/__init__.py stay pinned as before",
    "tests/test_ex06_freeze.py::=EC1_MOVED":
        "design 7a: the files EC-1 edits (EDITED_EC1 minus this file) are read at BASE_EC1 (main before EC-1) by EX-06's freeze test, after the files C1 edits (task r6, K2b)",
    "tests/test_ex06_freeze.py::at_ec1": "design 7a: EX-06's reader of a file at the fixed commit BASE_EC1 (main before EC-1), for the files EC-1 edits (task r6, K2b)",
    "tests/test_ex06_freeze.py::now_text":
        "design 7a: a file C1 edits is still read at BASE_EXEC1, a file that only EC-1 edits is read at BASE_EC1, and every other file still reads the working tree (task r6, K2b)",
}
CHAIN_OLD, CHAIN_NEW ="FL.undo_ao(rel, now_text(rel))", "FL.undo_ao(rel, FL.undo_ec1(rel, now_text(rel)))"
ACC_OLD = 'FL.undo_ao("tests/test_forward_paper_610a.py", (ROOT / "tests" / "test_forward_paper_610a.py").read_text(encoding="utf-8"))'
ACC_NEW = 'FL.undo_ao("tests/test_forward_paper_610a.py", FL.undo_ec1("tests/test_forward_paper_610a.py", (ROOT / "tests" / "test_forward_paper_610a.py").read_text(encoding="utf-8")))'


def _git(*a):
    return TR._git(*a)                                                                         # the same call: git, cwd ROOT, capture_output, text, check=True


def at(commit, rel):
    return TR.at(commit, rel)


def at_base(rel):
    return at(FL.BASE_EC1, rel)


B5_MOVED = tuple(sorted(FL.EDITED_B5 - {"tests/test_ec1_freeze.py"}))   # B5 (design 7a): its edited files, read at BASE_B5


def at_b5(rel):
    return at(FL.BASE_B5, rel)


T1_MOVED = tuple(sorted(FL.EDITED_T1 - {"tests/test_ec1_freeze.py"}))   # Train 1 (design 7a): its edited files, read at BASE_T1
T2_MOVED = tuple(sorted(FL.EDITED_T2 - {"tests/test_ec1_freeze.py"}))   # Train 2 (design 7a): its edited files, read at BASE_T2
T3_MOVED = tuple(sorted(FL.EDITED_T3 - {"tests/test_ec1_freeze.py"}))   # Train 3 (design 7a): its edited files, read at BASE_T3


def now_text(rel):
    if rel in B5_MOVED:
        return at_b5(rel)
    if rel in T1_MOVED:
        return at(FL.BASE_T1, rel)
    if rel in T2_MOVED:
        return at(FL.BASE_T2, rel)
    if rel in T3_MOVED:
        return at(FL.BASE_T3, rel)
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def changed_files():
    # B5 (design 7a): EC-1's side is the fixed diff from BASE_EC1 to BASE_B5; the working tree's change set belongs to tests/test_b5_freeze.py
    return set(_git("diff", "--name-only", FL.BASE_EC1, FL.BASE_B5).split())


def ec1_block_hashes(text_of) -> dict:
    out = {}
    for key in FL.VERSION_BLOCKS_EC1:
        rel, name = key.split("::")
        node = named_nodes(text_of(rel)).get(name)
        out[key] = digest(node) if node is not None else "ABSENT"
    return out


# ============================================================================================================ F01E (item 1)
def test_F01E_the_change_set_is_exactly_the_declared_files_with_no_deletion_and_nothing_hidden():
    assert FL.BASE_EC1 == "654905362d597e40357df08311cda0eedd0bb83a" and _git("cat-file", "-e", f"{FL.BASE_EC1}^{{commit}}") == ""
    changed = changed_files()
    assert changed == FL.NEW_EC1 | FL.EDITED_EC1, {"unexpected": sorted(changed - FL.NEW_EC1 - FL.EDITED_EC1), "missing": sorted((FL.NEW_EC1 | FL.EDITED_EC1) - changed)}
    in_base = set(_git("ls-tree", "-r", "--name-only", FL.BASE_EC1).split())
    assert {p for p in changed if p not in in_base} == FL.NEW_EC1 == {"tests/test_ec1_close_cutoff.py", "tests/test_ec1_freeze.py"}
    assert {p for p in changed if p in in_base} == FL.EDITED_EC1 and len(FL.EDITED_EC1) == 42
    assert {"tests/test_dynamic_universe_610c.py", "tests/test_ex06_freeze.py"} <= FL.EDITED_EC1                      # task r6: migration (a) and K2b
    assert not _git("diff", "--name-only", "--diff-filter=D", FL.BASE_EC1).split()
    assert TI.hidden_files(("execution", "autorun", "tests")) == set() and not [(rel, l) for rel in sorted(changed) for base in [set(at_base(rel).splitlines()) if rel in in_base else set()] for l in now_text(rel).splitlines() if l not in base and re.match(r"^\s*(#|//|<!--)\s*(>>>|<<<) ", l)]   # fix2 M-2: EX-06 F01X's marker rule, re-asserted on the live files (the R1 takeover of K2b)
    assert {p for p in FL.EDITED_EC1 if not p.startswith(("tests/", ".github/", "browser_tests/"))} == PROD_EC1 == set(FL.SEMANTIC_EC1)
    assert {p for p in FL.EDITED_EC1 if p.startswith("browser_tests/")} == {"browser_tests/ao_terminal_flows.py"}
    base, now, ops = _ops("browser_tests/ao_terminal_flows.py")                                  # exactly the two declared lines are inserted, nothing else changes
    assert ops == [(1012, 1012, 1012, 1014)] and now[1012:1014] == HARNESS_K06_NEW, ops
    assert {p for p in FL.EDITED_EC1 if p.startswith(".github/")} == {".github/ci/pytest_groups.json"} and "autorun/__init__.py" not in FL.EDITED_EC1
    assert FL.INSTRUMENTATION_EC1 == {} and FL.NEW_LEDGER_EC1 == set()
    assert all(len(v) > 60 and "no behaviour change" not in v for v in FL.SEMANTIC_EC1.values())
    engine = FL.SEMANTIC_EC1["execution/engine.py"]
    assert all(w in engine for w in ("unreadable", "calendar, calendar_close_minute and calendar_minutes_to_close", "13:00", "exchange holiday", "does not cover", "session_policy unchanged"))
    assert "execution_v8" in FL.SEMANTIC_EC1["execution/__init__.py"] and "entry_controls" in FL.SEMANTIC_EC1["execution/__init__.py"]
    for rel in ("autorun/calendar.py", "autorun/session.py"):
        assert FL.SEMANTIC_EC1[rel].endswith("the comment at autorun/__init__.py:28 still says 'the executor's unchanged SESSION_POLICY control'; it is left for the next stage that edits that file"), rel


# ============================================================================================================ F02E (item 2)
def _ops(rel):
    base, now = at_base(rel).split("\n"), now_text(rel).split("\n")
    ops = [(i1, i2, j1, j2) for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base, now, autojunk=False).get_opcodes() if tag != "equal"]
    return base, now, ops


def test_F02E_the_production_line_operations_are_exact_and_session_policy_is_ast_identical():
    raw = (ROOT / "execution" / "engine.py").read_bytes().decode("utf-8")                    # raw from the working tree: no FL.view, no layered reader, no pre_ec1
    base = TR.at(FL.BASE_EC1, "execution/engine.py").split("\n")                               # git show BASE_EC1:execution/engine.py (exit 0 asserted, utf-8; that blob holds no CR)
    now = raw.split("\n")                                                                          # fix2 M-1: no newline normalisation, so a CR anywhere in lines 1-388 fails the line checks below
    assert len(base) == 389 and base[388] == "" and base[193] == ENGINE_194_OLD
    assert now[:193] == base[:193] and now[194:388] == base[194:388] and now[193] == ENGINE_194_NEW   # lines 1-193 and 195-388 are the base's; line 194 is the new line
    block = (ROOT / "execution" / "engine.py").read_bytes().split(b"\n", 388)[388]                  # fix2 M-1: the raw bytes after the 388th line feed, with no newline normalisation (notes r7:52)
    assert block.startswith(b"\n\nCALENDAR_CLOSE_CUTOFF = ") and hashlib.sha256(block).hexdigest() == ENGINE_BLOCK_SHA256
    b, n = TR.module_defs(at_base("execution/engine.py")), TR.module_defs(now_text("execution/engine.py"))
    assert set(n) - set(b) == {"=CALENDAR_CLOSE_CUTOFF", "entry_session_policy"} and set(b) <= set(n)
    assert {k for k in b if b[k] != n[k]} == {"entry_controls"}
    assert TR.unnamed(now_text("execution/engine.py")) == TR.unnamed(at_base("execution/engine.py"))     # no import or other statement added at module level
    tail = ast.parse("\n".join(now[388:])).body
    assert [type(t).__name__ for t in tail] == ["Assign", "FunctionDef"] and tail[1].name == "entry_session_policy"
    bn, nn = named_nodes(at_base("execution/engine.py")), named_nodes(now_text("execution/engine.py"))
    for name in ("session_policy", "minutes_to_close"):
        assert ast.dump(bn[name]) == ast.dump(nn[name]), name
    for rel, line, text in (("execution/__init__.py", 15, INIT_15_NEW), ("autorun/calendar.py", 7, CAL_7_NEW), ("autorun/session.py", 9, SESSION_9_NEW)):
        base, now, ops = _ops(rel)
        assert ops == [(line - 1, line, line - 1, line)] and now[line - 1] == text, (rel, ops)
    assert at_base("autorun/session.py").split("\n")[8].replace("executor's unchanged SESSION_POLICY", "executor's SESSION_POLICY") == SESSION_9_NEW
    for rel in ("autorun/calendar.py", "autorun/session.py"):
        assert [ast.dump(s) for s in ast.parse(now_text(rel)).body[1:]] == [ast.dump(s) for s in ast.parse(at_base(rel)).body[1:]], rel   # the code AST is identical
    cal = at_base("autorun/calendar.py").split("\n")
    assert now_text("autorun/calendar.py").split("\n")[5] == cal[5] and now_text("autorun/calendar.py").split("\n")[8] == cal[8] and "OD-DG-4" in cal[8]
    assert named_nodes(now_text("autorun/calendar.py"))["=CALENDAR_VERSION"].value.value == "nyse_2026_2027_v1"
    for rel in FL.SEMANTIC_EC1:
        assert FL.pre_ec1(rel, now_text(rel)) == at_base(rel) and now_text(rel) != at_base(rel), rel
    assert FL.pre_ec1("config.py", "x") == "x"


# ============================================================================================================ F03 (item 3)
def test_F03E_the_v8_table_and_the_ec1_table_equal_the_live_block_hashes():
    assert FL.VERSION_PINS_W2A["execution_v8"] == block_hashes(now_text)
    assert FL.VERSION_PINS_EC1["execution_v8"] == ec1_block_hashes(now_text)


def test_F03M_execution_v8_moves_exactly_entry_controls_against_execution_v7():
    v7, v8 = FL.VERSION_PINS_W2A["execution_v7"], FL.VERSION_PINS_W2A["execution_v8"]
    assert set(v8) == set(v7) == set(FL.VERSION_BLOCKS_W2A)
    assert {k for k in v8 if v8[k] != v7[k]} == {"execution/engine.py::entry_controls"} and v8["execution/engine.py::entry_controls"] == ENTRY_CONTROLS_V8


def test_F03B_version_blocks_ec1_is_exactly_the_declared_tuple():
    assert FL.VERSION_BLOCKS_EC1 == BLOCKS_EC1


def test_F03L_version_pins_ec1_has_one_table_and_equals_the_independent_literal():
    assert set(FL.VERSION_PINS_EC1) == {"execution_v8"} and FL.VERSION_PINS_EC1 == {"execution_v8": PINS_EC1_V8}


def _table_statements(text):
    """Every top-level statement that names VERSION_BLOCKS_W2A or VERSION_PINS_W2A (as a target or a value), as AST dumps, in order."""
    out = []
    for n in ast.parse(text).body:
        if any(isinstance(x, ast.Name) and x.id in ("VERSION_BLOCKS_W2A", "VERSION_PINS_W2A") for x in ast.walk(n)):
            out.append(ast.dump(n))
    return out


def test_F03W_the_w2a_blocks_and_the_v1_to_v7_tables_equal_their_base_values():
    base, now = _table_statements(at_base("tests/freeze_ledger.py")), _table_statements(now_text("tests/freeze_ledger.py"))
    assert now[:-1] == base and len(base) == 7                                                  # every base statement of both tables, unchanged and in order
    last = ast.parse(now_text("tests/freeze_ledger.py")).body
    v8 = [n for n in last if ast.dump(n) == now[-1]][0]
    assert ast.unparse(v8.targets[0]) == "VERSION_PINS_W2A['execution_v8']" and v8.value.keys[0] is None and ast.unparse(v8.value.values[0]) == "VERSION_PINS_W2A['execution_v7']"
    assert [ast.literal_eval(k) for k in v8.value.keys[1:]] == ["execution/engine.py::entry_controls"]
    assert set(FL.VERSION_PINS_W2A) == {f"execution_v{i}" for i in range(1, 9)}
    assert "VERSION_PINS_EC1" not in at_base("tests/freeze_ledger.py") and "VERSION_BLOCKS_EC1" not in at_base("tests/freeze_ledger.py")


# ============================================================================================================ F04E (item 4)
def test_F04E_the_frozen_controls_hash_and_both_contract_hashes_are_unchanged():
    import config, forward_validation as FV, setups as S, execution as X                      # in this process (hdr1-ec1-fix1); the clean-process form of
    from execution import exposure_gate as G                                                   # this check stays in the 18 unchanged FC-0 tests of the suite
    assert {m.__name__: Path(m.__file__).resolve() for m in (config, FV, S, X, G)} == {"config": ROOT / "config.py", "forward_validation": ROOT / "forward_validation" / "__init__.py", "setups": ROOT / "setups" / "__init__.py", "execution": ROOT / "execution" / "__init__.py", "execution.exposure_gate": ROOT / "execution" / "exposure_gate.py"}
    assert [FV.frozen_hash(), G.contract_hash(G.from_config(config)), G.contract_hash(G.GateSettings(enabled=True))] == ["b5d4a56ef5bba61f8250b3cd25182cc1655738adf0605a77671fd029883f8530",
                                  "2552bd6639f691b828624250665519cc90c4a00da7f70893dbb635f7551006fa",
                                  "d2819342f6c8ccb1cd4a0ce2bfb5d1b0664f2453770c3e6736f7be420a17aed4"]
    assert now_text("forward_validation/__init__.py") == at_base("forward_validation/__init__.py") and now_text("config.py") == at_base("config.py")


# ============================================================================================================ F05E (item 5)
def test_F05E_the_untouched_sets_and_the_frozen_directories_differ_only_in_ec1s_declared_files():
    declared = FL.NEW_EC1 | FL.EDITED_EC1
    for name, files in (("UNTOUCHED_MDA", TMA.UNTOUCHED_MDA), ("UNTOUCHED_REC", TR.UNTOUCHED_REC), ("UNTOUCHED_GATE", TG.UNTOUCHED_GATE)):
        assert "execution/engine.py" in files, name
        for rel in files:
            if rel not in declared:
                assert now_text(rel) == at_base(rel), (name, rel)                                   # live: EC-1 did not touch it
    assert {r for r in TMA.UNTOUCHED_MDA if r in declared} == {"execution/engine.py", "autorun/calendar.py", "tests/test_bot_position_recovery.py"}
    assert set(_git("diff", "--name-only", FL.BASE_EC1, "--", "execution", "autorun").split()) == PROD_EC1
    assert _git("diff", "--quiet", FL.BASE_EC1, FL.BASE_B5, "--", "safety", "paper", "setups", "proposals", "trader_view", "database", "market_intel", "market_scan",
                "research_data", "strategy_validation", "swing_eval", "swing_pullback", "config.py", "api", "frontend", "data") == ""
    assert set(_git("diff", "--name-only", FL.BASE_EC1, "--", *TI.FROZEN_LIVE_I1, *(f":(exclude){p}" for p in sorted(FL.NEW_T1 | FL.EDITED_T1 | FL.NEW_T2 | FL.EDITED_T2))).split()) == {"execution/engine.py", "execution/__init__.py"}
    assert not [p for p in _git("ls-files", "--others", "--exclude-standard", "--", "execution", "autorun", *TI.FROZEN_LIVE_I1).split() if not p.startswith(SCRATCH) and p not in FL.NEW_T1 | FL.NEW_T2]


# ============================================================================================================ F06E (item 6)
def test_F06E_pre_ec1_is_innermost_at_exactly_the_three_declared_sites():
    found = {}
    for p in sorted((ROOT / "tests").glob("*.py")):
        rel = p.relative_to(ROOT).as_posix()
        if rel in FL.NEW_EC1 or rel == "tests/freeze_ledger.py":
            continue
        for i, line in enumerate(now_text(rel).split("\n"), 1):
            if "pre_ec1(" in line:
                found[(rel, i)] = line
    assert found == PRE_EC1_SITES, sorted(set(found) ^ set(PRE_EC1_SITES))
    for (rel, i), line in PRE_EC1_SITES.items():
        assert re.search(r"FL\.pre_rec\(rel, FL\.pre_ao\(rel, FL\.pre_ec1\(rel, (now_text|_now)\(rel\)\)\)\)", line), rel   # innermost, inside pre_rec and pre_ao
        assert "pre_ec1(" not in at_base(rel) and FL.undo_ec1(rel, now_text(rel)).split("\n")[i - 1] == at_base(rel).split("\n")[i - 1] != line, rel


# ============================================================================================================ F07E (item 7)
def test_F07E_the_ci_manifest_gains_exactly_the_two_new_files_and_the_live_count_holds():
    doc, base_doc = json.loads(now_text(".github/ci/pytest_groups.json")), json.loads(at_base(".github/ci/pytest_groups.json"))
    groups, base_groups = doc["groups"], base_doc["groups"]
    assert doc["_doc"] == base_doc["_doc"] and set(groups) == set(base_groups)
    assert {g: v for g, v in groups.items() if g not in ("core", "execution")} == {g: v for g, v in base_groups.items() if g not in ("core", "execution")}
    i = base_groups["core"]["files"].index("test_i1_freeze.py") + 1
    assert groups["core"] == {**base_groups["core"], "files": base_groups["core"]["files"][:i] + ["test_ec1_freeze.py"] + base_groups["core"]["files"][i:]}
    assert groups["execution"] == {**base_groups["execution"], "files": base_groups["execution"]["files"] + ["test_ec1_close_cutoff.py"]}
    assert FL.ledger_at(FL.BASE_B5)[".github/ci/pytest_groups.json"] == FL.sha(now_text(".github/ci/pytest_groups.json"))   # B5 (design 7a): EC-1's hash against its text, both at BASE_B5
    h = TI._ci_helper()
    total = sum(len(v["files"]) for v in h.load().values())
    assert h.problems(h.load()) == [] and total == sum(len(v["files"]) for v in base_groups.values()) + 2 + len({p for p in FL.NEW_B5 | FL.NEW_T1 | FL.NEW_T2 | FL.NEW_T3 if p.startswith("tests/test_")}) == len(h.discovered())


# ============================================================================================================ F08E (item 8)
def test_F08E_design_7a_every_re_pointed_test_reads_ec1s_files_at_base_ec1_and_every_edit_is_undone_exactly():
    edited_tests = {p for p in FL.EDITED_EC1 if p.startswith("tests/") and p.endswith(".py")} - {"tests/freeze_ledger.py"}
    assert set(FL.UNDO_EC1) == edited_tests and len(edited_tests) == 35,sorted(set(FL.UNDO_EC1) ^ edited_tests)
    assert [len(FL.UNDO_EC1[r]) for r in ("tests/test_dynamic_universe_610c.py", "tests/test_wave1_safety_remediation.py", "tests/test_ex06_freeze.py")] == [2, 2, 1]   # task r6: K4b, K1 + K7, K2b
    for rel in sorted(FL.UNDO_EC1):
        now, base = now_text(rel), at_base(rel)
        for old, new in FL.UNDO_EC1[rel]:
            assert now.count(new) == 1 and base.count(old) >= 1, (rel, new[:120])
        assert FL.undo_ec1(rel, now) == base, rel                                               # R5: the re-pointed text with the undo applied is the test at BASE_EC1
        assert TR.unnamed(FL.undo_ec1(rel, now)) == TR.unnamed(base), rel
    chains = [(rel, old, new) for rel, pairs in FL.UNDO_EC1.items() for old, new in pairs if "FL.undo_ec1(" in new]
    assert len(chains) == 6, len(chains)
    for rel, old, new in chains:                                                                # K3: undo_ec1 innermost, inside undo_ao
        assert new == (old.replace(ACC_OLD, ACC_NEW) if rel == "tests/test_wave2_pra_accounting.py" else old.replace(CHAIN_OLD, CHAIN_NEW)) != old, rel
        assert any(old in n for _, n in FL.UNDO_AO[rel]), rel                                   # within AO's chain string, so the paren count is pinned
    for mod, own in ((TMA, "tests/test_mda_freeze.py"), (TG, "tests/test_gate_freeze.py"), (TR, "tests/test_recovery_freeze.py")):
        assert set(mod.EC1_MOVED) == FL.EDITED_EC1 - {own} and len(mod.EC1_MOVED) == len(set(mod.EC1_MOVED)), own
        src = now_text(own)
        assert "def at_ec1(rel):\n    return at(FL.BASE_EC1, rel)\n" in src and "    if rel in EXEC1_MOVED:\n        return at_exec1(rel)\n    if rel in AO_MOVED:\n        return at(FL.BASE_AO, rel)\n    if rel in EC1_MOVED:\n        return at_ec1(rel)\n" in src, own
        assert mod.now_text("execution/engine.py") == at_base("execution/engine.py") != now_text("execution/engine.py"), own
        assert mod.now_text("autorun/session.py") == at_base("autorun/session.py") != now_text("autorun/session.py"), own
    for own, dirs in (("tests/test_mda_freeze.py", '"execution", "autorun"'), ("tests/test_i1_freeze.py", '"execution"'), ("tests/test_mdb_freeze.py", '"execution"')):
        src = now_text(own)
        assert f'_git("diff", "--name-only", FL.BASE_EXEC1, FL.BASE_EC1, "--", {dirs}).split()) <= FL.NEW_EXEC1 | FL.EDITED_EXEC1' in src, own   # the fixed range, within C1's files
        assert f'_git("diff", "--name-only", FL.BASE_EC1, "--", {dirs}).split()) <= FL.NEW_EC1 | FL.EDITED_EC1' in src, own                     # the live check since BASE_EC1
        assert f'_git("diff", "--name-only", FL.BASE_EXEC1, "--", {dirs})' not in src, own
    src = now_text("tests/test_ex06_freeze.py")                                                # task r6, K2b: C1's form, after EXEC1_MOVED
    assert set(TX.EC1_MOVED) == FL.EDITED_EC1 - {"tests/test_ex06_freeze.py"} and "tests/test_dynamic_universe_610c.py" in TX.EC1_MOVED
    assert "    if rel in EXEC1_MOVED:\n        return at_exec1(rel)\n    if rel in AO_MOVED:\n        return at_ao(rel)\n    if rel in EC1_MOVED:\n        return at_ec1(rel)\n" in src and 'f"{FL.BASE_EC1}:{rel}"' in src
    assert TX.now_text("execution/engine.py") == at_base("execution/engine.py") != now_text("execution/engine.py")        # a file only EC-1 edits is read at BASE_EC1
    assert TX.now_text("tests/test_dynamic_universe_610c.py") == at(FL.BASE_AO, "tests/test_dynamic_universe_610c.py") != now_text("tests/test_dynamic_universe_610c.py")   # a file AO edited stays read at BASE_AO
    assert set(TAO.EC1_MOVED) == FL.EDITED_EC1 - {"tests/test_ao_freeze.py"} and len(TAO.EC1_MOVED) == len(set(TAO.EC1_MOVED))   # the restage: the stage directly below (AO r2)
    assert TAO.changed_files(FL.BASE_AO) == FL.NEW_AO | FL.EDITED_AO and TAO.now_text("tests/freeze_ledger.py") == at_base("tests/freeze_ledger.py") != now_text("tests/freeze_ledger.py")
    assert len(FL.UNDO_EC1["tests/test_lf1_freeze.py"]) == 1 and 'FL.BASE_AO, "--", "md_eval"]' in now_text("tests/test_lf1_freeze.py")   # AUTH COORD_441: one line of F02L; its md_eval comparison stays
    assert TX.now_text("tests/test_wave2_pra.py") == at(FL.BASE_EXEC1, "tests/test_wave2_pra.py")                    # a file C1 edited stays read at BASE_EXEC1
    for rel in ("tests/test_j04_freeze.py", "tests/test_panel_freeze.py"):
        assert rel not in FL.EDITED_EC1 and now_text(rel) == at_base(rel), rel                    # erratum 1 point 3: no layer needed there
    FL.UNDO_EC1.setdefault("tests/_probe_ec1.py", [("y = 2\n", "y = 3\n")])
    try:
        assert FL.undo_ec1("tests/_probe_ec1.py", "x = 1\ny = 3\n") == "x = 1\ny = 2\n" and FL.undo_ec1("tests/other.py", "z\r\n") == "z\n"
    finally:
        FL.UNDO_EC1.pop("tests/_probe_ec1.py")


def test_F08D_every_changed_older_test_definition_is_declared():
    actual = set()
    for rel in sorted(p for p in FL.EDITED_EC1 if p.startswith("tests/") and p.endswith(".py") and p != "tests/freeze_ledger.py"):
        b, n = TR.module_defs(at_base(rel)), TR.module_defs(now_text(rel))
        assert set(b) <= set(n), (rel, sorted(set(b) - set(n)))
        actual |= {f"{rel}::{k}" for k in set(n) if b.get(k) != n[k]}
    declared = set(FL.SEMANTIC_TESTS_EC1)
    assert actual == declared, {"undeclared": sorted(actual - declared), "declared_but_unchanged": sorted(declared - actual)}
    assert all(re.match(r"^EC1-[A-Z]\d\d ", v) and len(v) > 60 for v in FL.SEMANTIC_TESTS_EC1.values())
    for key, text in REASONS_R6.items():                                                       # task r6: the five reason texts, exactly, after the stage's id
        assert key in FL.SEMANTIC_TESTS_EC1 and FL.SEMANTIC_TESTS_EC1[key].split(" ", 1)[1] == text, key
    ids = [v.split(" ", 1)[0] for k, v in FL.SEMANTIC_TESTS_EC1.items() if k in REASONS_R6]
    assert len(set(ids)) == 5 and not set(ids) & {v.split(" ", 1)[0] for k, v in FL.SEMANTIC_TESTS_EC1.items() if k not in REASONS_R6}


# ============================================================================================================ F09E, F10E (items 9, 10)
def test_F09E_the_marker_is_the_first_appended_statement():
    assert EN.CALENDAR_CLOSE_CUTOFF == "cal_close_v1"
    tail = ast.parse("\n".join(now_text("execution/engine.py").split("\n")[388:])).body
    assert isinstance(tail[0], ast.Assign) and tail[0].targets[0].id == "CALENDAR_CLOSE_CUTOFF" and tail[0].value.value == "cal_close_v1"


def _autorun_imports(text):
    out = []
    for top in ast.parse(text).body:
        for n in ast.walk(top):
            if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "autorun" or isinstance(n, ast.Import) and any(a.name.split(".")[0] == "autorun" for a in n.names):
                out.append((getattr(top, "name", None), ast.unparse(n)))
    return out


def test_F10E_the_execution_to_autorun_import_edge_is_added_only_inside_entry_session_policy():
    assert _autorun_imports(now_text("execution/engine.py")) == [("entry_session_policy", "from autorun import calendar as CAL")] and _autorun_imports(at_base("execution/engine.py")) == []
    for p in sorted((ROOT / "execution").glob("*.py")):
        rel = p.relative_to(ROOT).as_posix()
        if rel != "execution/engine.py":
            assert _autorun_imports(now_text(rel)) == _autorun_imports(at_base(rel)), rel


# ============================================================================================================ F11E (item 11)
def test_F11E_the_1351_pin_differs_from_base_ec1_by_exactly_one_pair_and_the_other_live_pins_are_unchanged():
    rel = "tests/test_bot_position_recovery.py"
    assert len(FL.UNDO_EC1[rel]) == 1
    old, new = FL.UNDO_EC1[rel][0]
    assert new == old.replace('"execution_v7"', '"execution_v8"').replace("execution_v7\n", "execution_v7; HDR-1 EC-1: execution_v8\n") != old
    base, now, ops = _ops(rel)
    assert ops == [(1350, 1351, 1350, 1351)], ops                                               # :1351 only
    assert now[1350].endswith(new.rstrip("\n")) and base[1350].endswith(old.rstrip("\n")) and now[1350][:-len(new.rstrip())] == base[1350][:-len(old.rstrip())]
    assert FL.undo_ec1(rel, now_text(rel)) == at_base(rel)
    for other in sorted(set(TMB.LIVE_PINS) | set(MDA_SECURITY_PINS)):
        if other != rel:
            assert now_text(other) == at_base(other), other


# ============================================================================================================ F12E
def test_F12E_the_ledger_changes_only_the_ec1_block_its_two_helpers_and_the_rehashed_entries():
    main_fl, fl = at_base("tests/freeze_ledger.py"), now_text("tests/freeze_ledger.py")
    led = lambda t: t[t.index("\nLEDGER = {\n") + 1:t.index("}\n", t.index("\nLEDGER = {\n")) + 2]  # noqa: E731
    main_ledger, ledger = ast.literal_eval(led(main_fl)[len("LEDGER = "):]), ast.literal_eval(led(fl)[len("LEDGER = "):])
    want = {k for k in main_ledger if k in FL.EDITED_EC1}
    assert want == {".github/ci/pytest_groups.json", "execution/__init__.py", "execution/engine.py", "tests/test_strategy_validation_62.py"}
    bad = sorted((rel, FL.sha(now_text(rel))) for rel in want if ledger.get(rel) != FL.sha(now_text(rel)))
    assert not bad, "re-hash these LEDGER entries:\n" + "\n".join(f'    "{r}": "{h}",' for r, h in bad)
    assert set(ledger) == set(main_ledger) and {k for k in main_ledger if main_ledger[k] != ledger[k]} == want
    for a in ("\nLEDGER = {\n", "\nBASE_AO = ", "\nBASE_EC1 = ", "\n\n\ndef pre_ec1(", "\n\n\ndef undo_ec1(", "\n\ndef unchanged("):
        assert fl.count(a) == 1, a
    region = ast.parse(fl[fl.index("BASE_EC1 = "):fl.index("\nLEDGER = {\n") + 1]).body
    assert [ast.unparse(t) for n in region for t in n.targets] == ["BASE_EC1", "NEW_EC1", "EDITED_EC1", "SEMANTIC_EC1", "INSTRUMENTATION_EC1", "NEW_LEDGER_EC1", "UNDO_EC1",
                                                                    "SEMANTIC_TESTS_EC1", "VERSION_BLOCKS_EC1", "VERSION_PINS_EC1", "VERSION_PINS_W2A['execution_v8']"]
    rebuilt = fl.replace(fl[fl.index("BASE_EC1 = "):fl.index("\nLEDGER = {\n")], "", 1)
    rebuilt = rebuilt.replace(rebuilt[rebuilt.index("\n\n\ndef pre_ec1("):rebuilt.index("\n\n\ndef unchanged(")], "", 1)
    rebuilt = rebuilt.replace(led(rebuilt), led(main_fl), 1).replace(" + NEW_AO + NEW_EC1 plus this ledger.", " + NEW_AO plus this ledger.", 1)
    assert rebuilt == main_fl                                                                   # the docstring's set list, the block, two helpers, the ledger
    assert FL.ledger_at(FL.BASE_EC1) == main_ledger
    for rel in FL.LEDGER:
        assert FL.view(rel, FL.now_text(rel)) == FL.base_text(rel), rel
