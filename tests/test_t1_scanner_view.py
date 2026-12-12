"""Train 1 (AO lane): the Market Scanner V1 view and the Dynamic Watchlist list render exactly the texts of the contract.

Contract: TRAIN1_API_CONTRACT.md sections 7 to 9 (AC-1, AC-3, AC-7 of TRAIN1_TASK.md). The tests are written BEFORE
frontend/scanner_view.js exists: until it does, they fail (red run), and only in this file.

What is checked, in headless Microsoft Edge, with the REAL frontend/scanner_view.js (and scanner_view.css if present):
  * every fixture is a byte copy: its sha256 equals the pinned T1_FIXTURES.sha256 value (AC-1);
  * window.ScannerView.render(feed, watchlist) fed with the golden files F1 to F4 gives the texts and rows of
    contract section 8 (ids #scanner-status, #scanner-asof, #scanner-warning, #scanner-empty, #scanner-observational,
    #scanner-disclaimer, the two tables and #dynamic-watchlist);
  * the first click on the tab button data-tab="scanner" loads exactly the two GET paths of section 5, #scanner-refresh
    loads them again, nothing else is fetched, and nothing polls;
  * a failed fetch shows "Scan status: UNAVAILABLE";
  * a symbol such as <img src=x onerror=alert(1)> is shown as literal text and creates no element.

Safety (AC-7): one Edge process in a fresh tempfile.mkdtemp profile, started from an argument list (no shell string),
bound to a 127.0.0.1 debug port; the page is a local file whose fetch() is replaced by a stub, so no request leaves the
machine; every wait is bounded; the process is terminated (then killed) and the temporary folder is removed in finally.
The tests only read the fixture files; they write only inside that temporary folder. A missing Edge installation skips
the module, as in test_b5_watchlist_card.py.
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

FIX = Path(__file__).resolve().parent / "fixtures" / "t1"

# T1_FIXTURES.sha256 (pinned by the Train 1 COA): relative path -> sha256 of the byte copy.
PINS = {
    "ok/scan_2026-12-07.json": "c5b0630c5f7d8bc8e5f825d63eef33eb47a3980268e0dfe5fdf3465c97c6e2c6",
    "ok/scan_2026-12-08.json": "b495c0c16179bad3a427659d98f009429b8b97cf4565d83572c1f61c5ef2a6c4",
    "ok/scan_broken.json": "2377b7064997176b8da770962f9e739a50ffaf5c2d040d95d59c5dc005e3e68c",
    "blocked/scan_2026-12-08.json": "237d9bea7c7ed258fdca8a24f18b3eaa063b78275582d41a3f37362840634cfb",
    "golden/feed_ok.json": "7975dd4fee1389fe869419fffe0625d7c7f0b584fd68c6e6522cccd307741b80",
    "golden/feed_stale.json": "2d0f888a8eae8be0cbad5ab16b51a4b2d9aa25203f5aa23608c89444b308c4fd",
    "golden/feed_noscan.json": "001bbae9cb0b38665a68168a74c7013bc2fb246662c98780b075836e3f5af45e",
    "golden/feed_notcompleted.json": "b504b2c8a1d150b16690072e0d939d900154342624cd587bc3250d08a452f178",
    "golden/watchlist_ok.json": "36c9a76e46fc4cefe9f2bec1c8fd8b06c2371b85c0208b272a1fbbf3da686edf",
    "golden/watchlist_stale.json": "553b0385bb53c0b7d7e8e9e800596dc0a23f1d42e89accd069d8ad34d1a9cb84",
}

LATEST = "/api/scanner-feed/latest"
WATCHLIST = "/api/scanner-feed/watchlist"
HISTORY = "/api/scanner-feed/history"   # Train 2 (D-T2-5 r2): the contract's Train 2 path set is latest, watchlist and history

STALE_WARNING = "This scan is older than 24 hours."
NOT_COMPLETED_WARNING = "This scan did not complete; no candidates."
EMPTY_MESSAGE = "No market scan available."
OBSERVATIONAL = "Observational only. Nothing in this view creates an order."

INTRADAY_HEAD = ["Rank", "Symbol", "Price", "Gap %", "Rel. volume", "Halt", "Catalyst", "Earnings"]
SWING_HEAD = ["Symbol", "Price", "Day change %", "$ volume 20d", "Halt", "Catalyst", "Earnings"]

F1_INTRADAY = ["1, AAA, 12.50, 4.20%, 2.40, FALSE, TRUE, FALSE",
               "2, BBB, 30.00, 2.00%, 1.10, FALSE, NOT_ESTABLISHED, TRUE"]
F1_SWING = ["AAA, 12.10, 3.10%, 150000000, FALSE, TRUE, FALSE",
            "DDD, 45.25, n/a, 80000000, FALSE, FALSE, FALSE"]
F1_WATCHLIST = ["AAA [MANUAL, SCANNER]", "BBB [SCANNER]", "DDD [SCANNER]", "ZZZ [MANUAL]"]
F2_WATCHLIST = ["AAA [MANUAL]", "ZZZ [MANUAL]"]

XSS = "<img src=x onerror=alert(1)>"

PAGE_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8"><title>t1 scanner view harness</title>
<link rel="stylesheet" href="{front}/scanner_view.css">
</head><body>
<nav><button class="tab-btn" data-tab="scanner">Scanner</button></nav>
<section id="tab-scanner" class="tab-panel"></section>
<script>
window.__fetches = [];
window.__feed = null;
window.__wl = null;
(function () {
  var mode = new URLSearchParams(location.search).get('m');
  window.fetch = function (url, opts) {
    window.__fetches.push({ url: String(url), method: String((opts && opts.method) || 'GET').toUpperCase() });
    if (String(url) !== '/api/scanner-feed/latest' && String(url) !== '/api/scanner-feed/watchlist' && String(url) !== '/api/scanner-feed/history') {
      return Promise.reject(new Error('unexpected fetch target: ' + String(url)));
    }
    if (mode === 'pending') return new Promise(function () {});
    if (mode === 'fail') return Promise.reject(new Error('stubbed failure'));
    var body = String(url).slice(-10) === '/watchlist' ? window.__wl : window.__feed;
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } }));
  };
})();
</script>
<script src="{front}/scanner_view.js"></script>
</body></html>
"""

