"""
M4A restage (S5 M4a: E12 closure, E9b classification; RESTAGE r1-r4 on the approved spec r3.1): the freeze pins of stage M4A, as every stage
since 6.8. The five ids are spec r1 section 4.3's, unchanged (RESTAGE r1 section 3.5); F06M keeps its name and checks the stage directly below
the restage base, HDR-4b (RESTAGE r1 section 3.4, r2 R2-4).
  F01M  the working-tree change set since BASE_M4A (the HDR-4b commit) is exactly NEW_M4A + EDITED_M4A (35 paths), untracked and ignored files
        included; nothing is deleted; the production edit is exactly ppe/replay.py; demand/, browser_tests/, research_gate/, md_eval/,
        historical_data/, history_store/, the never-edited tests and the lower stages' freeze tests (HDR-4b's aside) are byte-identical to
        BASE_M4A; the CI manifest gains exactly the two new test files, at the ends of core and research; the live count holds
  F02M  ppe/replay.py's edit is exactly the module constant, the exception class and the first-statement refusal in load_stored_series
  F03M  every in-place edit of an older test file (30 files) is declared once in UNDO_M4A and undone exactly; every HDR-4b undo chain (exactly 6)
        undoes M4A innermost; the two SEMANTIC_M4A exemptions and the ledger-key union are exact; test_ppe_56::test_R1 keeps every original
        assertion, AST-identical; the changed and added definitions are exactly SEMANTIC_TESTS_M4A and ADDED_DEFS_M4A
  F04M  the ledger changes only by its docstring sentence, the M4A paragraph, the M4A block, undo_m4a, the two registrations (NEW_LEDGER_M4A)
        and the two re-hashed entries, against the ledger at BASE_M4A
  F06M  design 7a: HDR-4b's freeze test reads M4A's edited files at BASE_M4A (M4A_MOVED), its change set is the fixed diff to BASE_M4A and its
        six migration strings (P-1 to P-6) are exact; the chain below it is unbroken
Stated limit (as PB-9): a pinned file changed TOGETHER with its pin is not caught here.
"""
import ast
import difflib
import json
import re
import subprocess
from pathlib import Path

import freeze_ledger as FL
import test_history_store_freeze as TH
import test_history_store_hdr4b_freeze as TB
import test_recovery_freeze as TR

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ("scratchpad/", "runtime/", "data/market_intel", "logs/", "browser_tests/artifacts/")
CI = ".github/ci/pytest_groups.json"
BASE_M4A_TREE = "0ec0bea8b00536ec713ff0ce08cdf29fa5eebc1d"
NEW_FILES_M4A = {"tests/test_m4a_replay_closed.py", "tests/test_m4a_freeze.py"}
PROD_M4A = {"ppe/replay.py"}
UNCHANGED_M4A = ("demand", "browser_tests", "research_gate", "md_eval", "historical_data", "history_store", "tests/test_demand_57.py",
                 "tests/test_trader_view_561.py", "tests/test_mdb_freeze.py", "tests/test_mda_freeze.py", "tests/test_panel_freeze.py", "tests/test_j04_freeze.py",
                 "tests/test_gate_freeze.py", "tests/test_recovery_freeze.py", "tests/test_xss01_freeze.py", "tests/test_history_store_freeze.py")
CI_NEW_M4A = {"core": ("test_history_store_hdr4b_freeze.py", ["test_m4a_freeze.py"]), "research": ("test_i1_census.py", ["test_m4a_replay_closed.py"])}
REFUSAL_M4A = ('    raise ReplayClosed(f"{UNGATED_REPLAY_CLOSED}: the app\'s own bar store has no admission and no licence evidence (ID-8); E12 is closed by S5 M4a, '
               'nothing is read")')
LINE_OPS_M4A = ([], [                                                                      # ppe/replay.py: (BASE_M4A's removed lines, M4A's added lines), in order
    'UNGATED_REPLAY_CLOSED = "UNGATED_REPLAY_CLOSED"   # S5 M4a (E12, owner D2 option A, D7): the module-local refusal reason', '', '',
    'class ReplayClosed(RuntimeError):',
    '    """S5 M4a (E12): the ungated replay over the app\'s own bar store is closed, fail-closed, at its single history loader."""',
    '    code = UNGATED_REPLAY_CLOSED', '', '',
    REFUSAL_M4A])
