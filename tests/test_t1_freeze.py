"""
Train 1 (Market Scanner V1 + Dynamic Watchlist; AUTH COORD_745, the one shared freeze registration of Train 1, AC-5): the freeze pins of Train 1.
BASE_T1 is main 94959f68 (B5 merged); B5 is the stage directly below (design 7a: tests/test_b5_freeze.py reads Train 1's files at BASE_T1).
  F01T1  the change set since BASE_T1 is exactly NEW_T1 + EDITED_T1 (untracked files included), nothing is deleted; the production edits are
         api/server.py, frontend/index.html and frontend/product_ui.js, the one .github file is the CI manifest; SEMANTIC_T1, INSTRUMENTATION_T1
         and NEW_LEDGER_T1 are empty
  F02T1  the production edits are exactly the declared lines: two added route lines in api/server.py, four added page lines in index.html, and the
         two T1-C7 lines of product_ui.js (moreTabs, moreHtml); the MORE constant and every other line are unchanged
  F07T1  P-4(T1) (amended, AUTH COORD_745): the CI manifest gains exactly the seven Train 1 test files in core after test_strategy_31.py; the live count holds
  F08T1  every in-place edit of an older test file is undone exactly; every changed older test definition is declared with its reason
  F12T1  the ledger changes only the Train 1 block, its two helpers, the docstring's set list and the re-hashed entries
"""
import ast
import difflib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import freeze_ledger as FL  # noqa: E402
import test_i1_freeze as TI  # noqa: E402
import test_recovery_freeze as TR  # noqa: E402

SCRATCH = ("scratchpad/", "runtime/", "data/market_intel", "logs/", "browser_tests/artifacts/")
CI = ".github/ci/pytest_groups.json"
PROD_T1 = {"api/server.py", "frontend/index.html", "frontend/product_ui.js"}
NEW_PROD_T1 = {"api/routes/scanner_feed.py", "frontend/scanner_view.css", "frontend/scanner_view.js", "scanner_feed/__init__.py", "scanner_feed/feed.py",
               "scanner_feed/watchlist_dynamic.py"}
FORBIDDEN_T1 = ("browser_tests/", "execution/", "safety/", "paper/", "database/", "autorun/", "setups/", "proposals/", "config.py", "requirements")
T1_TESTS = ["test_t1_api_scanner_feed.py", "test_t1_freeze.py", "test_t1_scanner_feed.py", "test_t1_scanner_nav.py", "test_t1_scanner_view.py",
            "test_t1_scanner_view_static.py", "test_t1_watchlist_dynamic.py"]
PAGE_LINES = ['<link rel="stylesheet" href="scanner_view.css" />', '  <button class="tab-btn" data-tab="scanner">Scanner</button>',
              '  <section id="tab-scanner" class="tab-panel"></section>', '<script src="scanner_view.js"></script>']
MORE_TABS_ADD = '.concat(["scanner"])'
MORE_HTML_ADD = '(g.id === "research" ? `<button type="button" data-pui-more="tab:scanner">Market Scanner</button>` : "") + '


def _git(*a):
    return TR._git(*a)                                                                         # git, cwd ROOT, capture_output, text, check=True


def at_base(rel):
    return TR.at(FL.BASE_T1, rel)


T2_MOVED = tuple(sorted(FL.EDITED_T2 - {"tests/test_t1_freeze.py"}))   # Train 2 (design 7a): its edited files, read at BASE_T2
T3_MOVED = tuple(sorted(FL.EDITED_T3 - {"tests/test_t1_freeze.py"}))   # Train 3 (design 7a): its edited files, read at BASE_T3


def now_text(rel):
    if rel in T2_MOVED:
        return TR.at(FL.BASE_T2, rel)
    if rel in T3_MOVED:
        return TR.at(FL.BASE_T3, rel)
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def changed_files():
    # Train 2 (design 7a): Train 1's side is the fixed diff from BASE_T1 to BASE_T2; the working tree's change set belongs to tests/test_t2_freeze.py
    return set(_git("diff", "--name-only", FL.BASE_T1, FL.BASE_T2).split())


