"""
B5 (the watchlist card overlap fix; AUTH COORD_699, continued by COORD_709): the freeze pins of stage B5 (B5_TASK.md AC-4, AC-5). BASE_B5 is V1 main
5086802f; HDR-1 EC-1 is the stage directly below (design 7a: tests/test_ec1_freeze.py reads B5's files at BASE_B5).
  F01B5  the change set since BASE_B5 is exactly NEW_B5 + EDITED_B5 (untracked files included), nothing is deleted; the one production file is
         frontend/command_center.css, the one .github file is the CI manifest; SEMANTIC_B5 and INSTRUMENTATION_B5 are empty, and NEW_LEDGER_B5 is
         exactly that CSS file (registered in LEDGER as every earlier stage registered its changed frontend files; B5-REG-C, AUTH COORD_710)
  F02B5  CSS only (AC-4): the CSS change is one inserted block of 8 lines, hiding or clipping no text; command_center.js, style.css and index.html are unchanged
  F07B5  P-4(B5): the CI manifest gains exactly the two new files in core between test_automation_37.py and test_backtest_32.py; the live count holds
  F08B5  every in-place edit of an older test is undone exactly; every changed older test definition is declared with its reason
  F12B5  the ledger changes only the B5 block, its two helpers, the docstring's set list, the re-hashed entries and the one new entry (NEW_LEDGER_B5)
"""
import ast
import difflib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import freeze_ledger as FL  # noqa: E402
import test_i1_freeze as TI  # noqa: E402
import test_recovery_freeze as TR  # noqa: E402

SCRATCH = ("scratchpad/", "runtime/", "data/market_intel", "logs/", "browser_tests/artifacts/")
CSS = "frontend/command_center.css"
CI = ".github/ci/pytest_groups.json"
CSS_FIRST = "/* B5: a narrow watchlist card gives its Check / Analyze buttons their own row, so the text columns never run under them */"
HIDING = re.compile(r"overflow\s*:\s*(hidden|clip)|clip-path|\bclip\s*:|text-overflow|visibility\s*:\s*hidden|display\s*:\s*none|max-height|-webkit-line-clamp")


def _git(*a):
    return TR._git(*a)                                                                         # the same call as EC-1's freeze test: git, cwd ROOT, capture_output, text, check=True


def at_base(rel):
    return TR.at(FL.BASE_B5, rel)


T1_MOVED = tuple(sorted(FL.EDITED_T1 - {"tests/test_b5_freeze.py"}))   # Train 1 (design 7a): its edited files, read at BASE_T1


def at_t1(rel):
    return TR.at(FL.BASE_T1, rel)


T2_MOVED = tuple(sorted(FL.EDITED_T2 - {"tests/test_b5_freeze.py"}))   # Train 2 (design 7a): its edited files, read at BASE_T2
T3_MOVED = tuple(sorted(FL.EDITED_T3 - {"tests/test_b5_freeze.py"}))   # Train 3 (design 7a): its edited files, read at BASE_T3


def now_text(rel):
    if rel in T1_MOVED:
        return at_t1(rel)
    if rel in T2_MOVED:
        return TR.at(FL.BASE_T2, rel)
    if rel in T3_MOVED:
        return TR.at(FL.BASE_T3, rel)
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def changed_files():
    # Train 1 (design 7a): B5's side is the fixed diff from BASE_B5 to BASE_T1; the working tree's change set belongs to tests/test_t1_freeze.py
    return set(_git("diff", "--name-only", FL.BASE_B5, FL.BASE_T1).split())