CHAIN_A, CHAIN_B = 'FL.undo_hdr4b(rel, now_text(rel))', 'FL.undo_hdr4b(rel, FL.undo_m4a(rel, now_text(rel)))'
ACC_A = 'FL.undo_hdr4b("tests/test_forward_paper_610a.py", (ROOT / "tests" / "test_forward_paper_610a.py").read_text(encoding="utf-8"))'
ACC_B = 'FL.undo_hdr4b("tests/test_forward_paper_610a.py", FL.undo_m4a("tests/test_forward_paper_610a.py", (ROOT / "tests" / "test_forward_paper_610a.py").read_text(encoding="utf-8")))'
CHAIN_FILES_M4A = sorted(["tests/test_wave2_pra.py", "tests/test_wave2_pra_accounting.py"] + ["tests/test_wave2_prb.py"] * 2 + ["tests/test_wave2_prc.py"] * 2)
R1 = "test_R1_replay_tool_runs_point_in_time_on_a_stored_series"
ADDED_M4A = {"tests/test_i1_census.py::test_C12_E12_is_closed_fail_closed_at_its_single_loader",
             "tests/test_i1_census.py::test_C13_E9b_world_has_one_caller_and_a_scratch_only_database",
             "tests/test_history_store_hdr4b_freeze.py::=M4A_MOVED"}
REGION_NAMES_M4A = ["BASE_M4A", "NEW_M4A", "EDITED_M4A", "SEMANTIC_M4A", "INSTRUMENTATION_M4A", "NEW_LEDGER_M4A", "_B4_M4A", "_CH_M4A", "_AC_M4A", "_E_M4A",
                    "_U_M4A", "_S541_M4A", "_S610D_M4A", "UNDO_M4A", "SEMANTIC_TESTS_M4A", "ADDED_DEFS_M4A"]


def _git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def at_base(rel):
    return TR.at(FL.BASE_M4A, rel)


LF1_MOVED = tuple(sorted(FL.EDITED_LF1 - {"tests/test_m4a_freeze.py"}))   # LF1 r2 (design 7a): its edited files, read at BASE_LF1 (tests/test_lf1_freeze.py F05L)


AO_MOVED = tuple(sorted(FL.EDITED_AO - {"tests/test_m4a_freeze.py"}))   # Task AO r2 (design 7a): its edited files, read at BASE_AO (tests/test_ao_freeze.py F06A)


def now_text(rel):
    if rel in LF1_MOVED:
        return TR.at(FL.BASE_LF1, rel)
    if rel in AO_MOVED:
        return TR.at(FL.BASE_AO, rel)
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def changed_files(base):
    # LF1 r2 (design 7a): M4A's side is the fixed diff from base to BASE_LF1; the working tree's change set belongs to tests/test_lf1_freeze.py
    return set(_git("diff", "--name-only", base, FL.BASE_LF1).split())


def line_ops(rel):
    base, now = at_base(rel).split("\n"), now_text(rel).split("\n")
    ops = [(i1, i2, j1, j2) for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base, now, autojunk=False).get_opcodes() if tag != "equal"]
    return base, now, [l for i1, i2, _, _ in ops for l in base[i1:i2]], [l for _, _, j1, j2 in ops for l in now[j1:j2]]


