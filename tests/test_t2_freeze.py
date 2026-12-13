"""
Train 2 (Market Scanner V2 + Data Quality; AUTH COORD_785, COORD_789, COORD_793: the one shared freeze registration of Train 2, AC-5): the freeze pins of Train 2.
BASE_T2 is main 25a0d22f (Train 1 merged); Train 1 is the stage directly below (design 7a: the older freeze tests read Train 2's files at BASE_T2).
  F01T2  the change set since BASE_T2 is exactly NEW_T2 + EDITED_T2 (untracked files included), nothing is deleted; the production edits are the three
         shell files (api/server.py, frontend/index.html, frontend/product_ui.js) and Train 1's five scanner files; the one .github file is the CI
         manifest; SEMANTIC_T2, INSTRUMENTATION_T2 and NEW_LEDGER_T2 are empty
  F02T2  the shell edits are exactly the declared lines: the four added lines of api/server.py (D-BE-11 as amended by T2_AMEND2_NOTE point 1, no
         include_router for data_quality), the four added page lines of index.html (D-UI-1) and the two Data Quality lines of product_ui.js (D-T2-6);
         the two node tests change only their declared count and Research-entry lines; browser_tests/flows.py changes only the five literal lines of
         F-2 (T2_AMEND3_NOTE, AUTH COORD_794), every other line is BASE_T2's
  F03T2  DQ_DIR is registered as built, a known limitation (T2_AMEND2_NOTE point 2): <repo>/data/hdr_quality, not PD-3's storage_root
  F07T2  the CI manifest gains exactly the twelve Train 2 test files in core after test_t1_watchlist_dynamic.py; the live count holds
  F08T2  every in-place edit of an older test file is undone exactly; every changed older test definition is declared with its reason
  F12T2  the ledger changes only the Train 2 block, its two helpers, the docstring's set list and the re-hashed entries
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
PROD_T2 = {"api/server.py", "frontend/index.html", "frontend/product_ui.js"}
T1_PROD_T2 = {"api/routes/scanner_feed.py", "frontend/scanner_view.css", "frontend/scanner_view.js", "scanner_feed/feed.py", "scanner_feed/watchlist_dynamic.py"}
NEW_PROD_T2 = {"api/routes/data_quality.py", "data_quality_feed/__init__.py", "data_quality_feed/feed.py", "frontend/data_quality_view.css",
               "frontend/data_quality_view.js", "scan_automation/__init__.py", "scan_automation/save.py", "scanner_feed/history.py",
               "scripts/install_market_scan_task.ps1"}
LANE_TESTS_T2 = {"tests/frontend/product_flow.test.cjs", "tests/frontend/product_ui.test.cjs", "tests/test_t1_api_scanner_feed.py",
                 "tests/test_t1_scanner_view.py", "tests/test_t1_scanner_view_static.py"}   # the lanes' declared test edits (D-T2-4, D-T2-5, D-T2-6)
FORBIDDEN_T2 = ("browser_tests/", "execution/", "safety/", "paper/", "database/", "autorun/", "setups/", "proposals/", "config.py", "requirements")
T2_TESTS = ["test_t2_api_data_quality.py", "test_t2_dq_feed.py", "test_t2_dq_view.py", "test_t2_dq_view_static.py", "test_t2_freeze.py",
            "test_t2_scan_automation.py", "test_t2_scanner_feed_v2.py", "test_t2_scanner_history.py", "test_t2_scanner_view.py",
            "test_t2_scanner_view_static.py", "test_t2_watchlist_dynamic_v2.py", "test_t2_watchlist_view.py"]
SERVER_LINES = [
    "from api.routes import data_quality  # Train 2: data quality feed (GET only) - HDR quality report facts, observational; no store, no order path",
    "# Train 2: data quality feed (GET only) - data facts of HDR quality reports, nothing persisted. Registered on the",
    "# app itself, so that the path is listed in app.routes; the endpoint and its router stay in api/routes/data_quality.py.",
    'app.add_api_route(data_quality.router.prefix + "/latest", data_quality.get_data_quality, methods=["GET"])',
]
PAGE_LINES_T2 = ['<link rel="stylesheet" href="data_quality_view.css" />', '  <button class="tab-btn" data-tab="dataquality">Data Quality</button>',
                 '  <section id="tab-dataquality" class="tab-panel"></section>', '<script src="data_quality_view.js"></script>']
SCANNER_BUTTON = '<button type="button" data-pui-more="tab:scanner">Market Scanner</button>'
DQ_BUTTON = '<button type="button" data-pui-more="tab:dataquality">Data Quality</button>'
DQ_DIR_LINE = 'DQ_DIR = Path(__file__).resolve().parents[1] / "data" / "hdr_quality"'


def _git(*a):
    return TR._git(*a)                                                                         # git, cwd ROOT, capture_output, text, check=True


def at_base(rel):
    return TR.at(FL.BASE_T2, rel)


T3_MOVED = tuple(sorted(FL.EDITED_T3 - {"tests/test_t2_freeze.py"}))   # Train 3 (design 7a): its edited files, read at BASE_T3


def now_text(rel):
    if rel in T3_MOVED:
        return TR.at(FL.BASE_T3, rel)
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def changed_files():
    # Train 3 (design 7a): Train 2's side is the fixed diff from BASE_T2 to BASE_T3; the working tree's change set belongs to tests/test_t3_freeze.py
    return set(_git("diff", "--name-only", FL.BASE_T2, FL.BASE_T3).split())


def line_ops(rel):
    base, now = at_base(rel).split("\n"), now_text(rel).split("\n")
    return base, now, [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base, now, autojunk=False).get_opcodes() if t != "equal"]


# ============================================================================================================ F01T2
def test_F01T2_the_change_set_is_exactly_the_declared_files_with_no_deletion():
    assert FL.BASE_T2 == "25a0d22f68e99b1ced69513635a5ec02caedbfe8" and _git("cat-file", "-e", f"{FL.BASE_T2}^{{commit}}") == ""
    assert _git("merge-base", "--is-ancestor", FL.BASE_T1, FL.BASE_T2) == ""                        # Train 1 is the stage directly below
    changed = changed_files()
    assert changed == FL.NEW_T2 | FL.EDITED_T2, {"unexpected": sorted(changed - FL.NEW_T2 - FL.EDITED_T2), "missing": sorted((FL.NEW_T2 | FL.EDITED_T2) - changed)}
    in_base = set(_git("ls-tree", "-r", "--name-only", FL.BASE_T2).split())
    assert {p for p in changed if p not in in_base} == FL.NEW_T2 and {p for p in changed if p in in_base} == FL.EDITED_T2 and not FL.NEW_T2 & FL.EDITED_T2
    assert not _git("diff", "--name-only", "--diff-filter=D", FL.BASE_T2).split()
    assert {p for p in FL.EDITED_T2 if not p.startswith(("tests/", ".github/")) and p != "browser_tests/flows.py"} == PROD_T2 | T1_PROD_T2   # the three shell edits and Train 1's scanner files; flows.py: F-2 (AUTH COORD_794), pinned by F02T2
    assert T1_PROD_T2 <= FL.NEW_T1 and LANE_TESTS_T2 <= FL.EDITED_T2                                       # Train 1's own files, edited by the lanes as declared
    assert {p for p in FL.NEW_T2 if not p.startswith("tests/")} == NEW_PROD_T2                             # the new feeds, the automation, the view
    assert {p for p in FL.NEW_T2 | FL.EDITED_T2 if p.startswith(".github/")} == {CI}                       # no workflow, no other .github file
    assert not {p for p in FL.NEW_T2 | FL.EDITED_T2 if p.startswith(FORBIDDEN_T2) and p != "browser_tests/flows.py"}   # F-2 (AUTH COORD_794): that one path only, pinned by F02T2
    assert all(p.startswith("tests/test_") and p.endswith(".py") for p in _bookkeeping_tests())          # bookkeeping only in older test files
    assert FL.SEMANTIC_T2 == {} and FL.INSTRUMENTATION_T2 == {} and FL.NEW_LEDGER_T2 == set()


# ============================================================================================================ F02T2
def test_F02T2_the_shell_edits_are_exactly_the_declared_lines():
    base, now, ops = line_ops("api/server.py")
    assert ops == [("insert", 46, 46, 46, 47), ("insert", 214, 214, 215, 218)], ops                    # four added lines, no base line changes (T2_AMEND2_NOTE point 1)
    assert [now[46], *now[215:218]] == SERVER_LINES
    assert now[45].startswith("from api.routes import scanner_feed  # Train 1: ") and now[214].startswith("app.include_router(scanner_feed.router)  # Train 1: ")
    assert not [line for line in now if "include_router(data_quality" in line]                         # the Data Quality route is not added by include_router
    base, now, ops = line_ops("frontend/index.html")
    assert ops == [("insert", 21, 21, 21, 22), ("insert", 62, 62, 63, 64), ("insert", 244, 244, 246, 247), ("insert", 281, 281, 284, 285)], ops
    assert [now[21], now[63], now[246], now[284]] == PAGE_LINES_T2                                     # the stylesheet, the tab button, the panel, the script
    base, now, ops = line_ops("frontend/product_ui.js")
    assert ops == [("replace", 446, 447, 446, 447), ("replace", 957, 958, 957, 958)], ops              # D-T2-6: one line in moreTabs, one in moreHtml
    assert base[446].count('.concat(["scanner"])') == 1 and now[446] == base[446].replace('.concat(["scanner"])', '.concat(["scanner", "dataquality"])')
    assert base[957].count(SCANNER_BUTTON) == 1 and now[957] == base[957].replace(SCANNER_BUTTON, SCANNER_BUTTON + DQ_BUTTON)   # a static button, no value interpolated
    base, now, ops = line_ops("tests/frontend/product_flow.test.cjs")
    assert ops == [("replace", 52, 53, 52, 53)] and base[52] == "  assert.equal(LEGACY_LABELS.length, 14);" and now[52] == "  assert.equal(LEGACY_LABELS.length, 15);", ops
    base, now, ops = line_ops("tests/frontend/product_ui.test.cjs")
    assert ops == [("replace", 64, 65, 64, 65), ("replace", 80, 81, 80, 81)], ops
    (b_code, b_note), (n_code, n_note) = base[64].split("//", 1), now[64].split("//", 1)
    assert n_note == b_note and n_code.rstrip() == b_code.rstrip().replace("LEGACY_TABS.length, 14);", "LEGACY_TABS.length, 15);") != b_code.rstrip()
    assert now[80] == base[80].replace(SCANNER_BUTTON + "</details>')", SCANNER_BUTTON + DQ_BUTTON + "</details>')", 1).replace(
        ".length === 2);   // T1: Market Scanner is the last Research item, once",
        ".length === 2 && h.split('data-pui-more=\"tab:dataquality\"').length === 2);   // T1 and T2: Market Scanner, then Data Quality, are the last Research items, once each", 1)
    base, now, ops = line_ops("browser_tests/flows.py")                                                   # F-2 (T2_AMEND3_NOTE, AUTH COORD_794): product_flow's two harness checks, whole lines
    assert ops == [("replace", 3339, 3341, 3339, 3341), ("replace", 3379, 3382, 3379, 3382)], ops
    edits = [(3339, "the fourteen legacy tabs", "the fifteen legacy tabs"), (3340, "[PF_NAV, 14, False, 0]", "[PF_NAV, 15, False, 0]"),
             (3379, "its five items only (Strategy Lab, Backtests, Research History, Research Setups, Market Scanner)",
              "its six items only (Strategy Lab, Backtests, Research History, Research Setups, Market Scanner, Data Quality)"),
             (3380, '"tab:history", "tab:setups", "tab:scanner"]', '"tab:history", "tab:setups", "tab:scanner", "tab:dataquality"]'), (3381, ") == 5 and ", ") == 6 and "), (3381, ") == 5, ", ") == 6, ")]
    expected = list(base)
    for i, old, new in edits:
        assert expected[i].count(old) == 1, (i, old)
        expected[i] = expected[i].replace(old, new)
    assert now == expected                                                                                # every other line is BASE_T2's, byte for byte; both checks stay exact equality


# ============================================================================================================ F03T2
def test_F03T2_dq_dir_is_registered_as_built_a_known_limitation():
    lines = now_text("data_quality_feed/feed.py").split("\n")
    assert lines.count(DQ_DIR_LINE) == 1 and sum(line.startswith("DQ_DIR") for line in lines) == 1   # T2_AMEND2_NOTE point 2: a later fix needs its own owner decision


# ============================================================================================================ F07T2
def test_F07T2_the_ci_manifest_gains_exactly_the_twelve_train_2_files_in_core_and_the_live_count_holds():
    doc, base_doc = json.loads(now_text(CI)), json.loads(at_base(CI))
    groups, base_groups = doc["groups"], base_doc["groups"]
    assert doc["_doc"] == base_doc["_doc"] and set(groups) == set(base_groups)
    assert {g: v for g, v in groups.items() if g != "core"} == {g: v for g, v in base_groups.items() if g != "core"}
    i = base_groups["core"]["files"].index("test_t1_watchlist_dynamic.py") + 1
    assert base_groups["core"]["files"][i] == "test_trader_view_55.py"
    assert groups["core"] == {**base_groups["core"], "files": base_groups["core"]["files"][:i] + T2_TESTS + base_groups["core"]["files"][i:]}
    assert T2_TESTS == sorted(T2_TESTS) == sorted(p.split("/")[-1] for p in FL.NEW_T2 if p.startswith("tests/test_"))
    assert FL.ledger_at(FL.BASE_T3)[CI] == FL.sha(now_text(CI))   # Train 3 (design 7a): Train 2's hash against its text, both at BASE_T3
    h = TI._ci_helper()
    total = sum(len(v["files"]) for v in h.load().values())
    assert h.problems(h.load()) == [] and total == sum(len(v["files"]) for v in base_groups.values()) + 12 + len({p for p in FL.NEW_T3 if p.startswith("tests/test_")}) == len(h.discovered())


# ============================================================================================================ F08T2
def _bookkeeping_tests():
    return {p for p in FL.EDITED_T2 if p.startswith("tests/") and p.endswith((".py", ".cjs"))} - {"tests/freeze_ledger.py"} - LANE_TESTS_T2


def test_F08T2_every_in_place_edit_of_an_older_test_is_undone_exactly():
    assert set(FL.UNDO_T2) == _bookkeeping_tests(), sorted(set(FL.UNDO_T2) ^ _bookkeeping_tests())
    for rel in sorted(FL.UNDO_T2):
        now, base = now_text(rel), at_base(rel)
        assert FL.UNDO_T2[rel], rel
        for old, new in FL.UNDO_T2[rel]:
            assert now.count(new) == 1 and base.count(old) >= 1 and old != new, (rel, new[:120])
        assert FL.undo_t2(rel, now) == base, rel                                                # the edited text with the undo applied is the file at BASE_T2
        if rel.endswith(".py"):
            assert TR.unnamed(FL.undo_t2(rel, now)) == TR.unnamed(base), rel
    FL.UNDO_T2.setdefault("tests/_probe_t2.py", [("y = 2\n", "y = 3\n")])
    try:
        assert FL.undo_t2("tests/_probe_t2.py", "x = 1\ny = 3\n") == "x = 1\ny = 2\n" and FL.undo_t2("tests/other.py", "z\r\n") == "z\n"
    finally:
        FL.UNDO_T2.pop("tests/_probe_t2.py")
    assert FL.pre_t2("api/server.py", "x") == "x" and FL.pre_t2("config.py", "x") == "x"         # SEMANTIC_T2 is empty: every file passes through


def test_F08T2D_every_changed_older_test_definition_is_declared():
    actual = set()
    for rel in sorted(p for p in _bookkeeping_tests() if p.endswith(".py")):
        b, n = TR.module_defs(at_base(rel)), TR.module_defs(now_text(rel))
        assert set(b) <= set(n), (rel, sorted(set(b) - set(n)))
        actual |= {f"{rel}::{k}" for k in set(n) if b.get(k) != n[k]}
    declared = set(FL.SEMANTIC_TESTS_T2)
    assert actual == declared, {"undeclared": sorted(actual - declared), "declared_but_unchanged": sorted(declared - actual)}
    assert all(len(v) > 60 and "AUTH COORD_" in v and ("Train 2" in v or "T2-" in v) for v in FL.SEMANTIC_TESTS_T2.values())


# ============================================================================================================ F12T2
def test_F12T2_the_ledger_changes_only_the_t2_block_its_two_helpers_and_the_rehashed_entries():
    main_fl, fl = at_base("tests/freeze_ledger.py"), now_text("tests/freeze_ledger.py")
    led = lambda t: t[t.index("\nLEDGER = {\n") + 1:t.index("}\n", t.index("\nLEDGER = {\n")) + 2]  # noqa: E731
    main_ledger, ledger = ast.literal_eval(led(main_fl)[len("LEDGER = "):]), ast.literal_eval(led(fl)[len("LEDGER = "):])
    want = {k for k in main_ledger if k in FL.EDITED_T2}
    assert want == PROD_T2 | {CI, "tests/frontend/product_flow.test.cjs", "tests/frontend/product_ui.test.cjs", "tests/test_strategy_validation_62.py", "browser_tests/flows.py"}, sorted(want)
    bad = sorted((rel, FL.sha(now_text(rel))) for rel in want if ledger.get(rel) != FL.sha(now_text(rel)))
    assert not bad, "re-hash these LEDGER entries:\n" + "\n".join(f'    "{r}": "{h}",' for r, h in bad)
    assert set(ledger) == set(main_ledger) and {k for k in main_ledger if main_ledger[k] != ledger[k]} == want
    for a in ("\nLEDGER = {\n", "\nBASE_T1 = ", "\nBASE_T2 = ", "\n\n\ndef pre_t2(", "\n\n\ndef undo_t2(", "\n\ndef unchanged("):
        assert fl.count(a) == 1, a
    region = ast.parse(fl[fl.index("BASE_T2 = "):fl.index("\nLEDGER = {\n") + 1]).body
    names = [ast.unparse(t) for n in region for t in n.targets]
    assert [x for x in names if not x.startswith("_")] == ["BASE_T2", "NEW_T2", "EDITED_T2", "SEMANTIC_T2", "INSTRUMENTATION_T2", "NEW_LEDGER_T2",
                                                          "UNDO_T2", "SEMANTIC_TESTS_T2"], names
    assert all(x.startswith("_T2_") for x in names if x.startswith("_")), names                     # only reason strings may join the block
    rebuilt = fl.replace(fl[fl.index("BASE_T2 = "):fl.index("\nLEDGER = {\n")], "", 1)
    rebuilt = rebuilt.replace(rebuilt[rebuilt.index("\n\n\ndef pre_t2("):rebuilt.index("\n\n\ndef unchanged(")], "", 1)
    rebuilt = rebuilt.replace(led(rebuilt), led(main_fl), 1).replace(" + NEW_B5 + NEW_T1 + NEW_T2 plus this ledger.", " + NEW_B5 + NEW_T1 plus this ledger.", 1)
    assert rebuilt == main_fl                                                                   # the docstring's set list, the block, two helpers, the ledger
    assert FL.ledger_at(FL.BASE_T2) == main_ledger
    for rel in FL.LEDGER:
        assert FL.view(rel, FL.now_text(rel)) == FL.base_text(rel), rel                          # every registered file still reads as main (BASE_68)