def line_ops(rel):
    base, now = at_base(rel).split("\n"), now_text(rel).split("\n")
    return base, now, [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base, now, autojunk=False).get_opcodes() if t != "equal"]


# ============================================================================================================ F01T1
def test_F01T1_the_change_set_is_exactly_the_declared_files_with_no_deletion():
    assert FL.BASE_T1 == "94959f681a44e465c7a4175fb42419504a26928f" and _git("cat-file", "-e", f"{FL.BASE_T1}^{{commit}}") == ""
    assert _git("merge-base", "--is-ancestor", FL.BASE_B5, FL.BASE_T1) == ""                        # B5 is the stage directly below
    changed = changed_files()
    assert changed == FL.NEW_T1 | FL.EDITED_T1, {"unexpected": sorted(changed - FL.NEW_T1 - FL.EDITED_T1), "missing": sorted((FL.NEW_T1 | FL.EDITED_T1) - changed)}
    in_base = set(_git("ls-tree", "-r", "--name-only", FL.BASE_T1).split())
    assert {p for p in changed if p not in in_base} == FL.NEW_T1 and {p for p in changed if p in in_base} == FL.EDITED_T1 and not FL.NEW_T1 & FL.EDITED_T1
    assert not _git("diff", "--name-only", "--diff-filter=D", FL.BASE_T1).split()
    assert {p for p in FL.EDITED_T1 if not p.startswith(("tests/", ".github/")) and p != "browser_tests/flows.py"} == PROD_T1   # the three production edits; flows.py: T1-CIFIX (AUTH COORD_768), pinned by F02T1
    assert {p for p in FL.NEW_T1 if not p.startswith("tests/")} == NEW_PROD_T1                           # the GET-only feed and its view
    assert {p for p in FL.NEW_T1 | FL.EDITED_T1 if p.startswith(".github/")} == {CI}                       # P-4(T1): no workflow, no other .github file
    assert not {p for p in FL.NEW_T1 | FL.EDITED_T1 if p.startswith(FORBIDDEN_T1) and p != "browser_tests/flows.py"}   # T1-CIFIX (AUTH COORD_768): that one path only, pinned by F02T1
    assert FL.SEMANTIC_T1 == {} and FL.INSTRUMENTATION_T1 == {} and FL.NEW_LEDGER_T1 == set()


# ============================================================================================================ F02T1
def test_F02T1_the_production_edits_are_exactly_the_declared_lines():
    base, now, ops = line_ops("api/server.py")
    assert ops == [("insert", 45, 45, 45, 46), ("insert", 212, 212, 213, 214)], ops                    # two added lines, no base line changes
    assert now[45].startswith("from api.routes import scanner_feed  # Train 1: ") and now[213].startswith("app.include_router(scanner_feed.router)  # Train 1: ")
    base, now, ops = line_ops("frontend/index.html")
    assert ops == [("insert", 20, 20, 20, 21), ("insert", 60, 60, 61, 62), ("insert", 241, 241, 243, 244), ("insert", 277, 277, 280, 281)], ops
    assert [now[20], now[61], now[243], now[280]] == PAGE_LINES                                         # the stylesheet, the tab button, the panel, the script
    base, now, ops = line_ops("frontend/product_ui.js")
    assert ops == [("replace", 446, 447, 446, 447), ("replace", 957, 958, 957, 958)], ops              # T1-C7: one line in moreTabs, one in moreHtml
    assert now[446].lstrip().startswith("function moreTabs() {") and now[446].count(MORE_TABS_ADD) == 1 and now[446].replace(MORE_TABS_ADD, "", 1) == base[446]
    assert now[957].count(MORE_HTML_ADD) == 1 and now[957].replace(MORE_HTML_ADD, "", 1) == base[957]   # a static button, no value interpolated
    base, now, ops = line_ops("browser_tests/flows.py")                                                   # T1-CIFIX (AUTH COORD_768): product_flow's two harness checks, whole lines
    assert ops == [("replace", 3339, 3341, 3339, 3341), ("replace", 3379, 3382, 3379, 3382)], ops
    edits = [(3339, "the thirteen legacy tabs", "the fourteen legacy tabs"), (3340, "[PF_NAV, 13, False, 0]", "[PF_NAV, 14, False, 0]"),
             (3379, "its four items only (Strategy Lab, Backtests, Research History, Research Setups)",
              "its five items only (Strategy Lab, Backtests, Research History, Research Setups, Market Scanner)"),
             (3380, '"tab:history", "tab:setups"]', '"tab:history", "tab:setups", "tab:scanner"]'), (3381, ") == 4 and ", ") == 5 and "), (3381, ") == 4, ", ") == 5, ")]
    expected = list(base)
    for i, old, new in edits:
        assert expected[i].count(old) == 1, (i, old)
        expected[i] = expected[i].replace(old, new)
    assert now == expected                                                                                # every other line of flows.py is main's, byte for byte; both checks stay exact equality