# ============================================================================================================ F01M
def test_F01M_the_change_set_is_exactly_the_declared_files_and_nothing_is_hidden():
    assert FL.BASE_M4A == "0b442138b4ae8c66b6c7dbbd1634713c39858c3c"
    assert subprocess.run(["git", "cat-file", "-e", f"{FL.BASE_M4A}^{{commit}}"], cwd=ROOT).returncode == 0
    assert subprocess.run(["git", "merge-base", "--is-ancestor", FL.BASE_HDR4B, FL.BASE_M4A], cwd=ROOT).returncode == 0
    changed = changed_files(FL.BASE_M4A)
    assert changed == FL.NEW_M4A | FL.EDITED_M4A, {"unexpected": sorted(changed - FL.NEW_M4A - FL.EDITED_M4A),
                                                   "missing": sorted((FL.NEW_M4A | FL.EDITED_M4A) - changed)}
    assert TH.hidden_files(("ppe", "demand", "tests")) == set()
    in_base = set(_git("ls-tree", "-r", "--name-only", FL.BASE_M4A).split())
    assert {p for p in changed if p not in in_base} == FL.NEW_M4A == NEW_FILES_M4A and {p for p in changed if p in in_base} == FL.EDITED_M4A
    assert (len(FL.NEW_M4A), len(FL.EDITED_M4A), len(changed)) == (2, 33, 35)
    assert not _git("diff", "--name-only", "--diff-filter=D", FL.BASE_M4A, FL.BASE_LF1).split()
    assert {p for p in FL.EDITED_M4A if not p.startswith(("tests/", ".github/"))} == PROD_M4A == set(FL.SEMANTIC_M4A)
    assert all(re.match(r"^M4A-P\d\d ", v) and len(v) > 60 for v in FL.SEMANTIC_M4A.values()) and FL.INSTRUMENTATION_M4A == {}
    assert FL.NEW_LEDGER_M4A == {"ppe/replay.py", "tests/test_ppe_56.py"}
    assert {p for p in FL.EDITED_M4A if p.startswith(".github/")} == {CI}
    assert subprocess.run(["git", "diff", "--quiet", FL.BASE_M4A, FL.BASE_LF1, "--", *UNCHANGED_M4A], cwd=ROOT).returncode == 0
    # LF1 r2 (design 7a): untracked files under UNCHANGED_M4A belong to tests/test_lf1_freeze.py F01L, whose change set includes untracked files
    now, base = json.loads(now_text(CI)), json.loads(at_base(CI))
    assert now["_doc"] == base["_doc"] and set(now) == set(base)
    assert {g: v for g, v in now["groups"].items() if g not in CI_NEW_M4A} == {g: v for g, v in base["groups"].items() if g not in CI_NEW_M4A}
    for g, (after, new) in sorted(CI_NEW_M4A.items()):
        i = base["groups"][g]["files"].index(after) + 1
        assert i == len(base["groups"][g]["files"]), g                                        # at the end of the group
        assert now["groups"][g] == {**base["groups"][g], "files": base["groups"][g]["files"][:i] + new + base["groups"][g]["files"][i:]}, g
    assert {p.split("/")[-1] for p in FL.NEW_M4A} == {f for _, new in CI_NEW_M4A.values() for f in new}
    count = sum(len(v["files"]) for v in base["groups"].values())
    assert sum(len(v["files"]) for v in now["groups"].values()) == count + 2   # LF1 r2 (design 7a): at BASE_LF1; the live helper count is test_i1_freeze.py F01I's
    assert FL.ledger_at(FL.BASE_LF1)[CI] == FL.sha(now_text(CI))   # LF1 r2 (design 7a): both at BASE_LF1


# ============================================================================================================ F02M
def test_F02M_the_ppe_replay_edit_is_confined_to_the_declared_lines():
    rel = "ppe/replay.py"
    base_t, now_t = at_base(rel), now_text(rel)
    b, n = TR.module_defs(base_t), TR.module_defs(now_t)
    assert set(b) <= set(n) and set(n) - set(b) == {"=UNGATED_REPLAY_CLOSED", "ReplayClosed"}, sorted(set(b) ^ set(n))
    assert {k for k in b if b[k] != n[k]} == {"load_stored_series"}, sorted(k for k in b if b[k] != n[k])
    assert TR.unnamed(now_t) == TR.unnamed(base_t)                                          # no new import or other module statement
    fn = lambda t: next(x for x in ast.parse(t).body if isinstance(x, ast.FunctionDef) and x.name == "load_stored_series")  # noqa: E731
    bf, nf = fn(base_t), fn(now_t)
    assert ast.dump(nf.args) == ast.dump(bf.args) and ast.dump(nf.returns) == ast.dump(bf.returns) and nf.decorator_list == [] == bf.decorator_list
    assert [ast.dump(s) for s in nf.body[:1] + nf.body[2:]] == [ast.dump(s) for s in bf.body]   # the docstring, then the refusal, then the body unchanged
    assert isinstance(nf.body[1], ast.Raise) and ast.dump(nf.body[1]) == ast.dump(ast.parse(REFUSAL_M4A.strip()).body[0])
    cls = next(x for x in ast.parse(now_t).body if isinstance(x, ast.ClassDef) and x.name == "ReplayClosed")
    assert [ast.unparse(x) for x in cls.bases] == ["RuntimeError"] and [ast.unparse(s) for s in cls.body[1:]] == ["code = UNGATED_REPLAY_CLOSED"]
    base, now, removed, added = line_ops(rel)
    assert (removed, added) == LINE_OPS_M4A, (removed, added)
    assert len(now) == len(base) + len(added) and not [l for l in added if re.search(r"\bimport\b|environ|getenv|argv", l)]


