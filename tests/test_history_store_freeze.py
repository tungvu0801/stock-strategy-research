"""
HDR-4a (the history store core): the freeze pins of stage HDR4A, as every stage since 6.8 (HDR's specification section 5).
  F01H  the change set since BASE_HDR4A (the (b1) merge commit) is exactly NEW_HDR4A + EDITED_HDR4A, untracked and ignored files included
        (hidden_files: only a *.pyc directly in a __pycache__ directory and tests/.pytest_cache/ are skipped); nothing is deleted; no existing
        production file changed (SEMANTIC_HDR4A is empty, no new registration); history_store/ holds exactly its seven declared files
  F02H  the CI manifest gains exactly the two new test files, at the end of the core group; the live count holds
  F03H  every in-place edit of an older test file is declared once (UNDO_HDR4A) and undone exactly; every undo chain undoes HDR-4a innermost
  F04H  every changed older test definition is declared with its reason (SEMANTIC_TESTS_HDR4A); the one changed import is the 6.2 test's
  F05H  the ledger changes only by the HDR4A block, undo_hdr4a and the re-hashed entries of the two registered files HDR-4a edits
  X01H  the import isolation of section 4, both ways: history_store imports no forbidden module, and no file outside history_store/ and
        tests/ names it
"""
import ast
import importlib.util
import json
import re
import subprocess
from pathlib import Path

import freeze_ledger as FL
import test_history_store_core as TC
import test_recovery_freeze as TR

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ("scratchpad/", "runtime/", "data/market_intel", "logs/", "browser_tests/artifacts/")
PACKAGE_HDR4A = {"history_store/__init__.py", "history_store/archive.py", "history_store/builds.py", "history_store/calendar_port.py",
                 "history_store/ingest.py", "history_store/store.py", "history_store/validate.py"}
CI_NEW_HDR4A = ("core", "test_workspace_28d.py", ["test_history_store_core.py", "test_history_store_freeze.py"])
REGISTERED_HDR4A = {".github/ci/pytest_groups.json", "tests/test_strategy_validation_62.py"}   # registered files HDR-4a edits: re-hashed
REGION_NAMES_HDR4A = ["BASE_HDR4A", "NEW_HDR4A", "EDITED_HDR4A", "SEMANTIC_HDR4A", "NEW_LEDGER_HDR4A", "_B1_HDR4A", "_CH_HDR4A", "_AC_HDR4A",
                      "_E_HDR4A", "UNDO_HDR4A", "SEMANTIC_TESTS_HDR4A"]
CHAIN_A, CHAIN_B = 'FL.undo_b1(rel, now_text(rel))', 'FL.undo_b1(rel, FL.undo_hdr4a(rel, now_text(rel)))'
ACC_A = 'FL.undo_b1("tests/test_forward_paper_610a.py", (ROOT / "tests" / "test_forward_paper_610a.py").read_text(encoding="utf-8"))'
ACC_B = 'FL.undo_b1("tests/test_forward_paper_610a.py", FL.undo_hdr4a("tests/test_forward_paper_610a.py", (ROOT / "tests" / "test_forward_paper_610a.py").read_text(encoding="utf-8")))'


def _git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def at_base(rel):
    return TR.at(FL.BASE_HDR4A, rel)


HDR4B_MOVED = tuple(sorted(FL.EDITED_HDR4B - {"tests/test_history_store_freeze.py"}))   # HDR-4b (design 7a): its edited files, read at BASE_HDR4B (tests/test_history_store_hdr4b_freeze.py F04)


AO_MOVED = tuple(sorted(FL.EDITED_AO - {"tests/test_history_store_freeze.py"}))   # Task AO r2 (design 7a): its edited files, read at BASE_AO (tests/test_ao_freeze.py F06A)


def now_text(rel):
    if rel in HDR4B_MOVED:
        return TR.at(FL.BASE_HDR4B, rel)
    if rel in AO_MOVED:
        return TR.at(FL.BASE_AO, rel)
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def changed_files(base):
    # HDR-4b (design 7a): HDR-4a's side is the fixed diff from `base` to BASE_HDR4B; the working tree's change set belongs to tests/test_history_store_hdr4b_freeze.py
    return set(_git("diff", "--name-only", base, FL.BASE_HDR4B).split())


def hidden_files(dirs):
    """Every file on disk under `dirs` that git neither tracks nor lists as untracked (an ignored file), names only. Skipped: a *.pyc whose
    parent directory is __pycache__, and the subtree tests/.pytest_cache/ (pytest's rootdir cache)."""
    known = set(_git("ls-files", "--cached", "--", *dirs).splitlines()) | set(_git("ls-files", "--others", "--exclude-standard", "--", *dirs).splitlines())
    out = set()
    for d in dirs:
        for p in (ROOT / d).rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(ROOT).as_posix()
            if (p.suffix == ".pyc" and p.parent.name == "__pycache__") or rel.startswith("tests/.pytest_cache/"):
                continue
            if rel not in known:
                out.add(rel)
    return out


