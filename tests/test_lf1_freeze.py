"""
LF1 (lane F stage 1: R4-T3 + R4-T4 as one freeze stage; LF1_TASK_RESPEC.md section 6, decision D-3): the freeze pins, as every stage since 6.8.
  F01L  the change set since BASE_LF1 (M4A's commit 9805415f, local stack; git diff --name-only BASE_LF1 plus the untracked files, scratch excluded)
        is exactly NEW_LF1 + EDITED_LF1, both the exact sets; nothing is deleted; EDITED_LF1 is tests/ and .github/ only; the new production
        files are exactly the two md_eval modules; the CI manifest gains exactly the three new test files at their positions, its _doc and every
        other group byte-equal
  F02L  every other md_eval/*.py is byte-identical to BASE_LF1; engine.py and verdict.py hash to REVIEWED_BLOBS_I1; nothing semantic,
        instrumented or newly registered is declared; the frozen trees (FROZEN_LIVE_I1) have no diff and no untracked file; the V1 hash and the
        contract hashes are unchanged
  F03L  every in-place edit of an older test file is undone exactly (UNDO_LF1), every undo chain undoes LF1 innermost, and every changed test
        definition is declared (SEMANTIC_TESTS_LF1, the F04B method); a probe of undo_lf1
  F04L  the ledger changes only its sentence, the LF1 paragraph, the LF1 declarations, undo_lf1 and the two re-hashed entries: a byte-exact
        rebuild of BASE_LF1's ledger (the F05B method); every registered file still reads as BASE_68 through view()
  X01L  the two modules import only test_md_eval_registry_verdict.ALLOWED, never name swing_eval, research_data, execution, broker or network,
        and open no file for writing
  F05L  design 7a: M4A's freeze test reads LF1's edited files at BASE_LF1 (LF1_MOVED), its change set is the fixed diff to BASE_LF1, its
        live helper count and live ledger lookups are gone, and it reads LF1's files as M4A left them
"""
import ast
import json
import re
import subprocess
from pathlib import Path

import freeze_ledger as FL
import test_i1_freeze as TI1
import test_m4a_freeze as TM4
import test_md_eval_registry_verdict as TRV
import test_recovery_freeze as TR

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ("scratchpad/", "runtime/", "data/market_intel", "logs/", "browser_tests/artifacts/")
MD_NEW_LF1 = {"md_eval/precheck.py", "md_eval/robustness.py"}
NEW_FILES_LF1 = MD_NEW_LF1 | {"tests/test_lf1_freeze.py", "tests/test_md_eval_precheck.py", "tests/test_md_eval_robustness.py"}
OLDER_F01_LF1 = ("tests/test_chart_empty_state_611fix.py", "tests/test_decision_flow_610c.py", "tests/test_engine_health_610d.py", "tests/test_evidence_gate_541.py",
                 "tests/test_evidence_refresh_542.py", "tests/test_forward_paper_610a.py", "tests/test_market_intel_70.py", "tests/test_market_intel_collector_73.py",
                 "tests/test_market_intel_quality_74.py", "tests/test_market_intel_schema_v2_731.py", "tests/test_market_intel_sources_72.py",
                 "tests/test_market_intel_store_71.py", "tests/test_market_scan_75.py", "tests/test_robinhood_portfolio_69.py", "tests/test_runtime_reliability_ops.py",
                 "tests/test_sip_eval_78b1.py", "tests/test_swing_pullback_78.py", "tests/test_unified_exposure_gate_691.py", "tests/test_wave1_safety_remediation.py")
EDITED_FILES_LF1 = {".github/ci/pytest_groups.json", "tests/freeze_ledger.py", *OLDER_F01_LF1, "tests/test_bot_activity_68.py", "tests/test_strategy_validation_62.py",
                    "tests/test_wave2_pra.py", "tests/test_wave2_pra_accounting.py", "tests/test_wave2_prb.py", "tests/test_wave2_prc.py", "tests/test_i1_freeze.py",
                    "tests/test_mdb_freeze.py", "tests/test_i1_census.py", "tests/test_m4a_freeze.py"}