# ============================================================================================================ F01B5
def test_F01B5_the_change_set_is_exactly_the_declared_files_with_no_deletion():
    assert FL.BASE_B5 == "5086802fb54a554c076f17d6d02d4c9e18a75fae" and _git("cat-file", "-e", f"{FL.BASE_B5}^{{commit}}") == ""
    changed = changed_files()
    assert changed == FL.NEW_B5 | FL.EDITED_B5, {"unexpected": sorted(changed - FL.NEW_B5 - FL.EDITED_B5), "missing": sorted((FL.NEW_B5 | FL.EDITED_B5) - changed)}
    in_base = set(_git("ls-tree", "-r", "--name-only", FL.BASE_B5).split())
    assert {p for p in changed if p not in in_base} == FL.NEW_B5 == {"tests/test_b5_freeze.py", "tests/test_b5_watchlist_card.py"}
    assert {p for p in changed if p in in_base} == FL.EDITED_B5 and not FL.NEW_B5 & FL.EDITED_B5
    assert not _git("diff", "--name-only", "--diff-filter=D", FL.BASE_B5).split()
    assert {p for p in FL.EDITED_B5 if not p.startswith(("tests/", ".github/"))} == {CSS}                      # AC-4: the only production change
    assert {p for p in FL.EDITED_B5 if p.startswith(".github/")} == {CI}                                       # P-4(B5): no workflow, no other .github file
    assert not {p for p in FL.NEW_B5 | FL.EDITED_B5 if p.startswith("browser_tests/")}
    assert FL.SEMANTIC_B5 == {} and FL.INSTRUMENTATION_B5 == {} and FL.NEW_LEDGER_B5 == {CSS}                    # B5-REG-C: the CSS is registered, nothing else


# ============================================================================================================ F02B5
def test_F02B5_the_css_change_is_one_inserted_block_that_hides_no_text_and_no_other_frontend_file_changed():
    base, now = at_base(CSS).split("\n"), now_text(CSS).split("\n")
    ops = [(tag, i1, i2, j1, j2) for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base, now, autojunk=False).get_opcodes() if tag != "equal"]
    assert ops == [("insert", 424, 424, 424, 432)], ops                                        # 8 lines inserted after line 424; no base line changes
    added = now[424:432]
    assert added[0] == CSS_FIRST and added[1] == ".cc-wcard { container-type: inline-size; }" and added[2].startswith("@container (max-width: ") and added[-1] == "}"
    assert not [l for l in added if HIDING.search(l)], added                                    # AC-4: no clipping or hiding meets AC-2
    for rel in ("frontend/command_center.js", "frontend/style.css", "frontend/index.html"):
        assert now_text(rel) == at_base(rel), rel


# ============================================================================================================ F07B5
def test_F07B5_the_ci_manifest_gains_exactly_the_two_new_files_in_core_and_the_live_count_holds():
    doc, base_doc = json.loads(now_text(CI)), json.loads(at_base(CI))
    groups, base_groups = doc["groups"], base_doc["groups"]
    assert doc["_doc"] == base_doc["_doc"] and set(groups) == set(base_groups)
    assert {g: v for g, v in groups.items() if g != "core"} == {g: v for g, v in base_groups.items() if g != "core"}
    i = base_groups["core"]["files"].index("test_automation_37.py") + 1
    assert base_groups["core"]["files"][i] == "test_backtest_32.py"
    assert groups["core"] == {**base_groups["core"], "files": base_groups["core"]["files"][:i] + ["test_b5_freeze.py", "test_b5_watchlist_card.py"] + base_groups["core"]["files"][i:]}
    assert FL.ledger_at(FL.BASE_T1)[CI] == FL.sha(now_text(CI))   # Train 1 (design 7a): B5's hash against its text, both at BASE_T1
    h = TI._ci_helper()
    total = sum(len(v["files"]) for v in h.load().values())
    assert h.problems(h.load()) == [] and total == sum(len(v["files"]) for v in base_groups.values()) + 2 + len({p for p in FL.NEW_T1 | FL.NEW_T2 | FL.NEW_T3 if p.startswith("tests/test_")}) == len(h.discovered())


# ============================================================================================================ F08B5
def _edited_tests():
    return {p for p in FL.EDITED_B5 if p.startswith("tests/") and p.endswith(".py")} - {"tests/freeze_ledger.py"}


