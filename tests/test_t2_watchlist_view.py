"""Train 2 (AO lane): the Dynamic Watchlist V2 list inside the scanner view (UI-2).

Contract: T2_API_CONTRACT.md section 3.1 (entries[i].first_seen, entries[i].days_listed, changes), the pinned contract fixtures
(AC-1), PAR1_UI_PACKAGE.md section 2 UI-2 and decision D-UI-3 (no add or remove control; the manual list stays managed where it
is today). The tests are written BEFORE the V2 edit of frontend/scanner_view.js exists: until then they fail (red run), and only
in the T2 test files. They reuse the harness (Edge page, stubbed fetch, pinned fixtures) of tests/test_t2_scanner_view.py.

Golden texts (one list item per entry, in the order of the feed, which is the contract's order):
  * a V1 entry (no first_seen key) keeps the Train 1 text: "<symbol> [<sources joined by ', '>]";
  * a V2 scanner entry adds " | <horizons joined by ', '>", " | rank <n>" when intraday_rank is not null, and
    " | since <first_seen> (<n> day|days)" when first_seen is not null; a MANUAL-only entry (nothing to add) keeps its V1 text;
  * "#watchlist-changes" reads "Since the previous scan (<previous_as_of>): added <symbols or none>; removed <symbols or none>"
    when changes is an object, and is hidden and empty when changes is null or absent.
No list item, button or other control adds or removes a watchlist symbol.
"""
import json

from test_t2_scanner_view import (F1_INTRADAY, F1_SWING, F1_WATCHLIST, V2_INTRADAY, V2_SWING, XSS_SYMBOL,  # noqa: F401
                                  golden, page, t1_watchlist)

CHANGES_LIST = [
    "AAA [MANUAL, SCANNER] | INTRADAY, SWING | rank 1 | since 2026-12-08 (3 days)",
    "DDD [SCANNER] | INTRADAY | rank 2 | since 2026-12-10 (1 day)",
    "BBB [SCANNER] | SWING | since 2026-12-09 (2 days)",
    "MMM [MANUAL]",
]
OK_LIST = [
    "AAA [MANUAL, SCANNER] | INTRADAY, SWING | rank 1 | since 2026-12-10 (1 day)",
    "DDD [SCANNER] | INTRADAY | rank 2 | since 2026-12-10 (1 day)",
    "BBB [SCANNER] | SWING | since 2026-12-10 (1 day)",
    "MMM [MANUAL]",
]
CHANGES_TEXT = "Since the previous scan (2026-12-09T21:30:00+00:00): added DDD; removed CCC"
CHANGES_NONE_TEXT = "Since the previous scan (2026-12-09T21:30:00+00:00): added none; removed none"


def test_the_v2_watchlist_shows_horizons_rank_and_since(page):
    feed = golden("golden/feed_v2_ok.json")
    snap = page.show(feed, golden("golden/watchlist_v2_changes.json"))
    assert snap["watchlist"] == CHANGES_LIST
    snap = page.show(feed, golden("golden/watchlist_v2_ok.json"))
    assert snap["watchlist"] == OK_LIST


def test_the_changes_block_names_added_and_removed_symbols_and_is_hidden_without_changes(page):
    feed = golden("golden/feed_v2_ok.json")
    snap = page.show(feed, golden("golden/watchlist_v2_changes.json"))
    assert snap["changes"] == CHANGES_TEXT and snap["changes_hidden"] is False
    snap = page.show(feed, golden("golden/watchlist_v2_ok.json"))
    assert snap["changes_hidden"] is True and not (snap["changes"] or "")
    quiet = golden("golden/watchlist_v2_changes.json")
    quiet["changes"] = {"added": [], "removed": [], "previous_as_of": "2026-12-09T21:30:00+00:00"}
    assert page.show(feed, quiet)["changes"] == CHANGES_NONE_TEXT


def test_a_v1_watchlist_keeps_its_train_1_text(page):
    snap = page.show(golden("golden/feed_v2_legacy_v1.json"), t1_watchlist())
    assert snap["watchlist"] == F1_WATCHLIST
    assert snap["changes_hidden"] is True


def test_a_symbol_with_markup_is_shown_as_literal_text(page):
    wl = golden("golden/watchlist_v2_changes.json")
    wl["entries"][1]["symbol"] = XSS_SYMBOL
    wl["changes"]["added"] = [XSS_SYMBOL]
    snap = page.show(golden("golden/feed_v2_ok.json"), wl)
    assert snap["watchlist"][1] == f"{XSS_SYMBOL} [SCANNER] | INTRADAY | rank 2 | since 2026-12-10 (1 day)"
    assert snap["changes"] == f"Since the previous scan (2026-12-09T21:30:00+00:00): added {XSS_SYMBOL}; removed CCC"
    assert snap["injected"] == 0


