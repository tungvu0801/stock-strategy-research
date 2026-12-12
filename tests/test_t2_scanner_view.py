"""Train 2 (AO lane): the Market Scanner V2 view (UI-1) and the shared harness of the Train 2 scanner tests.

Contract: T2_API_CONTRACT.md sections 2.1 to 2.4, the byte-copied fixtures in tests/fixtures/t2/contract (AC-1), PAR1_UI_PACKAGE.md
section 2 UI-1 and UI-4, owner decisions D-UI-4 (the automation strip shows null as "not scheduled") and D-BE-4 (history is a fixed
20 and the UI fetches /api/scanner-feed/history without a query string). The tests are written BEFORE the V2 edit of
frontend/scanner_view.js and scanner_view.css exist: until then the V2 tests fail (red run), and only in the T2 test files.

What is checked, in headless Microsoft Edge, with the REAL frontend/scanner_view.js (and scanner_view.css):
  * every contract fixture is the pinned byte copy (AC-1);
  * a V1 feed (no V2 key) with the Train 1 watchlist renders exactly the Train 1 golden rows and heads (the V1 oracle);
  * the V2 feed adds State and Reasons cells, a list of ineligible symbols with their reasons, a sector filter, a sortable
    header, an automation strip (null shows "not scheduled"), a last-scans list and the History note;
  * the XSS literals of the fixtures (symbol and reason) are shown as literal text and create no element;
  * the first click on the tab fetches exactly the three GET paths (latest, watchlist, history), without a query string; Refresh
    fetches them again; nothing polls; a failed history fetch leaves the feed shown; a failed feed fetch shows UNAVAILABLE;
  * UI-4 texts: table captions, th scope, aria-live on the status line, a Last refreshed line; no write control exists.

Safety (AC-7): one Edge process in a fresh tempfile.mkdtemp profile, started from an argument list (no shell string), bound to a
127.0.0.1 debug port; the page is a local file whose fetch() is replaced by a stub, so no request leaves the machine; every wait
is bounded; the process is terminated (then killed) and the temporary folder is removed in finally. The tests only read the
fixture files and write only inside that temporary folder. A missing Edge installation skips the module, as the Train 1 view
tests do; a skipped test is never a pass (the run evidence counts skips).
"""
import hashlib
import json
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest

from test_stock_view_28c import EDGE, Browser
from test_workspace_28d import FRONT

TESTS = Path(__file__).resolve().parent
CONTRACT = TESTS / "fixtures" / "t2" / "contract"
T1_FIX = TESTS / "fixtures" / "t1"

# T2_FIXTURES.sha256 (pinned by the Train 2 COA): path under contract/ -> sha256 of the byte copy
PINS = {
    "golden/feed_v2_ok.json": "c46793543ffad0c1d8a6addc9cae9510b5af42d03675b4f2309b6ae49cbf7fe2",
    "golden/feed_v2_legacy_v1.json": "7975dd4fee1389fe869419fffe0625d7c7f0b584fd68c6e6522cccd307741b80",
    "golden/history_ok.json": "3a1b3d5d61ee52b09a872feebbb4c54ac27818ad67a4c5896342ee63b9370c6f",
    "golden/history_empty.json": "1fbf2ebea01816480fb43d8494f1939db3400edb115828d42a71de5010ae5e57",
    "golden/watchlist_v2_ok.json": "23b02137ad2ad64a86eb0fda9320eaa3161c8af501544ded6e0635998b91afe7",
    "golden/watchlist_v2_changes.json": "d5f5e5c1ca7d5ad84ff3b67825d596c6acbc9f444ef51c2ec3d78f1cc3a32387",
}
# the Train 1 watchlist golden, used as the V1 oracle (T1_FIXTURES.sha256 of Train 1)
T1_PINS = {"golden/watchlist_ok.json": "36c9a76e46fc4cefe9f2bec1c8fd8b06c2371b85c0208b272a1fbbf3da686edf"}

LATEST = "/api/scanner-feed/latest"
WATCHLIST = "/api/scanner-feed/watchlist"
HISTORY = "/api/scanner-feed/history"
THREE = {LATEST, WATCHLIST, HISTORY}

INTRADAY_HEAD = ["Rank", "Symbol", "Price", "Gap %", "Rel. volume", "Halt", "Catalyst", "Earnings"]
SWING_HEAD = ["Symbol", "Price", "Day change %", "$ volume 20d", "Halt", "Catalyst", "Earnings"]
# the Train 1 golden rows (F1): a V1 feed must still render exactly these
F1_INTRADAY = ["1, AAA, 12.50, 4.20%, 2.40, FALSE, TRUE, FALSE",
               "2, BBB, 30.00, 2.00%, 1.10, FALSE, NOT_ESTABLISHED, TRUE"]
