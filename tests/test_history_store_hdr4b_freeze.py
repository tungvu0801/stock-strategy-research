"""
HDR-4b (factors, bundle and app index): the freeze pins of stage HDR4B, as every stage since 6.8 (HDR's specification r3 section 5.5, with the
developer brief's B-4, B-5 and B-7).
  F01  the working-tree change set since BASE_HDR4B (the HDR-4a commit) is exactly NEW_HDR4B + EDITED_HDR4B, untracked and ignored files
       included; nothing is deleted; the production edits are exactly SEMANTIC_HDR4B's keys; history_store/validate.py is byte-identical to
       BASE_HDR4B; no file under historical_data/, research_gate/ or md_eval/ changes
  F02  the CI manifest gains exactly the four new test files, after test_history_store_freeze.py in the core group; the live count holds
  F03  every in-place edit of an older test file (the 26 unions and HDR-4a's two tests: 28 files) is declared once in UNDO_HDR4B and undone
       exactly; every undo chain undoes HDR-4b innermost
  F04  over those 28 files the changed definitions are exactly SEMANTIC_TESTS_HDR4B, the added ones exactly ADDED_DEFS_HDR4B, nothing is
       removed; design 7a: the HDR-4a freeze test reads HDR-4b's edited files at BASE_HDR4B (HDR4B_MOVED)
  F05  the ledger changes only by the HDR4B block, undo_hdr4b and the re-hashed entries NEW_LEDGER_HDR4B, against the ledger at BASE_HDR4B
  X01  section 4.6: history_store imports only HDR-4a's ALLOWED plus os, uses os only for replace and fsync, names no guarded package, reads no
       clock; the census and structural guards of section 6.3; nothing outside history_store/ and tests/ names it
"""
import ast
import json
import re
import subprocess
from pathlib import Path

import freeze_ledger as FL
import test_history_store_core as TC
import test_history_store_freeze as TH
import test_recovery_freeze as TR

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ("scratchpad/", "runtime/", "data/market_intel", "logs/", "browser_tests/artifacts/")
PROD_HDR4B = {"history_store/__init__.py", "history_store/archive.py", "history_store/builds.py", "history_store/calendar_port.py", "history_store/ingest.py",
              "history_store/store.py"}
NEW_MODULES_HDR4B = {"history_store/actions.py", "history_store/app_index.py", "history_store/bundle.py", "history_store/contract_form.py",
                     "history_store/factors.py"}
CI_NEW_HDR4B = ("core", "test_history_store_freeze.py", ["test_history_store_factors.py", "test_history_store_observations.py",
                                                         "test_history_store_bundle.py", "test_history_store_hdr4b_freeze.py"])
REGION_NAMES_HDR4B = ["BASE_HDR4B", "NEW_HDR4B", "EDITED_HDR4B", "SEMANTIC_HDR4B", "NEW_LEDGER_HDR4B", "_A4_HDR4B", "_CH_HDR4B", "_AC_HDR4B", "_E_HDR4B",
                      "UNDO_HDR4B", "SEMANTIC_TESTS_HDR4B", "ADDED_DEFS_HDR4B"]
CHAIN_A, CHAIN_B = 'FL.undo_hdr4a(rel, now_text(rel))', 'FL.undo_hdr4a(rel, FL.undo_hdr4b(rel, now_text(rel)))'
ACC_A = 'FL.undo_hdr4a("tests/test_forward_paper_610a.py", (ROOT / "tests" / "test_forward_paper_610a.py").read_text(encoding="utf-8"))'
ACC_B = 'FL.undo_hdr4a("tests/test_forward_paper_610a.py", FL.undo_hdr4b("tests/test_forward_paper_610a.py", (ROOT / "tests" / "test_forward_paper_610a.py").read_text(encoding="utf-8")))'
ALLOWED_HDR4A = {"__future__", "contextlib", "dataclasses", "datetime", "gzip", "hashlib", "json", "math", "pathlib", "re", "sqlite3", "typing", "zlib",
                 "history_store"}                                                        # test_history_store_core.py:478-479 at BASE_HDR4B
GUARDED = ("historical_data", "market_intel", "md_eval", "research_data", "research_gate", "swing_eval", "swing_pullback")