def _ci_helper():
    spec = importlib.util.spec_from_file_location("ci_pytest_groups", ROOT / "scripts" / "ci_pytest_groups.py")
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    return h


# ============================================================================================================ F01H
def test_F01H_the_change_set_is_exactly_the_declared_files_and_no_existing_production_file_changed():
    assert FL.BASE_HDR4A == "1fe63dd08e2a2c7b1092858efd9395a93951d236"
    assert subprocess.run(["git", "cat-file", "-e", f"{FL.BASE_HDR4A}^{{commit}}"], cwd=ROOT).returncode == 0
    changed = changed_files(FL.BASE_HDR4A)
    assert changed == FL.NEW_HDR4A | FL.EDITED_HDR4A, {"unexpected": sorted(changed - FL.NEW_HDR4A - FL.EDITED_HDR4A),
                                                       "missing": sorted((FL.NEW_HDR4A | FL.EDITED_HDR4A) - changed)}
    assert hidden_files(("history_store", "tests")) == set()
    in_base = set(_git("ls-tree", "-r", "--name-only", FL.BASE_HDR4A).split())
    assert {p for p in changed if p not in in_base} == FL.NEW_HDR4A and {p for p in changed if p in in_base} == FL.EDITED_HDR4A
    assert (len(FL.NEW_HDR4A), len(FL.EDITED_HDR4A)) == (9, 28)
    assert not _git("diff", "--name-only", "--diff-filter=D", FL.BASE_HDR4A, FL.BASE_HDR4B).split()
    assert {p for p in FL.EDITED_HDR4A if not p.startswith("tests/")} == {".github/ci/pytest_groups.json"}          # no production file edited
    assert {p for p in FL.EDITED_HDR4A if p.startswith("tests/") and not p.startswith("tests/test_")} == {"tests/freeze_ledger.py"}
    assert FL.SEMANTIC_HDR4A == {} and FL.NEW_LEDGER_HDR4A == set()
    package = set(_git("ls-tree", "-r", "--name-only", FL.BASE_HDR4B, "--", "history_store").split())   # HDR-4b (design 7a): the package as HDR-4a committed it
    assert package == PACKAGE_HDR4A == {p for p in FL.NEW_HDR4A if p.startswith("history_store/")}, sorted(package)


# ============================================================================================================ F02H
def test_F02H_the_ci_manifest_gains_exactly_the_two_new_test_files_in_the_core_group_and_the_live_count_holds():
    now, base = json.loads(now_text(".github/ci/pytest_groups.json")), json.loads(at_base(".github/ci/pytest_groups.json"))
    group, after, new = CI_NEW_HDR4A
    assert now["_doc"] == base["_doc"] and set(now) == set(base)
    assert {g: v for g, v in now["groups"].items() if g != group} == {g: v for g, v in base["groups"].items() if g != group}
    i = base["groups"][group]["files"].index(after) + 1
    assert now["groups"][group] == {**base["groups"][group], "files": base["groups"][group]["files"][:i] + new + base["groups"][group]["files"][i:]}
    assert {p.split("/")[-1] for p in FL.NEW_HDR4A if p.startswith("tests/test_")} == set(new)
    count = sum(len(v["files"]) for v in base["groups"].values())
    assert sum(len(v["files"]) for v in now["groups"].values()) == count + 2   # HDR-4b (design 7a): at BASE_HDR4B; the live helper count is F02's of tests/test_history_store_hdr4b_freeze.py


# ============================================================================================================ F03H
def test_F03H_every_in_place_edit_is_declared_and_undone_exactly_and_every_chain_undoes_hdr4a_innermost():
    edited_tests = {p for p in FL.EDITED_HDR4A if p.startswith("tests/") and p.endswith(".py")} - {"tests/freeze_ledger.py"}
    assert set(FL.UNDO_HDR4A) == edited_tests and len(edited_tests) == 26, sorted(set(FL.UNDO_HDR4A) ^ edited_tests)
    for rel in sorted(FL.UNDO_HDR4A):
        now, base = now_text(rel), at_base(rel)
        for old, new in FL.UNDO_HDR4A[rel]:
            assert old != new and now.count(new) == 1 and base.count(old) == 1, (rel, new[:120])
        assert FL.undo_hdr4a(rel, now) == base, rel                                             # now -> BASE_HDR4A, byte for byte
    chains = [(rel, old, new) for rel, pairs in FL.UNDO_HDR4A.items() for old, new in pairs if "FL.undo_hdr4a(" in new]
    assert len(chains) == 6, len(chains)
    for rel, old, new in chains:
        a, b = (ACC_A, ACC_B) if rel == "tests/test_wave2_pra_accounting.py" else (CHAIN_A, CHAIN_B)
        assert old.count(a) == 1 and new == old.replace(a, b), rel
        assert old in {n for _, n in FL.UNDO_B1[rel]}, rel                                      # (b1)'s chain string, so the paren count is pinned
    assert FL.undo_hdr4a("tests/other.py", "z\r\n") == "z\n"
    FL.UNDO_HDR4A["tests/_probe.py"] = [("y = 2\n", "y = 3\n")]
    try:
        assert FL.undo_hdr4a("tests/_probe.py", "x = 1\ny = 3\n") == "x = 1\ny = 2\n"
    finally:
        del FL.UNDO_HDR4A["tests/_probe.py"]