# ============================================================================================================ F03M
def test_F03M_every_in_place_edit_of_an_older_test_file_is_undone_exactly():
    edited_tests = {p for p in FL.EDITED_M4A if p.startswith("tests/") and p.endswith(".py")} - {"tests/freeze_ledger.py"}
    assert set(FL.UNDO_M4A) == edited_tests and len(edited_tests) == 30, sorted(set(FL.UNDO_M4A) ^ edited_tests)
    for rel in sorted(FL.UNDO_M4A):
        now, base = now_text(rel), at_base(rel)
        assert "\r" not in now, rel
        for old, new in FL.UNDO_M4A[rel]:
            assert old != new and now.count(new) == 1 and base.count(old) == 1, (rel, new[:120])
        assert FL.undo_m4a(rel, now) == base, rel                                          # now -> BASE_M4A, byte for byte
    assert (FL._CH_M4A, FL._AC_M4A) == ((CHAIN_A, CHAIN_B), (ACC_A, ACC_B))
    chains = [(rel, old, new) for rel, pairs in FL.UNDO_M4A.items() for old, new in pairs if "FL.undo_m4a(" in new]
    assert sorted(rel for rel, _, _ in chains) == CHAIN_FILES_M4A and len(chains) == 6, sorted(rel for rel, _, _ in chains)
    for rel, old, new in chains:
        a, b = (ACC_A, ACC_B) if rel == "tests/test_wave2_pra_accounting.py" else (CHAIN_A, CHAIN_B)
        assert old.count(a) == 1 and new == old.replace(a, b), rel
        assert old in {n for _, n in FL.UNDO_HDR4B[rel]}, rel                               # HDR-4b's chain string, so the paren count is pinned
    hdr4b_chains = sorted((rel, n) for rel, pairs in FL.UNDO_HDR4B.items() for _, n in pairs if "FL.undo_hdr4b(" in n)
    assert hdr4b_chains == sorted((rel, old) for rel, old, _ in chains)                       # every HDR-4b chain gains undo_m4a; none is missed
    assert FL._S541_M4A == ("or rel in FL.SEMANTIC_EXEC1, rel   # since then", "or rel in FL.SEMANTIC_EXEC1 or rel in FL.SEMANTIC_M4A, rel   # since then")
    assert FL._S610D_M4A == ("or rel in FL.SEMANTIC_W1, rel   # Wave 1", "or rel in FL.SEMANTIC_W1 or rel in FL.SEMANTIC_M4A, rel   # Wave 1")
    assert FL.UNDO_M4A["tests/test_evidence_gate_541.py"] == [FL._U_M4A, FL._S541_M4A] and FL.UNDO_M4A["tests/test_engine_health_610d.py"] == [FL._U_M4A, FL._S610D_M4A]
    assert FL.UNDO_M4A["tests/test_ex06_freeze.py"] == [("FL.NEW_LEDGER_MDA and set(main_ledger)", "FL.NEW_LEDGER_MDA | FL.NEW_LEDGER_M4A and set(main_ledger)")]
    ex06 = now_text("tests/test_ex06_freeze.py")
    assert "FL.NEW_LEDGER_PANEL | FL.NEW_LEDGER_J04" in ex06 and "FL.NEW_LEDGER_HDR4B" not in ex06      # test_j04_freeze.py's substring intact; no HDR-4b term
    r1 = lambda t: next(x for x in ast.parse(t).body if isinstance(x, ast.FunctionDef) and x.name == R1)  # noqa: E731
    b1, n1 = r1(at_base("tests/test_ppe_56.py")), r1(now_text("tests/test_ppe_56.py"))
    base_asserts = [ast.dump(s) for s in ast.walk(b1) if isinstance(s, ast.Assert)]
    now_asserts = [ast.dump(s) for s in ast.walk(n1) if isinstance(s, ast.Assert)]
    assert len(base_asserts) == 8 and all(now_asserts.count(a) >= base_asserts.count(a) for a in base_asserts)   # owner R3-D2 (a): nothing is weakened
    assert [a.arg for a in n1.args.args] == ["tmp_path", "monkeypatch"] and len(n1.body) == len(b1.body) + 4
    assert [ast.dump(s) for s in n1.body[:5] + n1.body[9:]] == [ast.dump(s) for s in b1.body]   # the store, then the pipeline and assertions verbatim
    refusal, seam = ast.unparse(n1.body[5]), ast.unparse(n1.body[8])
    assert refusal.startswith("with pytest.raises(RP.ReplayClosed) as e:") and seam == "monkeypatch.setattr(RP, 'load_stored_series', stored_series_double)"
    assert "e.value.code == RP.UNGATED_REPLAY_CLOSED == 'UNGATED_REPLAY_CLOSED'" in ast.unparse(n1.body[6]) and "not (tmp_path / 'out').exists()" in ast.unparse(n1.body[6])
    changed, added, imports = set(), set(), set()
    for rel in sorted(FL.UNDO_M4A):
        base, now = at_base(rel), now_text(rel)
        b, n = TR.module_defs(base), TR.module_defs(now)
        assert set(b) <= set(n), (rel, sorted(set(b) - set(n)))                               # nothing removed or renamed
        added |= {f"{rel}::{k}" for k in set(n) - set(b)}
        changed |= {f"{rel}::{k}" for k in set(b) if b[k] != n[k]}
        if TR.unnamed(base) != TR.unnamed(now):
            imports.add(rel)
    assert changed == set(FL.SEMANTIC_TESTS_M4A), {"undeclared": sorted(changed - set(FL.SEMANTIC_TESTS_M4A)),
                                                   "declared_but_unchanged": sorted(set(FL.SEMANTIC_TESTS_M4A) - changed)}
    assert added == set(FL.ADDED_DEFS_M4A) == ADDED_M4A, sorted(added ^ ADDED_M4A)
    assert len(changed) == 44 and all(re.match(r"^M4A-[A-Z]\d\d ", v) and len(v) > 60 for v in {**FL.SEMANTIC_TESTS_M4A, **FL.ADDED_DEFS_M4A}.values())
    assert imports == {"tests/test_strategy_validation_62.py"}                              # its import of NEW_M4A (M4A-F02)
    assert FL.undo_m4a("tests/other.py", "z\r\n") == "z\n"
    FL.UNDO_M4A["tests/_probe.py"] = [("y = 2\n", "y = 3\n")]
    try:
        assert FL.undo_m4a("tests/_probe.py", "x = 1\ny = 3\n") == "x = 1\ny = 2\n"
    finally:
        del FL.UNDO_M4A["tests/_probe.py"]