CI_NEW_LF1 = {"research": ("test_md_eval_registry_verdict.py", ["test_md_eval_precheck.py", "test_md_eval_robustness.py"]),
              "core": ("test_i1_freeze.py", ["test_lf1_freeze.py"])}
CHAIN_A, CHAIN_B = "FL.undo_hdr4b(rel, FL.undo_m4a(rel, now_text(rel)))", "FL.undo_hdr4b(rel, FL.undo_m4a(rel, FL.undo_lf1(rel, now_text(rel))))"
ACC_A = 'FL.undo_hdr4b("tests/test_forward_paper_610a.py", FL.undo_m4a("tests/test_forward_paper_610a.py", (ROOT / "tests" / "test_forward_paper_610a.py").read_text(encoding="utf-8")))'
ACC_B = ('FL.undo_hdr4b("tests/test_forward_paper_610a.py", FL.undo_m4a("tests/test_forward_paper_610a.py", FL.undo_lf1("tests/test_forward_paper_610a.py", '
         '(ROOT / "tests" / "test_forward_paper_610a.py").read_text(encoding="utf-8"))))')
CHAIN_FILES_LF1 = ["tests/test_wave2_pra.py", "tests/test_wave2_pra_accounting.py", "tests/test_wave2_prb.py", "tests/test_wave2_prb.py", "tests/test_wave2_prc.py",
                   "tests/test_wave2_prc.py"]
PAIR_COUNTS_LF1 = {"tests/test_bot_activity_68.py": 2, "tests/test_strategy_validation_62.py": 2, "tests/test_wave2_pra.py": 3, "tests/test_wave2_pra_accounting.py": 1,
                   "tests/test_wave2_prb.py": 4, "tests/test_wave2_prc.py": 2, "tests/test_i1_freeze.py": 2, "tests/test_mdb_freeze.py": 1, "tests/test_i1_census.py": 1,
                   "tests/test_m4a_freeze.py": 7, **{rel: 1 for rel in OLDER_F01_LF1}}   # LF1 r2: 29 files, 44 pairs (respecification r2.2 section 1.3)
V1_HASH = "6c20fdb4f9c093fed0a82c21c642dfceee2cc6d424104390c7c432e3cfa61903"
FORBIDDEN_WORDS_LF1 = ("swing_eval", "research_data", "execution", "broker", "network")
WRITERS_LF1 = ("open", "write_text", "write_bytes", "mkdir", "touch", "unlink", "rename", "rmdir")


def _git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def at(commit, rel):
    return TR.at(commit, rel)


def at_base(rel):
    return at(FL.BASE_LF1, rel)


AO_MOVED = tuple(sorted(FL.EDITED_AO - {"tests/test_lf1_freeze.py"}))   # Task AO r2 (design 7a): its edited files, read at BASE_AO (tests/test_ao_freeze.py F06A)


def now_text(rel):
    if rel in AO_MOVED:
        return at(FL.BASE_AO, rel)
    if rel in FL.EDITED_T2 - {"tests/test_lf1_freeze.py"}:   # Train 2 (design 7a): its edited files, read at BASE_T2
        return at(FL.BASE_T2, rel)
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def changed_files(base):
    # Task AO r2 (design 7a): LF1's side is the fixed diff from base to BASE_AO; the working tree's change set belongs to tests/test_ao_freeze.py
    return set(_git("diff", "--name-only", base, FL.BASE_AO).split())