def _git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def at_base(rel):
    return TR.at(FL.BASE_HDR4B, rel)


M4A_MOVED = tuple(sorted(FL.EDITED_M4A - {"tests/test_history_store_hdr4b_freeze.py"}))   # M4A restage (design 7a): its edited files, read at BASE_M4A (tests/test_m4a_freeze.py F06M)


AO_MOVED = tuple(sorted(FL.EDITED_AO - {"tests/test_history_store_hdr4b_freeze.py"}))   # Task AO r2 (design 7a): its edited files, read at BASE_AO (tests/test_ao_freeze.py F06A)
T3_MOVED = tuple(sorted(FL.EDITED_T3 - {"tests/test_history_store_hdr4b_freeze.py"}))   # Train 3 (design 7a): its edited files, read at BASE_T3


def now_text(rel):
    if rel in M4A_MOVED:
        return TR.at(FL.BASE_M4A, rel)
    if rel in AO_MOVED:
        return TR.at(FL.BASE_AO, rel)
    if rel in T3_MOVED:
        return TR.at(FL.BASE_T3, rel)
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def changed_files(base):
    # M4A restage (design 7a): HDR-4b's side is the fixed diff from `base` to BASE_M4A; the working tree's change set belongs to tests/test_m4a_freeze.py
    return set(_git("diff", "--name-only", base, FL.BASE_M4A).split())


# ============================================================================================================ F01
def test_F01_the_change_set_is_exactly_the_declared_files_and_validate_py_is_byte_identical():
    assert FL.BASE_HDR4B == "80b4e13135c6d6ac90861ae2be43bedfd8ea3032"
    assert subprocess.run(["git", "cat-file", "-e", f"{FL.BASE_HDR4B}^{{commit}}"], cwd=ROOT).returncode == 0
    assert subprocess.run(["git", "merge-base", "--is-ancestor", FL.BASE_HDR4A, FL.BASE_HDR4B], cwd=ROOT).returncode == 0
    changed = changed_files(FL.BASE_HDR4B)
    assert changed == FL.NEW_HDR4B | FL.EDITED_HDR4B, {"unexpected": sorted(changed - FL.NEW_HDR4B - FL.EDITED_HDR4B),
                                                       "missing": sorted((FL.NEW_HDR4B | FL.EDITED_HDR4B) - changed)}
    assert TH.hidden_files(("history_store", "tests")) == set()
    in_base = set(_git("ls-tree", "-r", "--name-only", FL.BASE_HDR4B).split())
    assert {p for p in changed if p not in in_base} == FL.NEW_HDR4B and {p for p in changed if p in in_base} == FL.EDITED_HDR4B
    assert (len(FL.NEW_HDR4B), len(FL.EDITED_HDR4B)) == (9, 36)
    assert not _git("diff", "--name-only", "--diff-filter=D", FL.BASE_HDR4B).split()
    assert {p for p in FL.EDITED_HDR4B if not p.startswith(("tests/", ".github/"))} == PROD_HDR4B == set(FL.SEMANTIC_HDR4B)
    assert all(re.match(r"^HDR4B-P\d\d ", v) and len(v) > 60 for v in FL.SEMANTIC_HDR4B.values())
    assert {p for p in FL.NEW_HDR4B if not p.startswith("tests/")} == NEW_MODULES_HDR4B
    assert {p for p in FL.EDITED_HDR4B if p.startswith(".github/")} == {".github/ci/pytest_groups.json"}
    assert subprocess.run(["git", "diff", "--quiet", FL.BASE_HDR4B, "--", "history_store/validate.py"], cwd=ROOT).returncode == 0
    assert _git("hash-object", "history_store/validate.py").strip() == _git("rev-parse", f"{FL.BASE_HDR4B}:history_store/validate.py").strip()
    assert not {p for p in changed if p.startswith(("historical_data/", "research_gate/", "md_eval/"))}
    assert subprocess.run(["git", "diff", "--quiet", FL.BASE_HDR4B, FL.BASE_M4A, "--", "historical_data", "research_gate", "md_eval", "tests/test_i1_census.py",
                           "tests/test_mda_freeze.py", "tests/test_mdb_freeze.py", "tests/test_historical_data_mda.py"], cwd=ROOT).returncode == 0
    package = {p.relative_to(ROOT).as_posix() for p in (ROOT / "history_store").rglob("*") if p.is_file()
               and not (p.suffix == ".pyc" and p.parent.name == "__pycache__")}
    t3 = {p for p in FL.NEW_T3 if p.startswith("history_store/")}   # Train 3 (HDR4CA_RESTAGE_ASSESSMENT row 28): its five new history_store modules (NEW_T3), set aside
    assert package - t3 == TH.PACKAGE_HDR4A | NEW_MODULES_HDR4B and len(package) == len(TC.MODULES) == 17, sorted(package)
    assert FL.NEW_LEDGER_HDR4B == {k for k in FL.LEDGER if k in FL.EDITED_HDR4B} == TH.REGISTERED_HDR4A


