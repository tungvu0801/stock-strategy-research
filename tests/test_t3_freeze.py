"""
Train 3 (PROD-01 + the HDR restage; AUTH COORD_814, COORD_815: the one shared freeze registration of Train 3, TRAIN3_TASK.md section 6): the freeze pins
of Train 3. BASE_T3 is main ff2693cf (Train 2 merged); Train 2 is the stage directly below (design 7a: the older freeze tests read Train 3's files at BASE_T3).
  F01T3  the change set since BASE_T3 is exactly NEW_T3 + EDITED_T3 (untracked files included), nothing is deleted; the production edits are
         scanner_feed/feed.py (PROD-01) and HDR's nine restaged history_store and research_gate files; the new production files are HDR's five
         history_store modules; the one .github file is the CI manifest; SEMANTIC_T3, INSTRUMENTATION_T3 and NEW_LEDGER_T3 are empty
  F02T3  scanner_feed/feed.py changes only by the two inserted PROD-01 lines; every other line is BASE_T3's
  F03T3  the moved I1 pins equal the HDR-D-5 values of TRAIN3_TASK.md section 5.1, and the files they pin
  F07T3  the CI manifest gains exactly the seven Train 3 test files in core after test_t2_watchlist_view.py, at the two fixed commits BASE_T3 and
         T3_COMMIT (CI-1); the live count holds
  F07C1  CI-1: the live CI manifest is Train 3's with exactly test_wave2_prb_sessions.py moved from execution to the end of account; its ledger hash
  F08T3  every in-place edit of an older test file is undone exactly; every changed older test definition is declared with its reason
  F12T3  the ledger changes only the Train 3 block, its two helpers, the docstring's set list, the moved I1 pins and the re-hashed entries
  X01T3  the isolation check X01 of the stopped HDR4C stage test (HDR-4c-A r3 R3-6.1), recursive over history_store/**/*.py: HDR-4a's ALLOWED plus os,
         os only for replace and fsync, no guarded package named, no environment or clock, the census guards C01 C02 C03 C07 C09, no submit, no
         allow_write, no read_guard(**), no subprocess; history_store/boundary.py and history_store/vendors/ import only the standard library and
         history_store; outside history_store/ and tests/ only research_gate/bridge.py names history_store, and only inside functions (HDR-D-4 (b))
"""
import ast
import difflib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import freeze_ledger as FL  # noqa: E402
import test_history_store_core as TC  # noqa: E402
import test_history_store_hdr4b_freeze as T4B  # noqa: E402
import test_i1_freeze as TI  # noqa: E402
import test_recovery_freeze as TR  # noqa: E402

SCRATCH = ("scratchpad/", "runtime/", "data/market_intel", "logs/", "browser_tests/artifacts/")
CI = ".github/ci/pytest_groups.json"
T3_COMMIT = "0a64174870f1b412a1af8e247f86ee9064825222"                                        # Train 3 as merged (PR #76)
MOVED_CI1 = "test_wave2_prb_sessions.py"                                                       # CI-1: the one module that changes its CI group
FEED = "scanner_feed/feed.py"
PROD_HDR_T3 = {"history_store/__init__.py", "history_store/builds.py", "history_store/bundle.py", "history_store/contract_form.py", "history_store/ingest.py",
               "history_store/store.py", "research_gate/admit.py", "research_gate/bridge.py", "research_gate/synthetic_allowlist.py"}
NEW_MODULES_T3 = {"history_store/boundary.py", "history_store/increment.py", "history_store/report.py", "history_store/vendors/__init__.py",
                  "history_store/vendors/alpaca_basic_daily_v1.py"}
NEW_MODULES_HDR4C = {"history_store/boundary.py", "history_store/vendors/__init__.py", "history_store/vendors/alpaca_basic_daily_v1.py"}   # HDR-4c-A r3 R3-6.1
NAMERS_T3 = ["research_gate/bridge.py"]
LANE_TESTS_T3 = {"tests/i1_builders.py", "tests/test_history_store_bundle.py", "tests/test_history_store_core.py", "tests/test_i1_synthetic_boundary.py"}   # HDR's restaged test edits
T3_TESTS = ["test_history_store_admission.py", "test_history_store_increment.py", "test_history_store_report.py", "test_history_store_vendor_alpaca.py",
            "test_t3_freeze.py", "test_t3_scan_sequence.py", "test_t3_store_bundle_limits.py"]