# ============================================================================================================ F07T1
def test_F07T1_the_ci_manifest_gains_exactly_the_seven_train_1_files_in_core_and_the_live_count_holds():
    doc, base_doc = json.loads(now_text(CI)), json.loads(at_base(CI))
    groups, base_groups = doc["groups"], base_doc["groups"]
    assert doc["_doc"] == base_doc["_doc"] and set(groups) == set(base_groups)
    assert {g: v for g, v in groups.items() if g != "core"} == {g: v for g, v in base_groups.items() if g != "core"}
    i = base_groups["core"]["files"].index("test_strategy_31.py") + 1
    assert base_groups["core"]["files"][i] == "test_trader_view_55.py"
    assert groups["core"] == {**base_groups["core"], "files": base_groups["core"]["files"][:i] + T1_TESTS + base_groups["core"]["files"][i:]}
    assert T1_TESTS == sorted(T1_TESTS) == sorted(p.split("/")[-1] for p in FL.NEW_T1 if p.startswith("tests/test_"))
    assert FL.ledger_at(FL.BASE_T2)[CI] == FL.sha(now_text(CI))   # Train 2 (design 7a): Train 1's hash against its text, both at BASE_T2
    h = TI._ci_helper()
    total = sum(len(v["files"]) for v in h.load().values())
    assert h.problems(h.load()) == [] and total == sum(len(v["files"]) for v in base_groups.values()) + 7 + len({p for p in FL.NEW_T2 | FL.NEW_T3 if p.startswith("tests/test_")}) == len(h.discovered())


# ============================================================================================================ F08T1
def _edited_tests():
    return {p for p in FL.EDITED_T1 if p.startswith("tests/") and p.endswith((".py", ".cjs"))} - {"tests/freeze_ledger.py"}


def test_F08T1_every_in_place_edit_of_an_older_test_is_undone_exactly():
    assert set(FL.UNDO_T1) == _edited_tests(), sorted(set(FL.UNDO_T1) ^ _edited_tests())
    for rel in sorted(FL.UNDO_T1):
        now, base = now_text(rel), at_base(rel)
        assert FL.UNDO_T1[rel], rel
        for old, new in FL.UNDO_T1[rel]:
            assert now.count(new) == 1 and base.count(old) >= 1 and old != new, (rel, new[:120])
        assert FL.undo_t1(rel, now) == base, rel                                                # the edited text with the undo applied is the file at BASE_T1
        if rel.endswith(".py"):
            assert TR.unnamed(FL.undo_t1(rel, now)) == TR.unnamed(base), rel
    FL.UNDO_T1.setdefault("tests/_probe_t1.py", [("y = 2\n", "y = 3\n")])
    try:
        assert FL.undo_t1("tests/_probe_t1.py", "x = 1\ny = 3\n") == "x = 1\ny = 2\n" and FL.undo_t1("tests/other.py", "z\r\n") == "z\n"
    finally:
        FL.UNDO_T1.pop("tests/_probe_t1.py")
    assert FL.pre_t1("api/server.py", "x") == "x" and FL.pre_t1("config.py", "x") == "x"         # SEMANTIC_T1 is empty: every file passes through