F1_SWING = ["AAA, 12.10, 3.10%, 150000000, FALSE, TRUE, FALSE",
            "DDD, 45.25, n/a, 80000000, FALSE, FALSE, FALSE"]
F1_WATCHLIST = ["AAA [MANUAL, SCANNER]", "BBB [SCANNER]", "DDD [SCANNER]", "ZZZ [MANUAL]"]

# the V2 golden texts for golden/feed_v2_ok.json (numbers as in the Train 1 formats: toFixed(2), percent, integer dollars, n/a for null)
V2_INTRADAY_HEAD = INTRADAY_HEAD + ["State", "Reasons"]
V2_SWING_HEAD = SWING_HEAD + ["State", "Reasons"]
V2_INTRADAY = ["1, AAA, 101.25, 1.50%, 1.80, FALSE, TRUE, FALSE, CANDIDATE, none",
               "2, DDD, 18.40, 3.20%, 2.40, FALSE, FALSE, TRUE, CANDIDATE, none"]
V2_SWING = ["BBB, 51.75, -0.30%, 90000000, FALSE, FALSE, FALSE, CANDIDATE, none",
            "AAA, 100.50, 2.10%, 250000000, FALSE, TRUE, FALSE, CANDIDATE, none"]
XSS_SYMBOL = "<img src=x onerror=alert(1)>"
XSS_REASON = "<script>alert(1)</script>"
V2_INELIGIBLE = [f"INTRADAY, {XSS_SYMBOL}, {XSS_REASON}", "INTRADAY, BBB, LOW_RELATIVE_VOLUME",
                 f"SWING, {XSS_SYMBOL}, {XSS_REASON}", "SWING, DDD, EARNINGS_WITHIN_WINDOW"]
V2_AUTOMATION = "Automation: enabled, last run 2026-12-10T21:30:05+00:00 (COMPLETED), next run 2026-12-11T21:30:05+00:00"
V2_AUTOMATION_OFF = "Automation: not enabled, last run 2026-12-10T21:30:05+00:00 (COMPLETED), next run 2026-12-11T21:30:05+00:00"
NOT_SCHEDULED = "Automation: not scheduled"
V2_HISTORY = ["2026-12-10T21:30:00+00:00, OK, 2 intraday, 2 swing",
              "2026-12-09T21:30:00+00:00, STALE, 2 intraday, 2 swing",
              "2026-12-08T21:30:00+00:00, STALE, 1 intraday, 1 swing"]
NO_EARLIER = "No earlier scans."
HISTORY_UNAVAILABLE = "History unavailable"
SECTORS = ["All sectors", "Health Care", "Technology"]