# ============================================================================================================ F01L
def test_F01L_the_change_set_is_exactly_the_declared_files_and_the_ci_manifest_gains_exactly_the_three_new_test_files():
    assert FL.BASE_LF1 == "9805415fce080502efafaa93b0c6b36fcd493829" and subprocess.run(["git", "cat-file", "-e", f"{FL.BASE_LF1}^{{commit}}"], cwd=ROOT).returncode == 0
    assert subprocess.run(["git", "merge-base", "--is-ancestor", FL.BASE_M4A, FL.BASE_LF1], cwd=ROOT).returncode == 0
    assert FL.NEW_LF1 == NEW_FILES_LF1 and FL.EDITED_LF1 == EDITED_FILES_LF1, {"new": sorted(FL.NEW_LF1 ^ NEW_FILES_LF1), "edited": sorted(FL.EDITED_LF1 ^ EDITED_FILES_LF1)}
    assert len(NEW_FILES_LF1) == 5 and len(EDITED_FILES_LF1) == 31 and not NEW_FILES_LF1 & EDITED_FILES_LF1
    changed = changed_files(FL.BASE_LF1)
    assert changed == FL.NEW_LF1 | FL.EDITED_LF1, {"unexpected": sorted(changed - FL.NEW_LF1 - FL.EDITED_LF1), "missing": sorted((FL.NEW_LF1 | FL.EDITED_LF1) - changed)}
    in_base = set(_git("ls-tree", "-r", "--name-only", FL.BASE_LF1).splitlines())
    assert {p for p in changed if p not in in_base} == FL.NEW_LF1 and {p for p in changed if p in in_base} == FL.EDITED_LF1
    assert not _git("diff", "--name-only", "--diff-filter=D", FL.BASE_LF1, FL.BASE_AO).split()                  # nothing of BASE_LF1 is deleted
    assert all(p.startswith(("tests/", ".github/")) for p in FL.EDITED_LF1)                           # no production file is edited
    assert {p for p in FL.NEW_LF1 if not p.startswith("tests/")} == MD_NEW_LF1
    assert {p for p in FL.EDITED_LF1 if p.startswith(".github/")} == {".github/ci/pytest_groups.json"}
    now_m, base_m = json.loads(now_text(".github/ci/pytest_groups.json")), json.loads(at_base(".github/ci/pytest_groups.json"))
    assert list(now_m) == list(base_m) and now_m["_doc"] == base_m["_doc"]
    groups, base_groups = now_m["groups"], base_m["groups"]
    assert list(groups) == list(base_groups) and len(groups) == 8
    assert {g: v for g, v in groups.items() if g not in CI_NEW_LF1} == {g: v for g, v in base_groups.items() if g not in CI_NEW_LF1}
    for g, (after, new) in CI_NEW_LF1.items():
        i = base_groups[g]["files"].index(after) + 1
        assert groups[g] == {**base_groups[g], "files": base_groups[g]["files"][:i] + new + base_groups[g]["files"][i:]}, g
    listed = [f for v in groups.values() for f in v["files"]]
    assert all(listed.count(p.split("/")[-1]) == 1 for p in FL.NEW_LF1 if p.startswith("tests/test_"))


# ============================================================================================================ F02L
def test_F02L_md_eval_engine_verdict_the_frozen_trees_and_the_hashes_are_unchanged():
    md_now = {p.relative_to(ROOT).as_posix() for p in (ROOT / "md_eval").rglob("*.py")}
    md_base = {p for p in _git("ls-tree", "-r", "--name-only", FL.BASE_LF1, "--", "md_eval").splitlines() if p.endswith(".py")}
    assert len(md_base) == 18 and not md_base & MD_NEW_LF1 and md_now == md_base | MD_NEW_LF1, sorted(md_now ^ (md_base | MD_NEW_LF1))
    for rel in sorted(md_base):
        assert now_text(rel) == at_base(rel), rel                                                     # byte-identical (line endings normalised)
    assert subprocess.run(["git", "diff", "--quiet", FL.BASE_AO, "--", "md_eval"], cwd=ROOT).returncode == 0   # Task AO r2: all of md_eval/ as LF1 committed it (its two modules are tracked since then; the 18 older files equal BASE_LF1 above)
    for rel in ("md_eval/engine.py", "md_eval/verdict.py"):
        assert _git("hash-object", rel).strip() == FL.REVIEWED_BLOBS_I1[rel] == _git("rev-parse", f"{FL.BASE_LF1}:{rel}").strip(), rel   # P-7: the reviewed blobs
    assert FL.SEMANTIC_LF1 == {} and FL.INSTRUMENTATION_LF1 == {} and FL.NEW_LEDGER_LF1 == set()
    assert subprocess.run(["git", "diff", "--quiet", FL.BASE_LF1, "--", *(d for d in TI1.FROZEN_LIVE_I1 if d != "execution"), *(f":(exclude){p}" for p in sorted(FL.NEW_T1 | FL.EDITED_T1 | FL.NEW_T2 | FL.EDITED_T2))], cwd=ROOT).returncode == 0   # Train 1's own files: tests/test_t1_freeze.py; Train 2's: tests/test_t2_freeze.py
    assert "execution" in TI1.FROZEN_LIVE_I1 and subprocess.run(["git", "diff", "--quiet", FL.BASE_LF1, FL.BASE_EC1, "--", "execution"], cwd=ROOT).returncode == 0
    assert set(_git("diff", "--name-only", FL.BASE_EC1, "--", "execution").split()) <= FL.NEW_EC1 | FL.EDITED_EC1
    assert not [p for p in _git("ls-files", "--others", "--exclude-standard", "--", *TI1.FROZEN_LIVE_I1).splitlines() if p and not p.startswith(SCRATCH) and p not in FL.NEW_T1 | FL.NEW_T2]
    import historical_data as HD
    import md_eval
    import swing_pullback as SP
    assert SP.preregistration_hash() == V1_HASH
    assert HD.CONTRACT_BASE_SHA256 == "453676fd44554ac9f66ce2d168318893ea18d93916ea2eef3ffa0f8c4de40fd7" == md_eval.CONTRACT_V1_SHA256
    assert HD.CONTRACT_SHA256 == "7850580ba22195e92ee03f71e75d2d7eb3719176343e90f485ce47c3ac876ed8" == md_eval.CONTRACT_V2_SHA256
    for rel, blob in TI1.CONTRACT_BLOBS.items():
        assert _git("hash-object", rel).strip() == blob, rel