SNAP = r"""(() => {
  const root = document.querySelector('#tab-scanner');
  const el = (s) => (root || document).querySelector(s);
  const text = (s) => { const e = el(s); return e ? e.textContent : null; };
  const hidden = (s) => { const e = el(s); return e ? (e.hidden || getComputedStyle(e).display === 'none') : null; };
  const rows = (s) => [...(root || document).querySelectorAll(s + ' tbody tr')]
    .map((r) => [...r.children].map((c) => c.textContent.trim()).join(', '));
  const heads = (s) => [...(root || document).querySelectorAll(s + ' thead th')].map((c) => c.textContent.trim());
  return {
    status: text('#scanner-status'), asof: text('#scanner-asof'),
    warning: text('#scanner-warning'), warning_hidden: hidden('#scanner-warning'),
    empty: text('#scanner-empty'), empty_hidden: hidden('#scanner-empty'),
    observational: text('#scanner-observational'), disclaimer: text('#scanner-disclaimer'),
    intraday: rows('#scanner-intraday'), swing: rows('#scanner-swing'),
    intraday_head: heads('#scanner-intraday'), swing_head: heads('#scanner-swing'),
    watchlist: [...(root || document).querySelectorAll('#dynamic-watchlist li')].map((li) => li.textContent),
    imgs: (root || document).querySelectorAll('img').length,
    onerror: (root || document).querySelectorAll('[onerror]').length,
  };
})()"""


def read_fixture(rel):
    """Return the fixture's bytes after checking them against the pinned sha256 (AC-1)."""
    data = (FIX / rel).read_bytes()
    assert hashlib.sha256(data).hexdigest() == PINS[rel], f"{rel} is not the pinned byte copy"
    return data


def golden(rel):
    return json.loads(read_fixture(rel).decode("utf-8"))