PROD01_LINES = ["    if not all(isinstance(element, str) for h in HORIZONS for element in sequence[h]):  # PROD-01: text only",
                "        return False"]
HDR_D5_SHA256 = "07430a540c8a4ddf931a2d352bcc4f25c9abc1d6192ff9936d5a3b0eb673fdd7"                     # TRAIN3_TASK.md section 5.1 (HDR-D-5)
HDR_D5_BLOBS = {"research_gate/admit.py": "4a714cccaca60152eace06c9863a65e75d63d608", "research_gate/bridge.py": "e0734de8779416a7834bc14ad7511f0ee6b4324c",
                "research_gate/synthetic_allowlist.py": "525c73908d46d336f165749b82953c759fdf6b83"}
REGION_NAMES_T3 = ["BASE_T3", "NEW_T3", "EDITED_T3", "SEMANTIC_T3", "INSTRUMENTATION_T3", "NEW_LEDGER_T3", "UNDO_T3", "SEMANTIC_TESTS_T3"]


def _git(*a):
    return TR._git(*a)                                                                         # git, cwd ROOT, capture_output, text, check=True


def at_base(rel):
    return TR.at(FL.BASE_T3, rel)


def now_text(rel):
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def changed_files():
    c = set(_git("diff", "--name-only", FL.BASE_T3).split()) | set(_git("ls-files", "--others", "--exclude-standard").split())
    return {p for p in c if not p.startswith(SCRATCH) and (ROOT / p).exists()}


def line_ops(rel):
    base, now = at_base(rel).split("\n"), now_text(rel).split("\n")
    return base, now, [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base, now, autojunk=False).get_opcodes() if t != "equal"]


# ============================================================================================================ F01T3
def test_F01T3_the_change_set_is_exactly_the_declared_files_with_no_deletion():
    assert FL.BASE_T3 == "ff2693cff2e78ad9cd5f8d7c24b4379fe172fa33" and _git("cat-file", "-e", f"{FL.BASE_T3}^{{commit}}") == ""
    assert _git("merge-base", "--is-ancestor", FL.BASE_T2, FL.BASE_T3) == ""                        # Train 2 is the stage directly below
    changed = changed_files()
    assert changed == FL.NEW_T3 | FL.EDITED_T3, {"unexpected": sorted(changed - FL.NEW_T3 - FL.EDITED_T3), "missing": sorted((FL.NEW_T3 | FL.EDITED_T3) - changed)}
    in_base = set(_git("ls-tree", "-r", "--name-only", FL.BASE_T3).split())
    assert {p for p in changed if p not in in_base} == FL.NEW_T3 and {p for p in changed if p in in_base} == FL.EDITED_T3 and not FL.NEW_T3 & FL.EDITED_T3
    assert not _git("diff", "--name-only", "--diff-filter=D", FL.BASE_T3).split()
    assert {p for p in FL.EDITED_T3 if not p.startswith(("tests/", ".github/"))} == {FEED} | PROD_HDR_T3   # PROD-01 and HDR's nine restaged files
    assert {p for p in FL.NEW_T3 if not p.startswith("tests/")} == NEW_MODULES_T3                        # HDR's five new modules
    assert {p for p in FL.NEW_T3 if p.startswith("tests/") and not p.startswith("tests/test_")} == {p for p in FL.NEW_T3 if p.startswith("tests/fixtures/hdr4c_a/par1/")}
    assert len({p for p in FL.NEW_T3 if p.startswith("tests/fixtures/")}) == 11                         # the 11 par1 fixtures (T3_HDR_MANIFEST.txt)
    assert LANE_TESTS_T3 <= FL.EDITED_T3
    assert {p for p in FL.NEW_T3 | FL.EDITED_T3 if p.startswith(".github/")} == {CI}                       # no workflow, no other .github file
    assert all(p.startswith("tests/test_") and p.endswith(".py") for p in _bookkeeping_tests())          # bookkeeping only in older test files
    assert FL.SEMANTIC_T3 == {} and FL.INSTRUMENTATION_T3 == {} and FL.NEW_LEDGER_T3 == set()


# ============================================================================================================ F02T3
def test_F02T3_feed_py_changes_only_by_the_two_prod01_lines():
    base, now, ops = line_ops(FEED)
    assert len(ops) == 1, ops
    tag, i1, i2, j1, j2 = ops[0]
    assert tag == "insert" and i1 == i2 == j1 and j2 == j1 + 2, ops                                     # two added lines, no base line changes
    k = base.index('    if not _has(doc, "results", list) or not _has(doc, "disclaimer", str):')       # difflib may place the insert one line earlier
    assert base.count(base[k]) == 1 and now == base[:k] + PROD01_LINES + base[k:]