# ============================================================================================================ F03L
def test_F03L_every_in_place_edit_is_undone_exactly_lf1_is_innermost_and_every_changed_definition_is_declared():
    edited_tests = {p for p in FL.EDITED_LF1 if p.startswith("tests/") and p.endswith(".py")} - {"tests/freeze_ledger.py"}
    assert set(FL.UNDO_LF1) == edited_tests and len(edited_tests) == 29, sorted(set(FL.UNDO_LF1) ^ edited_tests)
    assert {rel: len(p) for rel, p in FL.UNDO_LF1.items()} == PAIR_COUNTS_LF1 and sum(PAIR_COUNTS_LF1.values()) == 44
    for rel in sorted(FL.UNDO_LF1):
        now, base = now_text(rel), at_base(rel)
        for old, new in FL.UNDO_LF1[rel]:
            assert now.count(new) == 1 and base.count(old) >= 1, (rel, new[:120])
        assert FL.undo_lf1(rel, now) == base, rel                                                      # now -> BASE_LF1, byte for byte
        assert TR.unnamed(FL.undo_lf1(rel, now)) == TR.unnamed(base), rel
    chains = [(rel, old, new) for rel, pairs in FL.UNDO_LF1.items() for old, new in pairs if "FL.undo_lf1(" in new]
    assert sorted(rel for rel, _, _ in chains) == CHAIN_FILES_LF1
    for rel, old, new in chains:
        a, b = (ACC_A, ACC_B) if rel == "tests/test_wave2_pra_accounting.py" else (CHAIN_A, CHAIN_B)
        assert old.count(a) == 1 and new == old.replace(a, b), rel                                    # undo_lf1 innermost, exactly one ")" more
        assert old in {n for _, n in FL.UNDO_M4A[rel]}, rel                                            # M4A's chain string, so the paren count is pinned
    for rel in set(CHAIN_FILES_LF1):
        assert now_text(rel).count("FL.undo_m4a(") == now_text(rel).count("FL.undo_lf1(") >= 1, rel    # every chain of the file has it
    actual = set()
    for rel in sorted(edited_tests):
        b, n = TR.module_defs(at_base(rel)), TR.module_defs(now_text(rel))
        assert set(b) <= set(n), (rel, sorted(set(b) - set(n)))
        actual |= {f"{rel}::{k}" for k in set(n) if b.get(k) != n[k]}
    declared = set(FL.SEMANTIC_TESTS_LF1)
    assert actual == declared, {"undeclared": sorted(actual - declared), "declared_but_unchanged": sorted(declared - actual)}
    assert len(declared) == 38 and all(re.match(r"^LF1-M\d\d ", v) and len(v) > 60 for v in FL.SEMANTIC_TESTS_LF1.values())
    FL.UNDO_LF1["tests/_probe.py"] = [("y = 2\n", "y = 3\n")]
    try:
        assert FL.undo_lf1("tests/_probe.py", "x = 1\ny = 3\n") == "x = 1\ny = 2\n" and FL.undo_lf1("tests/other.py", "z\r\n") == "z\n"
    finally:
        del FL.UNDO_LF1["tests/_probe.py"]