class View:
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
        self.b.js(f"document.querySelector({json.dumps(selector)}).click(); true")

    def show(self, feed, watchlist):
        """Open the page with a fetch that never answers, click the tab (skeleton), render the two objects, read the DOM."""
        self.open("pending")
        self.click('[data-tab="scanner"]')
        self.b.js(f"window.ScannerView.render({json.dumps(feed)}, {json.dumps(watchlist)}); true")
        self.assert_only_contract_fetches()
        return self.b.js(SNAP)

    def assert_only_contract_fetches(self):
        """UI-1: whatever the script fetched, it fetched only the two contract paths, by GET."""
        for call in self.fetches():
            assert call["url"] in (LATEST, WATCHLIST, HISTORY), f"unexpected fetch target {call['url']!r}"
            assert call["method"] == "GET", f"unexpected fetch method {call['method']!r}"

    def fetches(self):
        return self.b.js("window.__fetches")


@pytest.fixture(scope="module")
def sv():
    if EDGE is None:
        pytest.skip("Microsoft Edge is not installed; rendering tests need a real browser")
    from websockets.sync.client import connect
    tmp = Path(tempfile.mkdtemp(prefix="t1sv-"))
    try:
        page = tmp / "scanner.html"
        page.write_text(PAGE_TEMPLATE.replace("{front}", FRONT.as_uri()), encoding="utf-8")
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
                yield View(Browser(ws, page.as_uri()), page.as_uri())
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

def test_every_fixture_copy_equals_its_pinned_sha256():
    for rel, pin in PINS.items():
        assert hashlib.sha256((FIX / rel).read_bytes()).hexdigest() == pin, rel


# ---- section 8: texts and rows of the four golden scenarios ----------------------------------------------------------

def test_F1_ok_scan_shows_the_golden_texts_and_rows(sv):
    feed, wl = golden("golden/feed_ok.json"), golden("golden/watchlist_ok.json")
    snap = sv.show(feed, wl)
    assert snap["status"] == "Scan status: OK"
    assert snap["asof"] == "As of 2026-12-08T15:00:00+00:00 (90 min ago)"
    assert snap["warning"] == "" and snap["warning_hidden"] is True
    assert snap["empty"] == "" and snap["empty_hidden"] is True
    assert snap["observational"] == OBSERVATIONAL
    assert snap["disclaimer"] == feed["disclaimer"]
    assert snap["intraday_head"] == INTRADAY_HEAD and snap["swing_head"] == SWING_HEAD
    assert snap["intraday"] == F1_INTRADAY
    assert snap["swing"] == F1_SWING
    assert snap["watchlist"] == F1_WATCHLIST


def test_F2_stale_scan_shows_the_warning_and_the_same_rows(sv):
    feed, wl = golden("golden/feed_stale.json"), golden("golden/watchlist_stale.json")
    snap = sv.show(feed, wl)
    assert snap["status"] == "Scan status: STALE"
    assert snap["warning"] == STALE_WARNING and snap["warning_hidden"] is False
    assert snap["empty"] == "" and snap["empty_hidden"] is True
    assert snap["observational"] == OBSERVATIONAL
    assert snap["disclaimer"] == feed["disclaimer"]
    assert snap["intraday"] == F1_INTRADAY
    assert snap["swing"] == F1_SWING
    assert snap["watchlist"] == F2_WATCHLIST


def test_F3_no_scan_shows_the_empty_message_and_no_rows(sv):
    feed = golden("golden/feed_noscan.json")
    snap = sv.show(feed, {"entries": []})
    assert snap["status"] == "Scan status: NO_SCAN"
    assert snap["asof"] == ""
    assert snap["empty"] == EMPTY_MESSAGE and snap["empty_hidden"] is False
    assert snap["warning"] == "" and snap["warning_hidden"] is True
    assert snap["observational"] == OBSERVATIONAL
    assert snap["disclaimer"] == feed["disclaimer"]
    assert snap["intraday"] == [] and snap["swing"] == []
    assert snap["watchlist"] == []


def test_F4_not_completed_scan_shows_the_warning_and_no_rows(sv):
    feed = golden("golden/feed_notcompleted.json")
    snap = sv.show(feed, {"entries": []})
    assert snap["status"] == "Scan status: NOT_COMPLETED"
    assert snap["warning"] == NOT_COMPLETED_WARNING and snap["warning_hidden"] is False
    assert snap["empty"] == "" and snap["empty_hidden"] is True
    assert snap["intraday"] == [] and snap["swing"] == []
    assert snap["disclaimer"] == feed["disclaimer"]