def test_F08T1D_every_changed_older_test_definition_is_declared():
    actual = set()
    for rel in sorted(p for p in _edited_tests() if p.endswith(".py")):
        b, n = TR.module_defs(at_base(rel)), TR.module_defs(now_text(rel))
        assert set(b) <= set(n), (rel, sorted(set(b) - set(n)))
        actual |= {f"{rel}::{k}" for k in set(n) if b.get(k) != n[k]}
    declared = set(FL.SEMANTIC_TESTS_T1)
    assert actual == declared, {"undeclared": sorted(actual - declared), "declared_but_unchanged": sorted(declared - actual)}
    assert all(len(v) > 60 and "AUTH COORD_745" in v for v in FL.SEMANTIC_TESTS_T1.values())


# ============================================================================================================ F12T1
def test_F12T1_the_ledger_changes_only_the_t1_block_its_two_helpers_and_the_rehashed_entries():
    main_fl, fl = at_base("tests/freeze_ledger.py"), now_text("tests/freeze_ledger.py")
    led = lambda t: t[t.index("\nLEDGER = {\n") + 1:t.index("}\n", t.index("\nLEDGER = {\n")) + 2]  # noqa: E731
    main_ledger, ledger = ast.literal_eval(led(main_fl)[len("LEDGER = "):]), ast.literal_eval(led(fl)[len("LEDGER = "):])
    want = {k for k in main_ledger if k in FL.EDITED_T1}
    assert want == PROD_T1 | {CI, "browser_tests/flows.py", "tests/frontend/product_flow.test.cjs", "tests/frontend/product_ui.test.cjs", "tests/test_strategy_validation_62.py"}, sorted(want)
    bad = sorted((rel, FL.sha(now_text(rel))) for rel in want if ledger.get(rel) != FL.sha(now_text(rel)))
    assert not bad, "re-hash these LEDGER entries:\n" + "\n".join(f'    "{r}": "{h}",' for r, h in bad)
    assert set(ledger) == set(main_ledger) and {k for k in main_ledger if main_ledger[k] != ledger[k]} == want
    for a in ("\nLEDGER = {\n", "\nBASE_B5 = ", "\nBASE_T1 = ", "\n\n\ndef pre_t1(", "\n\n\ndef undo_t1(", "\n\ndef unchanged("):
        assert fl.count(a) == 1, a
    region = ast.parse(fl[fl.index("BASE_T1 = "):fl.index("\nLEDGER = {\n") + 1]).body
    assert [ast.unparse(t) for n in region for t in n.targets] == ["BASE_T1", "NEW_T1", "EDITED_T1", "SEMANTIC_T1", "INSTRUMENTATION_T1", "NEW_LEDGER_T1",
                                                                    "UNDO_T1", "_T1_UNION", "_T1_7A", "SEMANTIC_TESTS_T1"]
    rebuilt = fl.replace(fl[fl.index("BASE_T1 = "):fl.index("\nLEDGER = {\n")], "", 1)
    rebuilt = rebuilt.replace(rebuilt[rebuilt.index("\n\n\ndef pre_t1("):rebuilt.index("\n\n\ndef unchanged(")], "", 1)
    rebuilt = rebuilt.replace(led(rebuilt), led(main_fl), 1).replace(" + NEW_AO + NEW_EC1 + NEW_B5 + NEW_T1 plus this ledger.", " + NEW_AO + NEW_EC1 + NEW_B5 plus this ledger.", 1)
    assert rebuilt == main_fl                                                                   # the docstring's set list, the block, two helpers, the ledger
    assert FL.ledger_at(FL.BASE_T1) == main_ledger
    for rel in FL.LEDGER:
        assert FL.view(rel, FL.now_text(rel)) == FL.base_text(rel), rel                          # every registered file still reads as main (BASE_68)