# ============================================================================================================ F03T3
def test_F03T3_the_moved_i1_pins_equal_the_hdr_d5_values():
    assert FL.SYNTHETIC_ALLOWLIST_SHA256_I1 == HDR_D5_SHA256 == FL.sha(now_text("research_gate/synthetic_allowlist.py"))
    for rel, blob in HDR_D5_BLOBS.items():
        assert FL.REVIEWED_BLOBS_I1[rel] == blob == _git("hash-object", rel).strip(), rel


# ============================================================================================================ F07T3
def test_F07T3_the_ci_manifest_gains_exactly_the_seven_train_3_files_in_core_and_the_live_count_holds():
    doc, base_doc = json.loads(TR.at(T3_COMMIT, CI)), json.loads(at_base(CI))
    groups, base_groups = doc["groups"], base_doc["groups"]
    assert doc["_doc"] == base_doc["_doc"] and set(groups) == set(base_groups)
    assert {g: v for g, v in groups.items() if g != "core"} == {g: v for g, v in base_groups.items() if g != "core"}
    i = base_groups["core"]["files"].index("test_t2_watchlist_view.py") + 1
    assert base_groups["core"]["files"][i] == "test_trader_view_55.py"
    assert groups["core"] == {**base_groups["core"], "files": base_groups["core"]["files"][:i] + T3_TESTS + base_groups["core"]["files"][i:]}
    assert T3_TESTS == sorted(T3_TESTS) == sorted(p.split("/")[-1] for p in FL.NEW_T3 if p.startswith("tests/test_"))
    assert FL.ledger_at(T3_COMMIT)[CI] == FL.sha(TR.at(T3_COMMIT, CI))
    h = TI._ci_helper()
    total = sum(len(v["files"]) for v in h.load().values())
    assert h.problems(h.load()) == [] and total == sum(len(v["files"]) for v in base_groups.values()) + 7 == len(h.discovered())


def test_F07C1_exactly_one_module_moves_from_execution_to_account_and_nothing_else_in_the_ci_list():
    assert _git("merge-base", "--is-ancestor", FL.BASE_T3, T3_COMMIT) == ""
    doc, old_doc = json.loads(now_text(CI)), json.loads(TR.at(T3_COMMIT, CI))
    groups, old = doc["groups"], old_doc["groups"]
    assert {k: v for k, v in doc.items() if k != "groups"} == {k: v for k, v in old_doc.items() if k != "groups"}
    assert list(groups) == list(old) and len(groups) == 8
    assert {g: v for g, v in groups.items() if g not in ("execution", "account")} == {g: v for g, v in old.items() if g not in ("execution", "account")}
    assert old["execution"]["files"].count(MOVED_CI1) == 1 and MOVED_CI1 not in old["account"]["files"]
    assert groups["execution"] == {**old["execution"], "files": [f for f in old["execution"]["files"] if f != MOVED_CI1]}
    assert groups["account"] == {**old["account"], "files": old["account"]["files"] + [MOVED_CI1]}
    assert FL.LEDGER[CI] == FL.sha(now_text(CI))
    h = TI._ci_helper()
    assert h.problems(h.load()) == []


# ============================================================================================================ F08T3
def _bookkeeping_tests():
    return {p for p in FL.EDITED_T3 if p.startswith("tests/") and p.endswith(".py")} - {"tests/freeze_ledger.py"} - LANE_TESTS_T3


def test_F08T3_every_in_place_edit_of_an_older_test_is_undone_exactly():
    assert set(FL.UNDO_T3) == _bookkeeping_tests(), sorted(set(FL.UNDO_T3) ^ _bookkeeping_tests())
    for rel in sorted(FL.UNDO_T3):
        now, base = now_text(rel), at_base(rel)
        assert FL.UNDO_T3[rel], rel
        for old, new in FL.UNDO_T3[rel]:
            assert now.count(new) == 1 and base.count(old) >= 1 and old != new, (rel, new[:120])
        assert FL.undo_t3(rel, now) == base, rel                                                # the edited text with the undo applied is the file at BASE_T3
        assert TR.unnamed(FL.undo_t3(rel, now)) == TR.unnamed(base), rel
    FL.UNDO_T3.setdefault("tests/_probe_t3.py", [("y = 2\n", "y = 3\n")])
    try:
        assert FL.undo_t3("tests/_probe_t3.py", "x = 1\ny = 3\n") == "x = 1\ny = 2\n" and FL.undo_t3("tests/other.py", "z\r\n") == "z\n"
    finally:
        FL.UNDO_T3.pop("tests/_probe_t3.py")
    assert FL.pre_t3(FEED, "x") == "x" and FL.pre_t3("config.py", "x") == "x"                     # SEMANTIC_T3 is empty: every file passes through