# ============================================================================================================ F04L
REGION_NAMES_LF1 = ["BASE_LF1", "NEW_LF1", "EDITED_LF1", "SEMANTIC_LF1", "INSTRUMENTATION_LF1", "NEW_LEDGER_LF1", "_M4A_LF1", "_CH_LF1", "_AC_LF1", "_E_LF1",
                    "_U_LF1", "UNDO_LF1", "SEMANTIC_TESTS_LF1"]
SENTENCE_LF1 = (" + NEW_MDB + NEW_I1 + NEW_M4A + NEW_LF1 plus this ledger.", " + NEW_MDB + NEW_I1 + NEW_M4A plus this ledger.")


def test_F04L_the_ledger_changes_only_its_sentence_paragraph_declarations_helper_and_the_two_rehashed_entries():
    main_fl, fl = at_base("tests/freeze_ledger.py"), now_text("tests/freeze_ledger.py")
    led = lambda t: t[t.index("\nLEDGER = {\n") + 1:t.index("}\n", t.index("\nLEDGER = {\n")) + 2]  # noqa: E731
    main_ledger, ledger = ast.literal_eval(led(main_fl)[len("LEDGER = "):]), ast.literal_eval(led(fl)[len("LEDGER = "):])
    want = {k for k in main_ledger if k in FL.EDITED_LF1}
    assert want == {".github/ci/pytest_groups.json", "tests/test_strategy_validation_62.py"}
    bad = sorted((rel, FL.sha(now_text(rel))) for rel in want if ledger.get(rel) != FL.sha(now_text(rel)))
    assert not bad, "re-hash these LEDGER entries:\n" + "\n".join(f'    "{r}": "{h}",' for r, h in bad)
    for a in ("\nLEDGER = {\n", "\nBASE_B1 = ", "\nBASE_HDR4A = ", "\nBASE_HDR4B = ", "\nBASE_M4A = ", "\nBASE_LF1 = ", "\n\ndef unchanged(", "\n\n\ndef undo_b1(",
              "\n\n\ndef undo_hdr4a(", "\n\n\ndef undo_hdr4b(", "\n\n\ndef undo_m4a(", "\n\n\ndef undo_lf1(", "\nLF1 (lane F stage 1", SENTENCE_LF1[0]):
        assert fl.count(a) == 1, a
    assert fl.index("\nADDED_DEFS_M4A = ") < fl.index("\nBASE_LF1 = ")                                # the LF1 block after M4A's
    assert fl.index("\n\n\ndef undo_m4a(") < fl.index("\n\n\ndef undo_lf1(") < fl.index("\n\ndef unchanged(")   # undo_lf1 after undo_m4a
    assert not [l for l in fl.split("\n") if l.startswith("LF1 (") and not l.startswith("LF1 (lane F stage 1")]
    region = ast.parse(fl[fl.index("BASE_LF1 = "):fl.index("\nLEDGER = {\n") + 1]).body
    assert [ast.unparse(t) for n in region for t in (n.targets if isinstance(n, ast.Assign) else [n.target])] == REGION_NAMES_LF1
    assert set(ledger) == set(main_ledger)                                                               # no new registration
    rehashed = {k for k in main_ledger if main_ledger[k] != ledger[k]}
    assert rehashed == want, sorted(rehashed ^ want)
    for rel in rehashed:
        assert ledger[rel] == FL.sha(now_text(rel)) == FL.ledger_at(FL.BASE_AO)[rel], rel   # Task AO r2 (design 7a): LF1's hashes against its texts, both at BASE_AO
    assert ledger == FL.ledger_at(FL.BASE_AO)   # Task AO r2 (design 7a): the ledger as a whole at BASE_AO; the live one is tests/test_ao_freeze.py F05A's
    i = fl.index
    assert fl[i("BASE_B1 = "):i("BASE_LF1 = ")] == main_fl[main_fl.index("BASE_B1 = "):main_fl.index("\nLEDGER = {\n")]          # (b1)'s, HDR-4a's, HDR-4b's and M4A's blocks, as at BASE_LF1
    assert fl[i("\nM4A restage (S5 M4a"):i("\nLF1 (lane F stage 1")] == main_fl[main_fl.index("\nM4A restage (S5 M4a"):main_fl.index('"""', 10)]
    start = fl.index("\nLF1 (lane F stage 1")
    rebuilt = fl.replace(fl[start:fl.index('"""', start)], "", 1)
    rebuilt = rebuilt.replace(rebuilt[rebuilt.index("BASE_LF1 = "):rebuilt.index("\nLEDGER = {\n")], "", 1)
    rebuilt = rebuilt.replace(rebuilt[rebuilt.index("\n\n\ndef undo_lf1(") + 1:rebuilt.index("\n\ndef unchanged(") + 1], "", 1)
    rebuilt = rebuilt.replace(led(rebuilt), led(main_fl), 1).replace(*SENTENCE_LF1, 1)
    assert rebuilt == main_fl                                                                            # the sentence, the paragraph, the declarations, one helper, the ledger
    assert FL.ledger_at(FL.BASE_LF1) == main_ledger
    for rel in FL.LEDGER:
        assert FL.view(rel, FL.now_text(rel)) == FL.base_text(rel), rel                                   # every registered file still reads as main (BASE_68)