PAGE_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8"><title>t2 scanner view harness</title>
<link rel="stylesheet" href="{front}/scanner_view.css">
</head><body>
<nav><button class="tab-btn" data-tab="scanner">Scanner</button></nav>
<section id="tab-scanner" class="tab-panel"></section>
<script>
window.__fetches = [];
window.__feed = null;
window.__wl = null;
window.__hist = null;
(function () {
  var mode = new URLSearchParams(location.search).get('m');
  var OK = ['/api/scanner-feed/latest', '/api/scanner-feed/watchlist', '/api/scanner-feed/history'];
  window.fetch = function (url, opts) {
    var u = String(url);
    window.__fetches.push({ url: u, method: String((opts && opts.method) || 'GET').toUpperCase() });
    if (OK.indexOf(u) < 0) return Promise.reject(new Error('unexpected fetch target: ' + u));
    if (mode === 'pending') return new Promise(function () {});
    if (mode === 'fail') return Promise.reject(new Error('stubbed failure'));
    if (mode === 'hfail' && u === '/api/scanner-feed/history') return Promise.reject(new Error('stubbed history failure'));
    var body = u === '/api/scanner-feed/watchlist' ? window.__wl : (u === '/api/scanner-feed/history' ? window.__hist : window.__feed);
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } }));
  };
})();
</script>
<script src="{front}/scanner_view.js"></script>
</body></html>
"""

SNAP = r"""(() => {
  const root = document.querySelector('#tab-scanner');
  const scope = root || document;
  const el = (s) => scope.querySelector(s);
  const text = (s) => { const e = el(s); return e ? e.textContent : null; };
  const hidden = (s) => { const e = el(s); return e ? (e.hidden || getComputedStyle(e).display === 'none') : null; };
  const rows = (s) => [...scope.querySelectorAll(s + ' tbody tr')].map((r) => [...r.children].map((c) => c.textContent.trim()).join(', '));
  const heads = (s) => [...scope.querySelectorAll(s + ' thead th')].map((c) => c.textContent.trim());
  const lis = (s) => [...scope.querySelectorAll(s + ' li')].map((li) => li.textContent);
  const live = el('#scanner-status');
  return {
    status: text('#scanner-status'), asof: text('#scanner-asof'), refreshed: text('#scanner-refreshed'),
    intraday: rows('#scanner-intraday'), swing: rows('#scanner-swing'),
    intraday_head: heads('#scanner-intraday'), swing_head: heads('#scanner-swing'),
    ineligible: lis('#scanner-ineligible'),
    automation: text('#scanner-automation'), automation_hidden: hidden('#scanner-automation'),
    history: lis('#scanner-history'), history_note: text('#scanner-history-note'), history_note_hidden: hidden('#scanner-history-note'),
    sectors: [...scope.querySelectorAll('#scanner-filter-sector option')].map((o) => o.textContent),
    watchlist: lis('#dynamic-watchlist'),
    changes: text('#watchlist-changes'), changes_hidden: hidden('#watchlist-changes'),
    captions: [...scope.querySelectorAll('table caption')].map((c) => c.textContent),
    th_scope_all: [...scope.querySelectorAll('thead th')].every((th) => th.getAttribute('scope') === 'col'),
    th_count: scope.querySelectorAll('thead th').length,
    aria_live: live ? live.getAttribute('aria-live') : null,
    injected: scope.querySelectorAll('img, svg, script, [onerror], [onload]').length,
    buttons: [...scope.querySelectorAll('button')].map((b) => b.id),
    write_controls: scope.querySelectorAll('form, input, textarea').length,
  };
})()"""


def read_fixture(rel):
    """The bytes of a contract fixture, after checking them against the pinned sha256 (AC-1)."""
    data = (CONTRACT / rel).read_bytes()
    assert hashlib.sha256(data).hexdigest() == PINS[rel], f"{rel} is not the pinned byte copy"
    return data


def golden(rel):
    return json.loads(read_fixture(rel).decode("utf-8"))


def t1_watchlist():
    data = (T1_FIX / "golden/watchlist_ok.json").read_bytes()
    assert hashlib.sha256(data).hexdigest() == T1_PINS["golden/watchlist_ok.json"], "the Train 1 watchlist golden is not the pinned copy"
    return json.loads(data.decode("utf-8"))


class Page:
    def __init__(self, browser, base):
        self.b, self.base, self.n = browser, base, 0

    def wait_for(self, expr, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.b.js(expr):
                    return
            except RuntimeError:  # the page is being replaced
                pass
            time.sleep(0.05)
        raise AssertionError(f"timed out: {expr}")

    def open(self, mode):
        self.n += 1
        self.b.send("Page.navigate", {"url": f"{self.base}?m={mode}&n={self.n}"})
        self.wait_for(f"location.search.indexOf('n={self.n}') >= 0 && document.readyState === 'complete'")
        assert self.b.js("typeof window.ScannerView === 'object' && typeof window.ScannerView.render === 'function'"), \
            "window.ScannerView.render is not defined: frontend/scanner_view.js is missing or does not export it"

    def click(self, selector):
        assert self.b.js(f"(() => {{ const e = document.querySelector({json.dumps(selector)}); if (!e) return false; e.click(); return true; }})()"), \
            f"nothing to click: {selector}"

    def show(self, feed, watchlist, history=None):
        """Open the page with a fetch that never answers, click the tab (skeleton), render the objects, read the DOM."""
        self.open("pending")
        self.click('[data-tab="scanner"]')
        args = json.dumps(feed) + ", " + json.dumps(watchlist) + ("" if history is None else ", " + json.dumps(history))
        self.b.js(f"window.ScannerView.render({args}); true")
        return self.b.js(SNAP)

    def fetches(self):
        return self.b.js("window.__fetches")

    def load(self, mode, feed, watchlist, history):
        """Open the page in a fetch mode, give the stub its three answers, click the tab and let the view load them."""
        self.open(mode)
        self.b.js(f"window.__feed = {json.dumps(feed)}; window.__wl = {json.dumps(watchlist)}; window.__hist = {json.dumps(history)}; true")
        self.click('[data-tab="scanner"]')


@pytest.fixture(scope="module")
def page():
    if EDGE is None:
        pytest.skip("Microsoft Edge is not installed; rendering tests need a real browser")
    from websockets.sync.client import connect
    tmp = Path(tempfile.mkdtemp(prefix="t2sv-"))
    try:
        html = tmp / "scanner.html"
        html.write_text(PAGE_TEMPLATE.replace("{front}", Path(FRONT).as_uri()), encoding="utf-8")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        proc = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", f"--remote-debugging-port={port}",
                                 f"--user-data-dir={tmp / 'profile'}", "--no-first-run", "--no-default-browser-check",
                                 "--disable-extensions", "--allow-file-access-from-files", "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            target = None
            for _ in range(150):
                try:
                    target = next(t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2))
                                  if t["type"] == "page")
                    break
                except Exception:  # noqa: BLE001 - browser still starting
                    time.sleep(0.1)
            if target is None:
                pytest.fail("Edge is installed but did not start within the bounded wait")
            with connect(target["webSocketDebuggerUrl"], max_size=2 ** 24) as ws:
                b = Browser(ws, html.as_uri())
                b.send("Page.enable")
                yield Page(b, html.as_uri())
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---- AC-1: the fixtures are the pinned byte copies -------------------------------------------------------------------

def test_every_contract_fixture_used_here_equals_its_pinned_sha256():
    for rel in PINS:
        read_fixture(rel)
    t1_watchlist()


# ---- the V1 oracle: a V1 feed renders exactly the Train 1 golden --------------------------------------------------------

def test_a_v1_feed_renders_exactly_the_train_1_golden_rows_and_heads(page):
    snap = page.show(golden("golden/feed_v2_legacy_v1.json"), t1_watchlist())
    assert snap["status"] == "Scan status: OK"
    assert snap["intraday_head"] == INTRADAY_HEAD and snap["swing_head"] == SWING_HEAD
    assert snap["intraday"] == F1_INTRADAY and snap["swing"] == F1_SWING
    assert snap["watchlist"] == F1_WATCHLIST
    assert snap["ineligible"] == [] and snap["automation_hidden"] is True
    assert snap["history"] == [] and snap["history_note_hidden"] is True


# ---- V2: the new cells, lists and strips ----------------------------------------------------------------------------------

def test_the_v2_feed_renders_state_and_reasons_cells_and_the_ineligible_list(page):
    snap = page.show(golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_ok.json"), golden("golden/history_ok.json"))
    assert snap["status"] == "Scan status: OK"
    assert snap["intraday_head"] == V2_INTRADAY_HEAD and snap["swing_head"] == V2_SWING_HEAD
    assert snap["intraday"] == V2_INTRADAY and snap["swing"] == V2_SWING
    assert snap["ineligible"] == V2_INELIGIBLE
    assert snap["injected"] == 0, "the XSS literals of the fixtures must be shown as text and create no element"


def test_the_automation_strip_shows_the_status_and_null_as_not_scheduled(page):
    feed = golden("golden/feed_v2_ok.json")
    wl, hist = golden("golden/watchlist_v2_ok.json"), golden("golden/history_ok.json")
    assert page.show(feed, wl, hist)["automation"] == V2_AUTOMATION
    off = json.loads(json.dumps(feed))
    off["automation"]["enabled"] = False
    assert page.show(off, wl, hist)["automation"] == V2_AUTOMATION_OFF
    none = json.loads(json.dumps(feed))
    none["automation"] = None
    snap = page.show(none, wl, hist)
    assert snap["automation"] == NOT_SCHEDULED and snap["automation_hidden"] is False
    missing = json.loads(json.dumps(feed))
    del missing["automation"]
    assert page.show(missing, wl, hist)["automation_hidden"] is True


def test_the_last_scans_list_and_its_note(page):
    feed, wl = golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_ok.json")
    snap = page.show(feed, wl, golden("golden/history_ok.json"))
    assert snap["history"] == V2_HISTORY and snap["history_note_hidden"] is True
    snap = page.show(feed, wl, golden("golden/history_empty.json"))
    assert snap["history"] == [] and snap["history_note"] == NO_EARLIER and snap["history_note_hidden"] is False


def test_the_sector_filter_narrows_the_rows_it_received_and_adds_no_fetch(page):
    snap = page.show(golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_ok.json"), golden("golden/history_ok.json"))
    assert snap["sectors"] == SECTORS
    before = len(page.fetches())
    page.b.js("(() => { const s = document.querySelector('#scanner-filter-sector'); s.value = 'Technology'; s.dispatchEvent(new Event('change', { bubbles: true })); return true; })()")
    snap = page.b.js(SNAP)
    assert snap["intraday"] == [V2_INTRADAY[0]] and snap["swing"] == [V2_SWING[1]]
    page.b.js("(() => { const s = document.querySelector('#scanner-filter-sector'); s.value = 'Health Care'; s.dispatchEvent(new Event('change', { bubbles: true })); return true; })()")
    snap = page.b.js(SNAP)
    assert snap["intraday"] == [] and snap["swing"] == [V2_SWING[0]]
    page.b.js("(() => { const s = document.querySelector('#scanner-filter-sector'); s.value = ''; s.dispatchEvent(new Event('change', { bubbles: true })); return true; })()")
    snap = page.b.js(SNAP)
    assert snap["intraday"] == V2_INTRADAY and snap["swing"] == V2_SWING
    assert len(page.fetches()) == before, "filtering must not fetch"


def test_a_click_on_the_symbol_header_sorts_the_rows_it_received(page):
    page.show(golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_ok.json"), golden("golden/history_ok.json"))
    sort_swing = "(() => { document.querySelectorAll('#scanner-swing thead th')[0].click(); return true; })()"
    page.b.js(sort_swing)
    assert page.b.js(SNAP)["swing"] == [V2_SWING[1], V2_SWING[0]], "ascending by symbol: AAA, BBB"
    page.b.js(sort_swing)
    assert page.b.js(SNAP)["swing"] == [V2_SWING[0], V2_SWING[1]], "descending by symbol: BBB, AAA"
    assert page.b.js(SNAP)["swing_head"] == V2_SWING_HEAD, "the header texts do not change"


# ---- loading: the three GET paths, no query string, no polling ---------------------------------------------------------------

def test_the_first_click_fetches_exactly_the_three_get_paths_and_renders_them(page):
    page.load("ok", golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_ok.json"), golden("golden/history_ok.json"))
    page.wait_for("document.querySelectorAll('#scanner-history li').length === 3")
    calls = page.fetches()
    assert sorted(c["url"] for c in calls) == sorted(THREE), calls
    assert all(c["method"] == "GET" for c in calls) and not any("?" in c["url"] for c in calls)
    snap = page.b.js(SNAP)
    assert snap["status"] == "Scan status: OK" and snap["history"] == V2_HISTORY and snap["automation"] == V2_AUTOMATION


def test_refresh_fetches_the_three_paths_again_and_nothing_polls(page):
    page.load("ok", golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_ok.json"), golden("golden/history_ok.json"))
    page.wait_for("document.querySelectorAll('#scanner-history li').length === 3")
    page.click("#scanner-refresh")
    page.wait_for("window.__fetches.length === 6")
    time.sleep(1.5)
    calls = page.fetches()
    assert len(calls) == 6, "nothing may fetch without a click"
    assert sorted(c["url"] for c in calls) == sorted(list(THREE) * 2)


def test_a_failed_history_fetch_leaves_the_feed_shown(page):
    page.load("hfail", golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_ok.json"), golden("golden/history_ok.json"))
    page.wait_for("(document.querySelector('#scanner-history-note') || {}).textContent === 'History unavailable'")
    snap = page.b.js(SNAP)
    assert snap["status"] == "Scan status: OK" and snap["intraday"] == V2_INTRADAY
    assert snap["history_note"] == HISTORY_UNAVAILABLE and snap["history"] == []


def test_a_failed_feed_fetch_shows_unavailable(page):
    page.load("fail", golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_ok.json"), golden("golden/history_ok.json"))
    page.wait_for("(document.querySelector('#scanner-status') || {}).textContent === 'Scan status: UNAVAILABLE'")


# ---- UI-4 texts and the absence of any write control -------------------------------------------------------------------------

def test_accessibility_texts_and_the_last_refreshed_line(page):
    page.load("ok", golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_ok.json"), golden("golden/history_ok.json"))
    page.wait_for("document.querySelectorAll('#scanner-history li').length === 3")
    snap = page.b.js(SNAP)
    assert snap["captions"] == ["Intraday candidates", "Swing candidates"]
    assert snap["th_count"] > 0 and snap["th_scope_all"] is True
    assert snap["aria_live"] == "polite"
    assert (snap["refreshed"] or "").startswith("Last refreshed: ") and len(snap["refreshed"]) > len("Last refreshed: ")


def test_the_view_has_no_write_control(page):
    page.show(golden("golden/feed_v2_ok.json"), golden("golden/watchlist_v2_ok.json"), golden("golden/history_ok.json"))
    snap = page.b.js(SNAP)
    assert snap["buttons"] == ["scanner-refresh"], snap["buttons"]
    assert snap["write_controls"] == 0