# ============================================================================================================ F02
def test_F02_the_ci_manifest_gains_exactly_the_four_new_test_files_in_the_core_group_and_the_live_count_holds():
    now, base = json.loads(now_text(".github/ci/pytest_groups.json")), json.loads(at_base(".github/ci/pytest_groups.json"))
    group, after, new = CI_NEW_HDR4B
    assert now["_doc"] == base["_doc"] and set(now) == set(base)
    assert {g: v for g, v in now["groups"].items() if g != group} == {g: v for g, v in base["groups"].items() if g != group}
    i = base["groups"][group]["files"].index(after) + 1
    assert i == len(base["groups"][group]["files"])                                       # at the end of the core group
    assert now["groups"][group] == {**base["groups"][group], "files": base["groups"][group]["files"][:i] + new + base["groups"][group]["files"][i:]}
    assert {p.split("/")[-1] for p in FL.NEW_HDR4B if p.startswith("tests/test_")} == set(new)
    count = sum(len(v["files"]) for v in base["groups"].values())
    assert sum(len(v["files"]) for v in now["groups"].values()) == count + 4   # M4A restage (design 7a): at BASE_M4A; the live helper count is F01M's of tests/test_m4a_freeze.py
    assert FL.ledger_at(FL.BASE_M4A)[".github/ci/pytest_groups.json"] == FL.sha(now_text(".github/ci/pytest_groups.json"))   # M4A restage (design 7a): both at BASE_M4A


# ============================================================================================================ F03
def test_F03_every_in_place_edit_is_declared_and_undone_exactly_and_every_chain_undoes_hdr4b_innermost():
    edited_tests = {p for p in FL.EDITED_HDR4B if p.startswith("tests/") and p.endswith(".py")} - {"tests/freeze_ledger.py"}
    assert set(FL.UNDO_HDR4B) == edited_tests and len(edited_tests) == 28, sorted(set(FL.UNDO_HDR4B) ^ edited_tests)
    assert edited_tests == {p for p in FL.EDITED_HDR4A if p.startswith("tests/test_")} | {"tests/test_history_store_core.py", "tests/test_history_store_freeze.py"}
    for rel in sorted(FL.UNDO_HDR4B):
        now, base = now_text(rel), at_base(rel)
        assert "\r" not in now, rel
        for old, new in FL.UNDO_HDR4B[rel]:
            assert old != new and now.count(new) == 1 and base.count(old) == 1, (rel, new[:120])
        assert FL.undo_hdr4b(rel, now) == base, rel                                       # now -> BASE_HDR4B, byte for byte
    chains = [(rel, old, new) for rel, pairs in FL.UNDO_HDR4B.items() for old, new in pairs if "FL.undo_hdr4b(" in new]
    assert len(chains) == 6, len(chains)
    for rel, old, new in chains:
        a, b = (ACC_A, ACC_B) if rel == "tests/test_wave2_pra_accounting.py" else (CHAIN_A, CHAIN_B)
        assert old.count(a) == 1 and new == old.replace(a, b), rel
        assert old in {n for _, n in FL.UNDO_HDR4A[rel]}, rel                             # HDR-4a's chain string, so the paren count is pinned
    assert FL.undo_hdr4b("tests/other.py", "z\r\n") == "z\n"
    FL.UNDO_HDR4B["tests/_probe.py"] = [("y = 2\n", "y = 3\n")]
    try:
        assert FL.undo_hdr4b("tests/_probe.py", "x = 1\ny = 3\n") == "x = 1\ny = 2\n"
    finally:
        del FL.UNDO_HDR4B["tests/_probe.py"]