# ============================================================================================================ F04H
def test_F04H_every_changed_older_test_definition_is_declared_with_its_reason():
    actual, imports = set(), set()
    for rel in sorted(FL.UNDO_HDR4A):
        base, now = at_base(rel), now_text(rel)
        b, n = TR.module_defs(base), TR.module_defs(now)
        assert set(b) == set(n), (rel, sorted(set(b) ^ set(n)))                                  # no definition added or removed
        actual |= {f"{rel}::{k}" for k in n if b[k] != n[k]}
        if TR.unnamed(base) != TR.unnamed(now):
            imports.add(rel)
    declared = set(FL.SEMANTIC_TESTS_HDR4A)
    assert actual == declared, {"undeclared": sorted(actual - declared), "declared_but_unchanged": sorted(declared - actual)}
    assert len(declared) == 32 and all(re.match(r"^HDR4A-[A-Z]\d\d ", v) and len(v) > 60 for v in FL.SEMANTIC_TESTS_HDR4A.values())
    assert imports == {"tests/test_strategy_validation_62.py"}                                    # its import of NEW_HDR4A (HDR4A-F02)


# ============================================================================================================ F05H
def test_F05H_the_ledger_changes_only_by_the_hdr4a_block_undo_hdr4a_and_the_two_rehashed_entries():
    main_fl, fl = at_base("tests/freeze_ledger.py"), now_text("tests/freeze_ledger.py")
    led = lambda t: t[t.index("\nLEDGER = {\n") + 1:t.index("}\n", t.index("\nLEDGER = {\n")) + 2]  # noqa: E731
    main_ledger, ledger = ast.literal_eval(led(main_fl)[len("LEDGER = "):]), ast.literal_eval(led(fl)[len("LEDGER = "):])
    want = {k for k in main_ledger if k in FL.EDITED_HDR4A}
    assert want == REGISTERED_HDR4A and set(ledger) == set(main_ledger)                          # no new registration
    assert {k for k in main_ledger if main_ledger[k] != ledger[k]} == want
    for rel in sorted(want):
        assert ledger[rel] == FL.sha(now_text(rel)) != main_ledger[rel], rel   # HDR-4b (design 7a): both at BASE_HDR4B
        assert FL.view(rel, FL.now_text(rel)) == FL.base_text(rel), rel                          # still read as main (BASE_68) by older tests
    for anchor in ("BASE_HDR4A = ", "\nLEDGER = {\n", "\n\n\ndef undo_hdr4a(", "\n\ndef unchanged("):
        assert fl.count(anchor) == 1, anchor
    start, end = fl.index("BASE_HDR4A = "), fl.index("\nLEDGER = {\n")
    region = ast.parse(fl[start:end]).body
    assert [ast.unparse(t) for n in region for t in (n.targets if isinstance(n, ast.Assign) else [n.target])] == REGION_NAMES_HDR4A
    rebuilt = fl[:start] + fl[end:]
    rebuilt = rebuilt[:rebuilt.index("\n\n\ndef undo_hdr4a(")] + rebuilt[rebuilt.index("\n\ndef unchanged("):]
    rebuilt = rebuilt.replace(led(rebuilt), led(main_fl), 1)
    assert rebuilt == main_fl                                                                    # the block, one helper, two values: nothing else


# ============================================================================================================ X01H
def test_X01H_the_import_isolation_of_section_4_holds_both_ways():
    imports = TC.package_imports()
    assert sorted(imports) == TC.MODULES   # HDR-4b: the twelve modules (HDR4B-C1)
    assert {name: TC.refused(mods) for name, mods in imports.items()} == {name: [] for name in imports}
    users = []
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith(("history_store/", "tests/", ".venv/", "scratchpad/", ".claude/")) or "/site-packages/" in rel:
            continue
        if "history_store" in p.read_text(encoding="utf-8", errors="replace"):
            users.append(rel)
    assert users == ["research_gate/bridge.py"]                                                  # Train 3 (HDR-4c-A r3 R3-3, option (d); HDR4CA_RESTAGE_ASSESSMENT row 27): the reader's one exemption