# ============================================================================================================ X01L
def test_X01L_the_two_modules_import_only_allowed_name_nothing_forbidden_and_open_no_file_for_writing():
    for rel in sorted(MD_NEW_LF1):
        text = now_text(rel)
        tree = ast.parse(text)
        mods = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        bad = {m for m in mods if not any(m == q or m.startswith(q + ".") for q in TRV.ALLOWED)}
        assert mods and not bad, (rel, sorted(bad))
        assert not mods & {"os", "io", "shutil", "pathlib", "tempfile", "socket", "sqlite3", "research_gate", "md_eval.engine", "md_eval.signals"}, (rel, sorted(mods))
        for word in FORBIDDEN_WORDS_LF1:
            assert word not in text, (rel, word)
        writes = [c.lineno for c in ast.walk(tree) if isinstance(c, ast.Call) and (
            (isinstance(c.func, ast.Name) and c.func.id == "open") or (isinstance(c.func, ast.Attribute) and c.func.attr in WRITERS_LF1))]
        assert not writes, (rel, writes)


# ============================================================================================================ F05L
def test_F05L_the_m4a_freeze_test_reads_lf1_files_at_base_lf1():
    assert set(TM4.LF1_MOVED) == FL.EDITED_LF1 - {"tests/test_m4a_freeze.py"} and len(TM4.LF1_MOVED) == len(set(TM4.LF1_MOVED)) == 30
    src = now_text("tests/test_m4a_freeze.py")
    assert "    if rel in LF1_MOVED:\n        return TR.at(FL.BASE_LF1, rel)\n" in src
    assert '    return set(_git("diff", "--name-only", base, FL.BASE_LF1).split())\n' in src
    assert src.count("h.load()") == 1 and src.count("FL.LEDGER[") == 1 and " and ledger == FL.LEDGER " not in src   # ◆ r2.3: the one of each is F06M's own string literal
    assert TM4.changed_files(FL.BASE_M4A) == FL.NEW_M4A | FL.EDITED_M4A          # M4A as committed (9805415f)
    for rel in ("tests/freeze_ledger.py", ".github/ci/pytest_groups.json", "tests/test_market_intel_70.py"):
        assert TM4.now_text(rel) == at_base(rel) != now_text(rel), rel             # M4A's test reads LF1's files as M4A left them