def test_F08T3D_every_changed_older_test_definition_is_declared():
    actual = set()
    for rel in sorted(_bookkeeping_tests()):
        b, n = TR.module_defs(at_base(rel)), TR.module_defs(now_text(rel))
        assert set(b) <= set(n), (rel, sorted(set(b) - set(n)))
        actual |= {f"{rel}::{k}" for k in set(n) if b.get(k) != n[k]}
    declared = set(FL.SEMANTIC_TESTS_T3)
    assert actual == declared, {"undeclared": sorted(actual - declared), "declared_but_unchanged": sorted(declared - actual)}
    assert all(len(v) > 60 and "AUTH COORD_" in v and ("Train 3" in v or "T3-" in v) for v in FL.SEMANTIC_TESTS_T3.values())


# ============================================================================================================ F12T3
def test_F12T3_the_ledger_changes_only_the_t3_block_its_two_helpers_the_moved_i1_pins_and_the_rehashed_entries():
    main_fl, fl = at_base("tests/freeze_ledger.py"), now_text("tests/freeze_ledger.py")
    led = lambda t: t[t.index("\nLEDGER = {\n") + 1:t.index("}\n", t.index("\nLEDGER = {\n")) + 2]  # noqa: E731
    main_ledger, ledger = ast.literal_eval(led(main_fl)[len("LEDGER = "):]), ast.literal_eval(led(fl)[len("LEDGER = "):])
    want = {k for k in main_ledger if k in FL.EDITED_T3}
    assert want == {CI, "tests/test_strategy_validation_62.py"}, sorted(want)
    bad = sorted((rel, FL.sha(now_text(rel))) for rel in want if ledger.get(rel) != FL.sha(now_text(rel)))
    assert not bad, "re-hash these LEDGER entries:\n" + "\n".join(f'    "{r}": "{h}",' for r, h in bad)
    assert set(ledger) == set(main_ledger) and {k for k in main_ledger if main_ledger[k] != ledger[k]} == want
    for a in ("\nLEDGER = {\n", "\nBASE_T2 = ", "\nBASE_T3 = ", "\n\n\ndef pre_t3(", "\n\n\ndef undo_t3(", "\n\ndef unchanged("):
        assert fl.count(a) == 1, a
    region = ast.parse(fl[fl.index("BASE_T3 = "):fl.index("\nLEDGER = {\n") + 1]).body
    names = [ast.unparse(t) for n in region for t in n.targets]
    assert [x for x in names if not x.startswith("_")] == REGION_NAMES_T3, names
    assert all(x.startswith("_T3_") for x in names if x.startswith("_")), names                     # only reason strings may join the block
    snippet = main_fl[main_fl.index("SYNTHETIC_ALLOWLIST_SHA256_I1 = "):main_fl.index("\n}\n", main_fl.index("REVIEWED_BLOBS_I1 = ")) + 3]
    base_ns = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(snippet).body}               # the I1 pins at BASE_T3
    rebuilt = fl.replace(fl[fl.index("BASE_T3 = "):fl.index("\nLEDGER = {\n")], "", 1)
    rebuilt = rebuilt.replace(rebuilt[rebuilt.index("\n\n\ndef pre_t3("):rebuilt.index("\n\n\ndef unchanged(")], "", 1)
    rebuilt = rebuilt.replace(led(rebuilt), led(main_fl), 1).replace(" + NEW_T1 + NEW_T2 + NEW_T3 plus this ledger.", " + NEW_T1 + NEW_T2 plus this ledger.", 1)
    rebuilt = rebuilt.replace(f"'{FL.SYNTHETIC_ALLOWLIST_SHA256_I1}'", f"'{base_ns['SYNTHETIC_ALLOWLIST_SHA256_I1']}'", 1)
    for rel in HDR_D5_BLOBS:
        rebuilt = rebuilt.replace(f"'{rel}': '{FL.REVIEWED_BLOBS_I1[rel]}'", f"'{rel}': '{base_ns['REVIEWED_BLOBS_I1'][rel]}'", 1)
    assert rebuilt == main_fl                                                                   # the docstring's set list, the block, two helpers, the I1 pins, the ledger
    assert FL.ledger_at(FL.BASE_T3) == main_ledger
    for rel in FL.LEDGER:
        assert FL.view(rel, FL.now_text(rel)) == FL.base_text(rel), rel                          # every registered file still reads as main (BASE_68)