# ============================================================================================================ F04
def test_F04_every_changed_and_added_definition_is_declared_and_hdr4a_reads_hdr4b_files_at_a_fixed_commit():
    changed, added, imports = set(), set(), set()
    for rel in sorted(FL.UNDO_HDR4B):
        base, now = at_base(rel), now_text(rel)
        b, n = TR.module_defs(base), TR.module_defs(now)
        assert set(b) <= set(n), (rel, sorted(set(b) - set(n)))                           # nothing removed
        added |= {f"{rel}::{k}" for k in set(n) - set(b)}
        changed |= {f"{rel}::{k}" for k in set(b) if b[k] != n[k]}
        if TR.unnamed(base) != TR.unnamed(now):
            imports.add(rel)
    assert changed == set(FL.SEMANTIC_TESTS_HDR4B), {"undeclared": sorted(changed - set(FL.SEMANTIC_TESTS_HDR4B)),
                                                     "declared_but_unchanged": sorted(set(FL.SEMANTIC_TESTS_HDR4B) - changed)}
    assert added == set(FL.ADDED_DEFS_HDR4B) == {"tests/test_history_store_core.py::=MODULES", "tests/test_history_store_freeze.py::=HDR4B_MOVED"}
    assert len(changed) == 40 and all(re.match(r"^HDR4B-[A-Z]\d\d ", v) and len(v) > 60 for v in {**FL.SEMANTIC_TESTS_HDR4B, **FL.ADDED_DEFS_HDR4B}.values())
    assert imports == {"tests/test_strategy_validation_62.py"}                            # its import of NEW_HDR4B (HDR4B-F02)
    assert set(TH.HDR4B_MOVED) == FL.EDITED_HDR4B - {"tests/test_history_store_freeze.py"} and len(TH.HDR4B_MOVED) == len(set(TH.HDR4B_MOVED))
    src = now_text("tests/test_history_store_freeze.py")
    assert "    if rel in HDR4B_MOVED:\n        return TR.at(FL.BASE_HDR4B, rel)\n" in src
    assert '    return set(_git("diff", "--name-only", base, FL.BASE_HDR4B).split())\n' in src
    hdr4a = set(_git("diff", "--name-only", FL.BASE_HDR4A, FL.BASE_HDR4B).split())
    assert TH.changed_files(FL.BASE_HDR4A) == hdr4a == FL.NEW_HDR4A | FL.EDITED_HDR4A                # HDR-4a as committed (80b4e131)
    for rel in ("tests/freeze_ledger.py", ".github/ci/pytest_groups.json", "tests/test_history_store_core.py", "tests/test_market_intel_70.py"):
        assert TH.now_text(rel) == at_base(rel) != now_text(rel), rel                     # the HDR-4a freeze test reads HDR-4b's files as HDR-4a left them


# ============================================================================================================ F05
def test_F05_the_ledger_changes_only_by_the_hdr4b_block_undo_hdr4b_and_the_rehashed_entries():
    base_fl, fl = at_base("tests/freeze_ledger.py"), now_text("tests/freeze_ledger.py")
    led = lambda t: t[t.index("\nLEDGER = {\n") + 1:t.index("}\n", t.index("\nLEDGER = {\n")) + 2]  # noqa: E731
    base_ledger, ledger = ast.literal_eval(led(base_fl)[len("LEDGER = "):]), ast.literal_eval(led(fl)[len("LEDGER = "):])
    assert FL.ledger_at(FL.BASE_HDR4B) == base_ledger and ledger == FL.ledger_at(FL.BASE_M4A) and set(ledger) == set(base_ledger)   # no new registration (M4A restage, design 7a: the ledger at BASE_M4A)
    rehashed = {k for k in base_ledger if base_ledger[k] != ledger[k]}
    assert rehashed == FL.NEW_LEDGER_HDR4B == {k for k in base_ledger if k in FL.EDITED_HDR4B}
    for rel in sorted(rehashed):
        assert ledger[rel] == FL.sha(now_text(rel)) != base_ledger[rel], rel
    for anchor in ("BASE_HDR4B = ", "\nLEDGER = {\n", "\n\n\ndef undo_hdr4b(", "\n\ndef unchanged(", "\n\n\ndef undo_hdr4a("):
        assert fl.count(anchor) == 1, anchor
    start, end = fl.index("BASE_HDR4B = "), fl.index("\nLEDGER = {\n")
    region = ast.parse(fl[start:end]).body
    assert [ast.unparse(t) for n in region for t in (n.targets if isinstance(n, ast.Assign) else [n.target])] == REGION_NAMES_HDR4B
    rebuilt = fl[:start] + fl[end:]
    rebuilt = rebuilt[:rebuilt.index("\n\n\ndef undo_hdr4b(")] + rebuilt[rebuilt.index("\n\ndef unchanged("):]
    rebuilt = rebuilt.replace(led(rebuilt), led(base_fl), 1)
    assert rebuilt == base_fl                                                                # the block, one helper, two values: nothing else
    for rel in FL.LEDGER:
        assert FL.view(rel, FL.now_text(rel)) == FL.base_text(rel), rel                      # every registered file still reads as main (BASE_68)