# ============================================================================================================ F04M
def test_F04M_the_ledger_changes_only_its_m4a_block_and_the_rehashed_entries():
    base_fl, fl = at_base("tests/freeze_ledger.py"), now_text("tests/freeze_ledger.py")
    led = lambda t: t[t.index("\nLEDGER = {\n") + 1:t.index("}\n", t.index("\nLEDGER = {\n")) + 2]  # noqa: E731
    base_ledger, ledger = ast.literal_eval(led(base_fl)[len("LEDGER = "):]), ast.literal_eval(led(fl)[len("LEDGER = "):])
    assert FL.ledger_at(FL.BASE_M4A) == base_ledger and ledger == FL.ledger_at(FL.BASE_LF1) and set(base_ledger) <= set(ledger)   # LF1 r2 (design 7a): at BASE_LF1
    assert set(ledger) - set(base_ledger) == FL.NEW_LEDGER_M4A == {"ppe/replay.py", "tests/test_ppe_56.py"}
    for rel in sorted(FL.NEW_LEDGER_M4A):
        assert FL.base_text(rel) == at_base(rel) != now_text(rel), rel                       # unchanged from BASE_68 to BASE_M4A, edited here
    rehashed = {k for k in base_ledger if base_ledger[k] != ledger[k]}
    assert rehashed == {k for k in base_ledger if k in FL.EDITED_M4A} == {CI, "tests/test_strategy_validation_62.py"}, sorted(rehashed)
    bad = sorted((rel, FL.sha(now_text(rel))) for rel in rehashed | FL.NEW_LEDGER_M4A if ledger[rel] != FL.sha(now_text(rel)))
    assert not bad, "set these LEDGER entries:\n" + "\n".join(f'    "{r}": "{h}",' for r, h in bad)
    for anchor in ("BASE_M4A = ", "\nLEDGER = {\n", "\n\n\ndef undo_m4a(", "\n\n\ndef undo_hdr4b(", "\n\ndef unchanged(", "\n\nM4A restage (S5 M4a",
                   " + NEW_MDB + NEW_I1 + NEW_M4A plus this ledger."):
        assert fl.count(anchor) == 1, anchor
    start, end = fl.index("BASE_M4A = "), fl.index("\nLEDGER = {\n")
    region = ast.parse(fl[start:end]).body
    assert [ast.unparse(t) for n in region for t in (n.targets if isinstance(n, ast.Assign) else [n.target])] == REGION_NAMES_M4A
    p = fl.index("\n\nM4A restage (S5 M4a")
    rebuilt = fl[:p] + fl[fl.index('\n"""', p):]                                           # the M4A paragraph
    rebuilt = rebuilt[:rebuilt.index("BASE_M4A = ")] + rebuilt[rebuilt.index("\nLEDGER = {\n"):]   # the M4A block
    rebuilt = rebuilt[:rebuilt.index("\n\n\ndef undo_m4a(")] + rebuilt[rebuilt.index("\n\ndef unchanged("):]   # one helper
    rebuilt = rebuilt.replace(led(rebuilt), led(base_fl), 1).replace(" + NEW_MDB + NEW_I1 + NEW_M4A plus this ledger.", " + NEW_MDB + NEW_I1 plus this ledger.", 1)
    assert rebuilt == base_fl                                                                # the sentence, the paragraph, the block, one helper, the ledger
    for rel in FL.LEDGER:
        assert FL.view(rel, FL.now_text(rel)) == FL.base_text(rel), rel                      # every registered file still reads as main (BASE_68)