def test_a_second_render_replaces_the_first_rows_and_texts(sv):
    sv.show(golden("golden/feed_ok.json"), golden("golden/watchlist_ok.json"))
    feed = golden("golden/feed_notcompleted.json")
    sv.b.js(f"window.ScannerView.render({json.dumps(feed)}, {json.dumps({'entries': []})}); true")
    snap = sv.b.js(SNAP)
    assert snap["status"] == "Scan status: NOT_COMPLETED"
    assert snap["warning"] == NOT_COMPLETED_WARNING
    assert snap["intraday"] == [] and snap["swing"] == [] and snap["watchlist"] == []


# ---- text-only rendering (AC-3, AC-7) ---------------------------------------------------------------------------------

def test_a_symbol_with_markup_renders_as_literal_text_and_creates_no_element(sv):
    feed, wl = golden("golden/feed_ok.json"), golden("golden/watchlist_ok.json")
    feed["horizons"]["INTRADAY"]["candidates"][0]["symbol"] = XSS
    feed["horizons"]["SWING"]["candidates"][0]["symbol"] = XSS
    wl["entries"][0]["symbol"] = XSS
    snap = sv.show(feed, wl)
    assert snap["intraday"][0].split(", ")[1].startswith("<img src=x onerror=alert(1)>")
    assert snap["swing"][0].startswith(XSS)
    assert snap["watchlist"][0].startswith(XSS)
    assert snap["imgs"] == 0 and snap["onerror"] == 0


# ---- network use: only the two GET fetches, only on click -------------------------------------------------------------

def test_the_first_click_on_the_tab_fetches_exactly_the_two_get_paths_and_renders_them(sv):
    sv.open("ok")
    sv.b.js(f"window.__feed = {json.dumps(golden('golden/feed_ok.json'))}; "
            f"window.__wl = {json.dumps(golden('golden/watchlist_ok.json'))}; true")
    assert sv.fetches() == [], "scanner_view.js must not fetch before the tab is clicked"
    sv.click('[data-tab="scanner"]')
    sv.wait_for("document.querySelector('#scanner-status') && document.querySelector('#scanner-status').textContent === 'Scan status: OK'")
    calls = sv.fetches()
    assert sorted(c["url"] for c in calls) == [HISTORY, LATEST, WATCHLIST]
    assert all(c["method"] == "GET" for c in calls)
    snap = sv.b.js(SNAP)
    assert snap["intraday"] == F1_INTRADAY and snap["swing"] == F1_SWING and snap["watchlist"] == F1_WATCHLIST


def test_refresh_loads_the_two_paths_again_and_nothing_polls(sv):
    sv.open("ok")
    sv.b.js(f"window.__feed = {json.dumps(golden('golden/feed_ok.json'))}; "
            f"window.__wl = {json.dumps(golden('golden/watchlist_ok.json'))}; true")
    sv.click('[data-tab="scanner"]')
    sv.wait_for("document.querySelector('#scanner-refresh') !== null && window.__fetches.length === 3")
    time.sleep(1.0)
    assert len(sv.fetches()) == 3, "no polling and no timer: nothing is fetched without a click"
    sv.click("#scanner-refresh")
    sv.wait_for("window.__fetches.length === 6")
    calls = sv.fetches()
    assert sorted(c["url"] for c in calls) == [HISTORY, HISTORY, LATEST, LATEST, WATCHLIST, WATCHLIST]
    assert all(c["method"] == "GET" for c in calls)


def test_a_failed_fetch_shows_status_unavailable(sv):
    sv.open("fail")
    sv.click('[data-tab="scanner"]')
    sv.wait_for("document.querySelector('#scanner-status') && document.querySelector('#scanner-status').textContent === 'Scan status: UNAVAILABLE'")
    snap = sv.b.js(SNAP)
    assert snap["status"] == "Scan status: UNAVAILABLE"
    assert snap["intraday"] == [] and snap["swing"] == []