# ============================================================================================================ X01
def _calls(tree):
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call)]


def test_X01_isolation_text_clock_census_and_structural_guards():
    imports = TC.package_imports()
    assert sorted(imports) == TC.MODULES and TC.ALLOWED == ALLOWED_HDR4A | {"os"}
    assert {name: TC.refused(mods) for name, mods in imports.items()} == {name: [] for name in imports}
    for p in sorted((ROOT / "history_store").glob("*.py")):
        text = p.read_text(encoding="utf-8")
        tree = ast.parse(text)
        mods = TC.imported(tree)
        assert mods <= ALLOWED_HDR4A | {"os"} | {m for m in mods if m.startswith("history_store.")}, (p.name, sorted(mods))
        assert not [g for g in GUARDED if g in text], (p.name, [g for g in GUARDED if g in text])   # code, docstrings and comments
        assert {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "os"} <= {"replace", "fsync"}, p.name
        assert "environ" not in text and not any(isinstance(n, ast.ImportFrom) and n.module == "os" for n in ast.walk(tree)), p.name
        assert "datetime.now" not in text and "time" not in {m.split(".")[0] for m in mods} and "sys" not in mods, p.name
        assert '__name__ == "__main__"' not in text and "argparse" not in text, p.name                        # C01
        assert not [c for c in _calls(tree) if isinstance(c.func, ast.Name) and c.func.id in ("exec", "eval", "compile", "__import__")], p.name   # C02
        assert not [c for c in _calls(tree) if isinstance(c.func, ast.Attribute) and c.func.attr == "run" and isinstance(c.func.value, ast.Name)
                    and c.func.value.id in ("plan", "PL")], p.name                                             # C03
        assert not [c for c in _calls(tree) if getattr(c.func, "id", getattr(c.func, "attr", "")) in ("Admission", "AdmittedDataset", "AdmittedView",
                                                                                                         "ContractDouble")], p.name   # C07
        assert not {m for m in mods if m.split(".")[0] in ("backtest", "rotation", "ppe")}, p.name            # C09
        assert not [c for c in _calls(tree) if isinstance(c.func, ast.Attribute) and c.func.attr == "submit" and isinstance(c.func.value, ast.Name)
                    and c.func.value.id == "W"], p.name                                                       # test_alpaca_orders_46b.py:1013-1018
        assert not [k for c in _calls(tree) for k in c.keywords if k.arg == "allow_write"], p.name            # test_i1_synthetic_boundary.py:293-319
        assert not [c for c in _calls(tree) if getattr(c.func, "id", getattr(c.func, "attr", "")) == "read_guard"
                    and any(k.arg is None for k in c.keywords)], p.name
        assert not re.search(r"^\s*(import subprocess|from subprocess)", text, re.M), p.name                  # test_browser_harness_39.py:97-103
    users = []
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith(("history_store/", "tests/", ".venv/", "scratchpad/", ".claude/")) or "/site-packages/" in rel:
            continue
        if "history_store" in p.read_text(encoding="utf-8", errors="replace"):
            users.append(rel)
    assert users == ["research_gate/bridge.py"]                                                # Train 3 (HDR-4c-A r3 R3-3, option (d); HDR4CA_RESTAGE_ASSESSMENT row 28): the reader's one exemption