# ============================================================================================================ F06M
def test_F06M_design_7a_i1s_freeze_test_reads_at_a_fixed_commit_and_the_chain_is_unbroken():
    assert subprocess.run(["git", "merge-base", "--is-ancestor", FL.BASE_M4A, "HEAD"], cwd=ROOT).returncode == 0
    assert _git("rev-parse", f"{FL.BASE_M4A}^{{tree}}").strip() == BASE_M4A_TREE
    hdr4b = set(_git("diff", "--name-only", FL.BASE_HDR4B, FL.BASE_M4A).split())
    assert TB.changed_files(FL.BASE_HDR4B) == hdr4b == FL.NEW_HDR4B | FL.EDITED_HDR4B                   # HDR-4b as committed (0b442138)
    assert set(TB.M4A_MOVED) == FL.EDITED_M4A - {"tests/test_history_store_hdr4b_freeze.py"} and len(TB.M4A_MOVED) == len(set(TB.M4A_MOVED))
    src = now_text("tests/test_history_store_hdr4b_freeze.py")
    pairs = FL.UNDO_M4A["tests/test_history_store_hdr4b_freeze.py"]
    assert len(pairs) == 6 and all(src.count(new) == 1 for _, new in pairs)                  # P-1 to P-6 (RESTAGE r2 R2-4)
    assert "    if rel in M4A_MOVED:\n        return TR.at(FL.BASE_M4A, rel)\n" in src
    assert '    return set(_git("diff", "--name-only", base, FL.BASE_M4A).split())\n' in src
    assert '"--quiet", FL.BASE_HDR4B, FL.BASE_M4A, "--", "historical_data"' in src
    assert 'FL.ledger_at(FL.BASE_M4A)[".github/ci/pytest_groups.json"]' in src and " and ledger == FL.ledger_at(FL.BASE_M4A) and set(ledger) == set(base_ledger)" in src
    assert "h.load()" not in src and "FL.LEDGER[" not in src                                 # the live count and the live ledger lookup moved to F01M / F04M
    for rel in ("tests/freeze_ledger.py", CI, "tests/test_market_intel_70.py", "ppe/replay.py", "tests/test_i1_census.py"):
        assert TB.now_text(rel) == at_base(rel) != now_text(rel), rel                       # HDR-4b's freeze test reads M4A's files as HDR-4b left them
    assert set(TH.HDR4B_MOVED) == FL.EDITED_HDR4B - {"tests/test_history_store_freeze.py"}     # the chain below: HDR-4a's freeze test still reads at BASE_HDR4B
    assert "    if rel in HDR4B_MOVED:\n        return TR.at(FL.BASE_HDR4B, rel)\n" in now_text("tests/test_history_store_freeze.py")