def test_F08B5_every_in_place_edit_of_an_older_test_is_undone_exactly():
    assert set(FL.UNDO_B5) == _edited_tests(), sorted(set(FL.UNDO_B5) ^ _edited_tests())
    for rel in sorted(FL.UNDO_B5):
        now, base = now_text(rel), at_base(rel)
        assert FL.UNDO_B5[rel], rel
        for old, new in FL.UNDO_B5[rel]:
            assert now.count(new) == 1 and base.count(old) >= 1 and old != new, (rel, new[:120])
        assert FL.undo_b5(rel, now) == base, rel                                                # the edited text with the undo applied is the test at BASE_B5
        assert TR.unnamed(FL.undo_b5(rel, now)) == TR.unnamed(base), rel
    FL.UNDO_B5.setdefault("tests/_probe_b5.py", [("y = 2\n", "y = 3\n")])
    try:
        assert FL.undo_b5("tests/_probe_b5.py", "x = 1\ny = 3\n") == "x = 1\ny = 2\n" and FL.undo_b5("tests/other.py", "z\r\n") == "z\n"
    finally:
        FL.UNDO_B5.pop("tests/_probe_b5.py")
    assert FL.pre_b5(CSS, "x") == "x" and FL.pre_b5("config.py", "x") == "x"                     # SEMANTIC_B5 is empty: every file passes through


def test_F08B5D_every_changed_older_test_definition_is_declared():
    actual = set()
    for rel in sorted(_edited_tests()):
        b, n = TR.module_defs(at_base(rel)), TR.module_defs(now_text(rel))
        assert set(b) <= set(n), (rel, sorted(set(b) - set(n)))
        actual |= {f"{rel}::{k}" for k in set(n) if b.get(k) != n[k]}
    declared = set(FL.SEMANTIC_TESTS_B5)
    assert actual == declared, {"undeclared": sorted(actual - declared), "declared_but_unchanged": sorted(declared - actual)}
    assert all(len(v) > 60 and "AUTH COORD_709" in v for v in FL.SEMANTIC_TESTS_B5.values())


# ============================================================================================================ F12B5
def test_F12B5_the_ledger_changes_only_the_b5_block_its_two_helpers_and_the_rehashed_entries():
    main_fl, fl = at_base("tests/freeze_ledger.py"), now_text("tests/freeze_ledger.py")
    led = lambda t: t[t.index("\nLEDGER = {\n") + 1:t.index("}\n", t.index("\nLEDGER = {\n")) + 2]  # noqa: E731
    main_ledger, ledger = ast.literal_eval(led(main_fl)[len("LEDGER = "):]), ast.literal_eval(led(fl)[len("LEDGER = "):])
    want = {k for k in main_ledger if k in FL.EDITED_B5}
    assert CI in want and CSS not in main_ledger
    bad = sorted((rel, FL.sha(now_text(rel))) for rel in want if ledger.get(rel) != FL.sha(now_text(rel)))
    assert not bad, "re-hash these LEDGER entries:\n" + "\n".join(f'    "{r}": "{h}",' for r, h in bad)
    assert FL.NEW_LEDGER_B5 == {CSS} and ledger[CSS] == FL.sha(now_text(CSS))                    # B5-REG-C: the one new registration, at the fixed CSS's hash
    assert set(ledger) == set(main_ledger) | FL.NEW_LEDGER_B5 and {k for k in main_ledger if main_ledger[k] != ledger[k]} == want
    for a in ("\nLEDGER = {\n", "\nBASE_EC1 = ", "\nBASE_B5 = ", "\n\n\ndef pre_b5(", "\n\n\ndef undo_b5(", "\n\ndef unchanged("):
        assert fl.count(a) == 1, a
    region = ast.parse(fl[fl.index("BASE_B5 = "):fl.index("\nLEDGER = {\n") + 1]).body
    assert [ast.unparse(t) for n in region for t in n.targets] == ["BASE_B5", "NEW_B5", "EDITED_B5", "SEMANTIC_B5", "INSTRUMENTATION_B5", "NEW_LEDGER_B5", "UNDO_B5",
                                                                    "_B5_UNION", "SEMANTIC_TESTS_B5"]
    rebuilt = fl.replace(fl[fl.index("BASE_B5 = "):fl.index("\nLEDGER = {\n")], "", 1)
    rebuilt = rebuilt.replace(rebuilt[rebuilt.index("\n\n\ndef pre_b5("):rebuilt.index("\n\n\ndef unchanged(")], "", 1)
    rebuilt = rebuilt.replace(led(rebuilt), led(main_fl), 1).replace(" + NEW_AO + NEW_EC1 + NEW_B5 plus this ledger.", " + NEW_AO + NEW_EC1 plus this ledger.", 1)
    assert rebuilt == main_fl                                                                   # the docstring's set list, the block, two helpers, the ledger
    assert FL.ledger_at(FL.BASE_B5) == main_ledger