# ============================================================================================================ X01T3
def _calls(tree):
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call)]


def package_files():
    return sorted(p for p in (ROOT / "history_store").rglob("*.py") if "__pycache__" not in p.parts)


def test_X01T3_isolation_recursive_over_the_whole_package_and_the_one_namer_outside_it():
    files = package_files()
    rels = {p.relative_to(ROOT).as_posix() for p in files}
    assert NEW_MODULES_T3 <= rels and len(rels) == 17, sorted(rels)
    assert sorted(TC.package_imports()) == TC.MODULES and len(TC.MODULES) == 17
    for p in files:
        name = p.relative_to(ROOT).as_posix()
        text = p.read_text(encoding="utf-8")
        tree = ast.parse(text)
        mods = TC.imported(tree)
        assert mods <= T4B.ALLOWED_HDR4A | {"os"} | {m for m in mods if m.startswith("history_store.")}, (name, sorted(mods))
        assert not TC.refused(mods), (name, TC.refused(mods))
        assert not [g for g in T4B.GUARDED if g in text], (name, [g for g in T4B.GUARDED if g in text])
        assert {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "os"} <= {"replace", "fsync"}, name
        assert "environ" not in text and not any(isinstance(n, ast.ImportFrom) and n.module == "os" for n in ast.walk(tree)), name
        assert "datetime.now" not in text and "time" not in {m.split(".")[0] for m in mods} and "sys" not in mods, name
        assert '__name__ == "__main__"' not in text and "argparse" not in text, name                                       # C01
        assert not [c for c in _calls(tree) if isinstance(c.func, ast.Name) and c.func.id in ("exec", "eval", "compile", "__import__")], name   # C02
        assert not [c for c in _calls(tree) if isinstance(c.func, ast.Attribute) and c.func.attr == "run" and isinstance(c.func.value, ast.Name)
                    and c.func.value.id in ("plan", "PL")], name                                                            # C03
        assert not [c for c in _calls(tree) if getattr(c.func, "id", getattr(c.func, "attr", "")) in ("Admission", "AdmittedDataset", "AdmittedView",
                                                                                                         "ContractDouble")], name   # C07
        assert not {m for m in mods if m.split(".")[0] in ("backtest", "rotation", "ppe")}, name                           # C09
        assert not [c for c in _calls(tree) if isinstance(c.func, ast.Attribute) and c.func.attr == "submit"], name
        assert not [k for c in _calls(tree) for k in c.keywords if k.arg == "allow_write"], name
        assert not [c for c in _calls(tree) if getattr(c.func, "id", getattr(c.func, "attr", "")) == "read_guard"
                    and any(k.arg is None for k in c.keywords)], name
        assert not re.search(r"^\s*(import subprocess|from subprocess)", text, re.M), name
        if name in NEW_MODULES_HDR4C:
            assert {m.split(".")[0] for m in mods} <= T4B.ALLOWED_HDR4A | {"os"}, (name, sorted(mods))
    users = []
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith(("history_store/", "tests/", ".venv/", "scratchpad/", ".claude/")) or "/site-packages/" in rel:
            continue
        if "history_store" in p.read_text(encoding="utf-8", errors="replace"):
            users.append(rel)
    assert sorted(users) == NAMERS_T3
    bridge = ast.parse((ROOT / "research_gate" / "bridge.py").read_text(encoding="utf-8"))
    top = {a.name for n in bridge.body if isinstance(n, ast.Import) for a in n.names} | {n.module or "" for n in bridge.body if isinstance(n, ast.ImportFrom)}
    assert not {m for m in top if m.split(".")[0] == "history_store"}
    assert subprocess.run(["git", "diff", "--quiet", FL.BASE_T3, "--", "history_store/validate.py", "history_store/factors.py"], cwd=ROOT).returncode == 0