def test_the_list_has_no_add_or_remove_control_and_no_other_fetch(page):
    snap = page.show(golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_changes.json"))
    assert snap["buttons"] == ["scanner-refresh"] and snap["write_controls"] == 0
    names = page.b.js("[...document.querySelectorAll('#tab-scanner [id]')].map((e) => e.id).filter((i) => /add|remove|delete/i.test(i))")
    assert names == []
    assert all(c["method"] == "GET" and "?" not in c["url"] for c in page.fetches()), json.dumps(page.fetches())


# ---- UI-1 of the test review (D-T2-9): the group order of a V2 watchlist ----------------------------------------------------
# For a V2 watchlist (its entries carry the first_seen key) the list items come in three groups, in this order: MANUAL and SCANNER
# (both), SCANNER-only, MANUAL-only. Within a group the order of the entries as given holds (the contract order); an empty group
# renders nothing; a group label, if any, is not a list item. A V1 watchlist keeps Train 1's order and texts. Each test below
# reorders a parsed contract golden inside the test, so that the order of the input differs from the group order; the golden
# files themselves are unchanged and the existing OK_LIST and CHANGES_LIST tests above stay.

def _copy(entry, symbol):
    clone = json.loads(json.dumps(entry))
    clone["symbol"] = symbol
    return clone


def test_ui_1_the_groups_are_both_then_scanner_only_then_manual_only_whatever_the_input_order(page):
    wl = golden("golden/watchlist_v2_changes.json")
    by = {e["symbol"]: e for e in wl["entries"]}
    assert [e["symbol"] for e in wl["entries"]] == ["AAA", "DDD", "BBB", "MMM"], "the contract order of the golden"
    wl["entries"] = [by["MMM"], by["BBB"], by["DDD"], by["AAA"]]          # input order: manual-only, scanner-only (BBB, DDD), both
    snap = page.show(golden("golden/feed_v2_ok.json"), wl)
    # both (AAA), then SCANNER-only in the input's order (BBB, DDD), then MANUAL-only (MMM)
    assert snap["watchlist"] == [CHANGES_LIST[0], CHANGES_LIST[2], CHANGES_LIST[1], CHANGES_LIST[3]]


def test_ui_1_within_a_group_the_order_of_the_entries_as_given_holds(page):
    wl = golden("golden/watchlist_v2_changes.json")
    by = {e["symbol"]: e for e in wl["entries"]}
    qqq, ccc = _copy(by["MMM"], "QQQ"), _copy(by["AAA"], "CCC")
    # input order interleaves the groups: manual QQQ, scanner DDD, both CCC, manual MMM, scanner BBB, both AAA
    wl["entries"] = [qqq, by["DDD"], ccc, by["MMM"], by["BBB"], by["AAA"]]
    snap = page.show(golden("golden/feed_v2_ok.json"), wl)
    assert snap["watchlist"] == [
        "CCC [MANUAL, SCANNER] | INTRADAY, SWING | rank 1 | since 2026-12-08 (3 days)",   # both, in the input's order: CCC, AAA
        CHANGES_LIST[0],
        CHANGES_LIST[1],                                                                  # scanner-only, in the input's order: DDD, BBB
        CHANGES_LIST[2],
        "QQQ [MANUAL]",                                                                   # manual-only, in the input's order: QQQ, MMM
        "MMM [MANUAL]",
    ]


def test_ui_1_an_empty_group_renders_nothing(page):
    wl = golden("golden/watchlist_v2_changes.json")
    by = {e["symbol"]: e for e in wl["entries"]}
    wl["entries"] = [by["MMM"], by["AAA"]]                                # no scanner-only entry
    assert page.show(golden("golden/feed_v2_ok.json"), wl)["watchlist"] == [CHANGES_LIST[0], CHANGES_LIST[3]]


def test_ui_1_a_v1_watchlist_keeps_the_order_it_is_given(page):
    wl = t1_watchlist()
    wl["entries"] = list(reversed(wl["entries"]))                         # a V1 list is not grouped: the order of the input stays
    assert page.show(golden("golden/feed_v2_legacy_v1.json"), wl)["watchlist"] == list(reversed(F1_WATCHLIST))
